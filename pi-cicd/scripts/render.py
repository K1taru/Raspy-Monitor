#!/usr/bin/env python3
"""Render deployable templates into a new review directory. Performs no network operations."""
import argparse
from pathlib import Path
import re
import shlex
import shutil
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
READ = {'contents': 'read'}
PACKAGE_READ = {'contents': 'read', 'packages': 'read'}
PACKAGE_WRITE = {'contents': 'read', 'packages': 'write'}
GATE = ("github.event_name == 'push' && github.ref == 'refs/heads/main' && "
        "github.actor == 'K1taru' && github.repository_owner == 'K1taru' && "
        "github.event.repository.private == true && github.run_attempt == '1'")
NTFY = {name: '${{ secrets.' + name + ' }}' for name in ('NTFY_URL', 'NTFY_TOKEN')}
CHECKOUT = {'uses': 'actions/checkout@v4', 'with': {'persist-credentials': False}}
DOCKER_SETUP = [{'uses': 'docker/setup-qemu-action@v3'}, {'uses': 'docker/setup-buildx-action@v3'}]
PLATFORM = "${{ vars.PI_PLATFORM || 'linux/arm64' }}"


class WorkflowDumper(yaml.SafeDumper):
    pass


def yaml_string(dumper, value):
    return dumper.represent_scalar('tag:yaml.org,2002:str', value, style='|' if '\n' in value else None)


WorkflowDumper.add_representer(str, yaml_string)


def write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    if path.suffix == '.sh':
        path.chmod(0o755)


def dump(path, value):
    write(path, yaml.dump(value, Dumper=WorkflowDumper, sort_keys=False, width=200))


def script(name):
    return (ASSETS / 'host' / name).read_text()


def workflow(path, jobs, *, events=None, inputs=None, outputs=None):
    call = {'secrets': {name: {'required': False} for name in NTFY}}
    if inputs:
        call['inputs'] = inputs
    if outputs:
        call['outputs'] = outputs
    dump(path, {'name': path.stem, 'on': events or {'workflow_call': call}, 'permissions': READ, 'jobs': jobs})


def hosted(steps, minutes=20, permissions=READ):
    return {'runs-on': 'ubuntu-latest', 'timeout-minutes': minutes, 'permissions': permissions, 'steps': steps}


def failure_alert(dependency, stage):
    source = (ASSETS / 'runtime/notify.py').read_text().split("if __name__ == '__main__':")[0]
    if dependency == 'deploy':
        stage = "${{ needs.deploy.outputs.stage || 'deploy-setup-or-interrupted' }}"
        outcome = "${{ needs.deploy.outputs.outcome || 'rollback-unknown' }}"
        extra = " && needs.deploy.outputs.notified != 'true'"
    else:
        outcome = 'not-rolled-back'
        extra = ''
    condition = f"always() && (needs.{dependency}.result == 'failure' || needs.{dependency}.result == 'cancelled'){extra}"
    return {'needs': [dependency], 'if': condition, **hosted([{
        'name': 'Send ntfy failure alert',
        'env': {**NTFY, 'FAILED_STAGE': stage, 'FAILED_OUTCOME': outcome},
        'run': "python3 - <<'PY'\n" + source + "if not os.environ.get('NTFY_TOKEN') and os.environ.get('GITHUB_EVENT_NAME') == 'pull_request':\n    print('PR notifications without secrets are covered by the hosted watchdog')\n    sys.exit(0)\nsys.exit(0 if notify(os.environ['FAILED_STAGE'], os.environ['FAILED_OUTCOME']) else 1)\nPY\n",
    }], minutes=3)}


def test_job(kind, upload=True):
    steps = [CHECKOUT]
    if kind in ('node', 'python'):
        steps.append({'uses': 'actions/setup-node@v4', 'with': {'node-version': "${{ vars.PI_NODE_VERSION || '22' }}"}})
    if kind == 'python':
        steps.append({'uses': 'actions/setup-python@v5', 'with': {'python-version': "${{ vars.PI_PYTHON_VERSION || '3.12' }}"}})
    if kind == 'docker':
        steps.extend(DOCKER_SETUP)
    steps.append({'name': 'Test and build', 'run': 'bash scripts/pi-ci.sh',
                  'env': {'PI_PLATFORM': PLATFORM, 'PI_BUILD_PATHS': '${{ vars.PI_BUILD_PATHS }}'}})
    job = hosted(steps)
    if kind == 'python':
        # Fixed hosted runner names keep repository variables from selecting a Pi runner.
        job['runs-on'] = "${{ vars.PI_ARM64_BUILD == 'true' && 'ubuntu-24.04-arm' || 'ubuntu-latest' }}"
    job['name'] = 'Hosted tests and build'
    if kind != 'docker' and upload:
        steps.append({'uses': 'actions/upload-artifact@v4', 'id': 'build', 'with': {
            'name': 'pi-release-${{ github.sha }}-${{ github.run_attempt }}',
            'path': '${{ runner.temp }}/release.tgz', 'if-no-files-found': 'error', 'retention-days': 7}})
        job['outputs'] = {'artifact': '${{ steps.build.outputs.artifact-id }}'}
    return job


def deploy_job(kind):
    steps = []
    if kind == 'docker':
        steps.append({'name': 'Temporary GHCR authentication', 'env': {'GHCR_TOKEN': '${{ github.token }}'},
                      'run': script('registry-login.sh')})
    else:
        steps.append({'uses': 'actions/download-artifact@v4', 'with': {
            'artifact-ids': '${{ needs.test.outputs.artifact }}',
            'merge-multiple': True,
            'path': '${{ runner.temp }}/pi-release-${{ github.run_id }}-${{ github.run_attempt }}'}})
    steps.extend([{
        'name': 'Run installed deploy script', 'id': 'apply', 'env': {
            **NTFY, 'GH_READ_TOKEN': '${{ github.token }}', 'TARGET_SHA': '${{ github.sha }}',
            **({'TARGET_IMAGE': '${{ inputs.image }}'} if kind == 'docker' else {}),
        }, 'run': script('run-deploy.sh'),
    }, {'name': 'Remove temporary credentials and artifacts', 'if': 'always()', 'run': script('job-temp-cleanup.sh')}])
    return {
        'name': 'Deploy to server', 'if': GATE, **({'needs': ['test']} if kind != 'docker' else {}),
        'runs-on': ['self-hosted', 'Linux', "${{ vars.PI_RUNNER_ARCH || 'ARM64' }}", "${{ vars.PI_RUNNER_LABEL || 'raspy' }}"],
        'environment': 'production', 'timeout-minutes': 20,
        'concurrency': {'group': 'deploy-${{ github.repository }}', 'cancel-in-progress': False, 'queue': 'max'},
        'permissions': PACKAGE_READ if kind == 'docker' else READ,
        'outputs': {key: '${{ steps.apply.outputs.' + key + ' }}' for key in ('stage', 'outcome', 'notified')},
        'steps': steps,
    }


def shared(root):
    workflows = root / '.github/workflows'
    for kind in ('node', 'python'):
        workflow(workflows / f'{kind}.yml', {
            'test': test_job(kind), 'deploy': deploy_job(kind),
            'alert-test': failure_alert('test', 'test-or-build'),
            'alert-deploy': failure_alert('deploy', 'deploy'),
        })
    workflow(workflows / 'docker-test.yml', {'test': test_job('docker'), 'alert-test': failure_alert('test', 'test')})
    image = hosted([CHECKOUT, *DOCKER_SETUP, {'uses': 'docker/login-action@v3', 'with': {
        'registry': 'ghcr.io', 'username': 'K1taru', 'password': '${{ github.token }}'}},
        {'name': 'Publish immutable image with bounded retries', 'id': 'build', 'env': {'PI_PLATFORM': PLATFORM},
         'run': script('build-image.sh')}], minutes=30, permissions=PACKAGE_WRITE)
    image.update({'name': 'Publish container image', 'if': GATE, 'outputs': {'image': '${{ steps.build.outputs.image }}'}})
    workflow(workflows / 'docker-image.yml', {'image-build': image, 'alert-build': failure_alert('image-build', 'image-build')},
             outputs={'image': {'description': 'Immutable registry image digest', 'value': '${{ jobs.image-build.outputs.image }}'}})
    workflow(workflows / 'docker-deploy.yml', {'deploy': deploy_job('docker'), 'alert-deploy': failure_alert('deploy', 'deploy')},
             inputs={'image': {'required': True, 'type': 'string'}})
    for source in (ASSETS / 'watchdog.py', ASSETS / 'runtime/notify.py'):
        write(root / 'scripts' / source.name, source.read_text())
    workflow(workflows / 'watchdog.yml', {'watchdog': hosted([CHECKOUT, {
        'name': 'Observe Actions and send alerts', 'run': 'python3 scripts/watchdog.py',
        'env': {**NTFY, 'WATCHDOG_TOKEN': '${{ secrets.WATCHDOG_TOKEN }}',
                'WATCHDOG_TARGETS': '${{ vars.WATCHDOG_TARGETS }}'},
    }], minutes=10)}, events={'schedule': [{'cron': '7,22,37,52 * * * *'}]})


def caller(kind, ref, private):
    def call(name):
        return {'uses': f'K1taru/ci-templates/.github/workflows/{name}.yml@{ref}', 'secrets': NTFY}

    if not private:
        jobs = {'test': test_job(kind, upload=False)}
    elif kind != 'docker':
        jobs = {'pipeline': call(kind)}
    else:
        jobs = {
            'test': call('docker-test'),
            'image-build': {'needs': ['test'], 'if': GATE, 'permissions': PACKAGE_WRITE, **call('docker-image')},
            'deploy': {'needs': ['test', 'image-build'], 'if': GATE, 'permissions': PACKAGE_READ,
                       **call('docker-deploy'), 'with': {'image': '${{ needs.image-build.outputs.image }}'}},
        }
    return {'name': 'CI', 'on': {'push': {'branches': ['main']}, 'pull_request': {}},
            'permissions': READ, 'jobs': jobs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--type', required=True, choices=['node', 'python', 'docker'])
    parser.add_argument('--project', required=True, help='Lowercase app ID')
    parser.add_argument('--service', help='Exact systemd app unit name for Node/Python')
    parser.add_argument('--cron-app', action='store_true', help='Keep an existing application cron. No restart or sudo.')
    probe = parser.add_mutually_exclusive_group(required=True)
    probe.add_argument('--health-url', help='HTTP localhost readiness URL')
    probe.add_argument('--health-command', help='Absolute path to a trusted executable installed in the app CI tools directory')
    parser.add_argument('--container-port', type=int, help='Docker app port when different from the localhost port')
    parser.add_argument('--repo-name', help='Exact case-sensitive GitHub repository name')
    parser.add_argument('--repo-path')
    parser.add_argument('--private', required=True, choices=['yes', 'no'])
    parser.add_argument('--template-ref', default='UNPUBLISHED')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,99}', args.project):
        parser.error('project must be a lowercase GitHub repository name')
    if args.type == 'docker' and '.' in args.project:
        parser.error('provide a Compose-safe Docker repository name without dots')
    if not (args.template_ref == 'UNPUBLISHED' or re.fullmatch('[0-9a-f]{40}', args.template_ref)):
        parser.error('template ref must be a published 40-character commit SHA or UNPUBLISHED')
    if args.type == 'docker' or args.cron_app:
        if args.service or (args.type == 'docker' and args.cron_app):
            parser.error('only systemd apps take --service')
    elif not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]*\.service', args.service or ''):
        parser.error('provide one exact systemd .service name or --cron-app')
    repo_name = args.repo_name or args.project
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}', repo_name):
        parser.error('invalid GitHub repository name')
    repo = args.repo_path or f'/home/k1taru/srv/source/{repo_name}'
    if repo != f'/home/k1taru/srv/source/{repo_name}':
        parser.error('automatic deployment expects /home/k1taru/srv/source/<exact GitHub name>')
    if args.health_command and args.health_command != f'{repo}/.deploy/tools/health-check':
        parser.error('install the reviewed probe in .deploy/tools/health-check')
    try:
        url = urlsplit(args.health_url or '')
        if args.health_url and (url.scheme != 'http' or url.hostname != '127.0.0.1' or not url.port
                                or url.username or url.password or url.fragment or re.search(r'\s', args.health_url)):
            parser.error('health URL must be an explicit 127.0.0.1 HTTP URL and port')
    except ValueError:
        parser.error('invalid health URL or port')
    if args.container_port is not None and (args.type != 'docker' or not 1 <= args.container_port <= 65535):
        parser.error('container port must be in 1..65535 and only used for Docker')
    args.out.mkdir(parents=True, exist_ok=False)
    project = args.out / 'project'
    workflows = project / '.github/workflows'
    private = args.private == 'yes'
    ci_file = workflows / ('ci.yml' if not private or args.template_ref != 'UNPUBLISHED' else 'ci.yml.pending')
    dump(ci_file, caller(args.type, args.template_ref, private))
    write(project / 'scripts/pi-ci.sh', script(f'ci-{args.type}.sh'))
    if args.type != 'docker':
        write(project / 'scripts/pi-pack-release.py', script('pack-release.py'))
    if private:
        shared(args.out / 'ci-templates')
        runtime = project / 'scripts/pi-cicd'
        shutil.copytree(ASSETS / 'runtime', runtime)
        config = {'PROJECT': args.project, 'REPO_NAME': repo_name, 'KIND': args.type, 'REPO_PATH': repo, 'SERVICE': args.service or '',
                  'HEALTH_URL': args.health_url or '', 'HEALTH_COMMAND': args.health_command or '',
                  'BACKUP_DIR': f'/home/k1taru/srv/backups/{args.project}', 'RUNNER_ROOT': '/home/k1taru/actions-runner',
                  'MIN_FREE_KB': '2097152'}
        write(runtime / 'config.env', ''.join(f'{key}={shlex.quote(value)}\n' for key, value in config.items()))
        for name in ('runner.service', 'job-completed.sh'):
            write(args.out / 'host' / name, script(name))
        if args.type == 'docker':
            service = {'image': '${PI_IMAGE:?image digest required}', 'restart': 'unless-stopped',
                       'volumes': [f'{repo}/.deploy/data:/app/data']}
            if url.port:
                service['ports'] = [f'127.0.0.1:{url.port}:{args.container_port or url.port}']
            dump(project / 'compose.deploy.yaml', {'services': {'app': service}})
    status = ('Hosted CI only. The repository is public.' if not private else
              'Caller is disabled until the shared commit is published and pinned.' if args.template_ref == 'UNPUBLISHED'
              else 'Before activation, verify all applicable GitHub and host settings.')
    docs = (ROOT / 'references/operations.md').read_text()
    write(args.out / 'manual-checklist.md', f'# {args.project}\n\n{status}\n\n' + docs)
    print(f'{args.type}: {args.out} ({status})')


if __name__ == '__main__':
    main()
