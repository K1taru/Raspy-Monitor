#!/usr/bin/env python3
"""Render the three prompts, then exercise deployed scripts in network-free fixtures."""
import datetime as dt
import itertools
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import yaml

from render import ROOT

CASE = {
    'node': ('notes-api', 3000, 'notes-api.service'),
    'python': ('sensor-api', 8000, 'sensor-api.service'),
    'docker': ('status-web', 8080, ''),
}
MOCK = r'''
import json, os, pathlib, subprocess, sys
program = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
root = pathlib.Path(os.environ['FIXTURE'])
repo = root / 'repo'
def env(key):
    return os.environ.get(key, '')
def count(event):
    with (root / 'log').open('a') as handle:
        handle.write(event + '\n')
    return (root / 'log').read_text().splitlines().count(event)
case = env('SCENARIO')
if program == 'id':
    print('k1taru' if args == ['-un'] else 1000)
elif program == 'sleep':
    pass
elif program == 'df':
    if not pathlib.Path(args[-1]).exists():
        sys.exit(1)
    print('Filesystem 1024-blocks Used Available Capacity Mounted on')
    print('fixture 10000000 500000 1 1% /' if case == 'disk' else 'fixture 10000000 500000 9000000 1% /')
elif program == 'git':
    if 'fetch' in args:
        attempt = count('fetch')
        if case == 'fetch-fails' or case == 'fetch-retries' and attempt < 3:
            sys.exit(1)
        remote = env('OLD') if case == 'stale' or case == 'stale-after-stage' and attempt == 2 else env('NEW')
        subprocess.run(['/usr/bin/git', '-C', str(repo), 'update-ref', 'refs/remotes/origin/main', remote], check=True)
    else:
        os.execv('/usr/bin/git', ['git', *args])
elif program == 'curl':
    current = (repo / '.deploy/current').resolve().name
    count('health:' + current)
    fail = case == 'rollback-fails' or (case == 'unhealthy' and current == env('NEW'))
    print('503' if fail else '200', end='')
    sys.exit(22 if fail else 0)
elif program == 'npm' or program == 'python-deps':
    assert not env('NTFY_TOKEN') and not env('GH_READ_TOKEN')
    sha = pathlib.Path.cwd().name
    count('deps:' + sha)
    if case == 'dependencies' and sha == env('NEW'):
        sys.exit(1)
    target = pathlib.Path('node_modules' if program == 'npm' else '.venv')
    target.mkdir(exist_ok=True)
    if program == 'python-deps':
        (target / 'bin').mkdir(exist_ok=True)
        (target / 'bin/pip').write_text('#!/usr/bin/env bash\nexit 0\n')
        (target / 'bin/pip').chmod(0o755)
elif program == 'sudo':
    raise AssertionError('user deployments must not use sudo')
elif program == 'systemctl':
    assert args[:2] == ['--user', 'restart']
    if args[2] == 'docker':
        count('daemon-restart')
        (root / 'daemon-up').touch()
    else:
        assert args[2:] == [env('UNIT')]
        count('restart')
elif program == 'docker':
    if args[:2] == ['buildx', 'build']:
        attempt = count('build')
        if case == 'build-fails' or attempt < 3:
            sys.exit(1)
        metadata = pathlib.Path(args[args.index('--metadata-file') + 1])
        metadata.write_text(json.dumps({'containerimage.digest': 'sha256:' + '2' * 64}))
    elif args[0] == 'info':
        if args[-1] == '{{json .SecurityOptions}}':
            print('["name=rootless"]')
        elif args[-1] == '{{.DockerRootDir}}':
            print(root / 'data')
        elif case in ('daemon-recovered', 'daemon-down') and (case == 'daemon-down' or not (root / 'daemon-up').exists()):
            sys.exit(1)
    elif args[0] == 'compose':
        assert not env('NTFY_TOKEN') and not env('GH_READ_TOKEN')
        if 'config' in args:
            host = '0.0.0.0' if case == 'public-port' else '127.0.0.1'
            print(json.dumps({'services': {'app': {'image': env('PI_IMAGE'), 'ports': [{'host_ip': host}]}}}))
        elif 'pull' in args:
            attempt = count('pull')
            if case == 'pull-fails' or case == 'pull-retries' and attempt < 3:
                sys.exit(1)
        elif 'up' in args:
            assert '--no-build' in args and args[args.index('--pull') + 1] == 'never'
            count('up:' + env('PI_IMAGE'))
        else:
            sys.exit(2)
    elif 'prune' in args:
        assert '--volumes' not in args and '--all' not in args
        count('prune')
    elif args[:2] == ['image', 'tag']:
        count('tag:' + args[2])
    elif args[:2] in (['image', 'ls'], ['image', 'rm']):
        pass
    else:
        sys.exit(2)
else:
    sys.exit(2)
'''


def run(args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs).stdout.strip()


def write_script(path, body):
    path.write_text(body)
    path.chmod(0o755)


class Fixture:
    def __init__(self, root, kind, rendered):
        self.root = root
        root.mkdir()
        (root / 'data').mkdir()
        name, _, unit = CASE[kind]
        self.kind = kind
        self.repo = root / 'repo'
        self.repo.mkdir()
        self.runtime = root / 'scripts'
        shutil.copytree(rendered / 'project/scripts/pi-cicd', self.runtime)
        self.state = self.repo / '.deploy'
        releases = self.state / 'releases'
        releases.mkdir(parents=True)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('remote', 'add', 'origin', f'https://github.com/K1taru/{name}.git')
        if kind == 'docker':
            shutil.copy(rendered / 'project/compose.deploy.yaml', self.repo)
        else:
            (self.repo / 'requirements.lock').touch()
        (self.repo / 'app').write_text('old')
        (self.repo / '.git/info/exclude').write_text('/.deploy/\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'old')
        self.old = self.git('rev-parse', 'HEAD')
        (self.repo / 'app').write_text('new')
        self.git('commit', '-qam', 'new')
        self.new = self.git('rev-parse', 'HEAD')
        self.git('worktree', 'add', '-q', '--detach', str(releases / self.old), self.old)
        self.current = self.repo / '.deploy/current'
        self.current.symlink_to(releases / self.old)
        self.old_image = f'ghcr.io/k1taru/{name}@sha256:' + '1' * 64 if kind == 'docker' else ''
        self.new_image = f'ghcr.io/k1taru/{name}@sha256:' + '2' * 64 if kind == 'docker' else ''
        self.good = self.state / 'last-good.json'
        self.good.write_text(json.dumps({'sha': self.old, 'image': self.old_image}))
        marker = root / 'PI_BUILD_SHA'
        marker.write_text(self.new + '\n')
        artifact = root / 'release.tgz'
        with tarfile.open(artifact, 'w:gz') as bundle:
            bundle.add(marker, arcname=marker.name)
        with (self.runtime / 'config.env').open('a') as config:
            config.write(f'REPO_PATH={shlex.quote(str(self.repo))}\nBACKUP_DIR={shlex.quote(str(root / "backups"))}\n'
                         f'RUNNER_ROOT={shlex.quote(str(root))}\n')
        (self.runtime / 'notify.py').write_text(
            'import os, pathlib, sys\n'
            'with (pathlib.Path(os.environ["FIXTURE"]) / "log").open("a") as file:\n'
            '    print("alert:" + ":".join(sys.argv[1:]), file=file)\n')
        commands = root / 'bin'
        commands.mkdir()
        for name_mock in ('id', 'sleep', 'df', 'git', 'curl', 'npm', 'python-deps', 'sudo', 'systemctl', 'docker'):
            write_script(commands / name_mock, f'#!{sys.executable}\n' + MOCK)
        write_script(commands / 'python3', f'#!/usr/bin/env bash\n'
                     'if [[ "$*" == "-m venv .venv" ]]; then exec python-deps; fi\n'
                     f'exec {shlex.quote(sys.executable)} "$@"\n')
        self.env = {
            **os.environ, 'PATH': f'{commands}:{os.environ["PATH"]}', 'FIXTURE': str(root),
            'GITHUB_EVENT_NAME': 'push', 'GITHUB_REF': 'refs/heads/main', 'GITHUB_ACTOR': 'K1taru',
            'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_OUTPUT': str(root / 'output'), 'NTFY_TOKEN': 'fixture-secret',
            'GH_READ_TOKEN': 'fixture-secret', 'TARGET_SHA': self.new, 'TARGET_IMAGE': self.new_image,
            'OLD': self.old, 'NEW': self.new, 'UNIT': unit, 'RELEASE_ARCHIVE': str(artifact),
        }
        (root / 'log').touch()

    def git(self, *args):
        return run(['/usr/bin/git', '-C', str(self.repo), *args])

    def deploy(self, scenario='', dry=False, **context):
        return subprocess.run(['bash', str(self.runtime / 'deploy.sh'), *(['--dry-run'] if dry else [])],
                              env={**self.env, 'SCENARIO': scenario, **context}, text=True, capture_output=True)

    @property
    def log(self):
        return (self.root / 'log').read_text().splitlines()

    @property
    def outcome(self):
        return dict(line.split('=', 1) for line in (self.root / 'output').read_text().splitlines())['outcome']


class SkillTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='pi-cicd-verify-')
        cls.root = Path(cls.temporary.name)
        cls.index = itertools.count()
        for kind, (name, port, unit) in CASE.items():
            run([sys.executable, str(ROOT / 'scripts/render.py'), '--type', kind, '--project', name,
                 '--health-url', f'http://127.0.0.1:{port}/health', '--private', 'yes',
                 '--out', str(cls.root / kind), *(['--service', unit] if unit else [])])

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def fixture(self, kind):
        return Fixture(self.root / f'fixture-{next(self.index)}', kind, self.root / kind)

    def test_rendered_workflows_and_sudoers(self):
        for kind, (project, port, unit) in CASE.items():
            with self.subTest(kind=kind):
                root = self.root / kind
                workflow = root / 'project/.github/workflows/ci.yml.pending'
                data = yaml.safe_load(workflow.read_text())
                self.assertEqual(set(data['on']), {'push', 'pull_request'})
                self.assertEqual(data['on']['push'], {'branches': ['main']})
                self.assertTrue(all(job['uses'].endswith('@UNPUBLISHED') for job in data['jobs'].values()))
                for path in (root / 'ci-templates/.github/workflows').glob('*.yml'):
                    shared = yaml.safe_load(path.read_text())
                    self.assertIn('schedule' if path.stem == 'watchdog' else 'workflow_call', shared['on'])
                    for job_name, job in shared['jobs'].items():
                        self.assertIn('contents', job['permissions'])
                        self.assertGreater(job['timeout-minutes'], 0)
                        self.assertEqual(job['permissions'].get('packages') == 'write', job_name == 'image-build')
                        if job_name == 'deploy':
                            self.assertEqual(job['runs-on'][:2], ['self-hosted', 'Linux'])
                            self.assertFalse(job['concurrency']['cancel-in-progress'])
                            self.assertEqual(job['concurrency']['queue'], 'max')
                            condition = job['if']
                            clauses = [re.fullmatch(r"github\.([a-z_.]+) == (?:'([^']+)'|(true))", clause)
                                       for clause in condition.split(' && ')]
                            self.assertTrue(all(clauses))
                            comparisons = {match[1]: match[2] or match[3] for match in clauses}
                            self.assertEqual(comparisons, {
                                'event_name': 'push', 'ref': 'refs/heads/main', 'actor': 'K1taru',
                                'repository_owner': 'K1taru', 'run_attempt': '1', 'event.repository.private': 'true',
                            })
                            self.assertNotIn('actions/checkout', yaml.safe_dump(job))
                            if path.stem == 'docker-deploy' and kind == 'docker':
                                self.assertEqual(data['jobs']['deploy']['needs'], ['test', 'image-build'])
                                self.assertEqual(data['jobs']['deploy']['if'], condition)
                                self.assertEqual(data['jobs']['image-build']['needs'], ['test'])
                            elif path.stem != 'docker-deploy':
                                self.assertEqual(job['needs'], ['test'])
                        else:
                            self.assertIn(job['runs-on'], (
                                'ubuntu-latest',
                                "${{ vars.PI_ARM64_BUILD == 'true' && 'ubuntu-24.04-arm' || 'ubuntu-latest' }}",
                            ))
                        for step in job['steps']:
                            if 'uses' in step:
                                self.assertRegex(step['uses'], r'@(v\d+(?:\.\d+)*|[0-9a-f]{40})$')
                            if 'run' in step:
                                subprocess.run(['bash', '-n'], text=True, input=step['run'], check=True)
                for path in root.rglob('*.sh'):
                    run(['bash', '-n', str(path)])
                self.assertFalse(list((root / 'host').glob('*.sudoers')))
                if kind == 'docker':
                    compose = yaml.safe_load((root / 'project/compose.deploy.yaml').read_text())
                    self.assertEqual(compose['services']['app']['ports'], [f'127.0.0.1:{port}:{port}'])

    def test_node_dry_run_healthy_stale_and_authorization(self):
        f = self.fixture('node')
        result = f.deploy(dry=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(f.log, ['health:' + f.old])
        for context in ({'GITHUB_EVENT_NAME': 'pull_request'}, {'GITHUB_EVENT_NAME': 'workflow_dispatch'},
                        {'GITHUB_REF': 'refs/heads/feature'}, {'GITHUB_ACTOR': 'other'}, {'GITHUB_RUN_ATTEMPT': '2'}):
            with self.subTest(context=context):
                self.assertNotEqual(f.deploy(**context).returncode, 0)
                self.assertNotIn('fetch', f.log)
        for scenario in ('stale', 'stale-after-stage'):
            with self.subTest(scenario=scenario):
                stale = self.fixture('node')
                result = stale.deploy(scenario)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(stale.outcome, 'skipped-stale')
                self.assertEqual(stale.current.resolve().name, stale.old)
                self.assertNotIn('restart', stale.log)
        result = f.deploy('fetch-retries')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(f.outcome, 'healthy')
        self.assertEqual(f.log.count('fetch'), 4)
        self.assertEqual(json.loads(f.good.read_text())['sha'], f.new)
        self.assertEqual(json.loads((f.state / 'previous.json').read_text())['sha'], f.old)
        result = subprocess.run(['bash', str(f.runtime / 'rollback.sh')], env=f.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(f.current.resolve().name, f.old)
        self.assertIn('alert:manual-rollback:rolled-back', f.log)

    def test_manual_update_without_a_runner(self):
        f = self.fixture('node')
        with (f.runtime / 'config.env').open('a') as config:
            config.write(f'RUNNER_ROOT={shlex.quote(str(f.root / "missing-runner"))}\n')
        result = subprocess.run(
            ['bash', str(f.runtime / 'deploy.sh'), '--manual', f.new, f.env['RELEASE_ARCHIVE']],
            env={**f.env, 'GITHUB_EVENT_NAME': ''}, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(f.outcome, 'healthy')
        self.assertEqual(f.current.resolve().name, f.new)
        self.assertNotIn('fetch', f.log)

    def test_python_dependency_and_rollback_failures(self):
        for scenario, expected in [('dependencies', 'not-rolled-back'), ('unhealthy', 'rolled-back'),
                                   ('rollback-fails', 'rollback-failed')]:
            with self.subTest(scenario=scenario):
                f = self.fixture('python')
                result = f.deploy(scenario)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(f.outcome, expected, result.stderr)
                self.assertEqual(f.current.resolve().name, f.old)
                self.assertEqual(json.loads(f.good.read_text())['sha'], f.old)
                self.assertIn(f'alert:{"dependencies" if scenario == "dependencies" else "health"}:{expected}', f.log)
                self.assertEqual((f.state / 'pending.json').exists(), expected == 'rollback-failed')
                if scenario != 'dependencies':
                    self.assertIn('deps:' + f.old, f.log)
                else:
                    self.assertNotIn('restart', f.log)
                if expected == 'rollback-failed':
                    recovery = f.deploy()
                    self.assertEqual(recovery.returncode, 0, recovery.stderr)
                    self.assertIn('alert:recover-interrupted-deploy:rolled-back', f.log)
                    self.assertFalse((f.state / 'pending.json').exists())

    def test_docker_daemon_disk_pull_and_digest_rollback(self):
        for scenario, success, evidence in [
            ('disk', False, 'prune'), ('daemon-down', False, 'daemon-restart'),
            ('pull-fails', False, 'pull'), ('public-port', False, 'alert:compose-config:not-rolled-back'),
            ('daemon-recovered', True, 'daemon-restart'), ('pull-retries', True, 'pull'),
            ('unhealthy', False, None),
        ]:
            with self.subTest(scenario=scenario):
                f = self.fixture('docker')
                result = f.deploy(scenario)
                self.assertEqual(result.returncode == 0, success, result.stderr)
                if evidence:
                    self.assertIn(evidence, f.log)
                if scenario in ('pull-fails', 'pull-retries'):
                    self.assertEqual(f.log.count('pull'), 3)
                if scenario == 'unhealthy':
                    self.assertEqual(f.outcome, 'rolled-back')
                    self.assertEqual([x for x in f.log if x.startswith('up:')], ['up:' + f.new_image, 'up:' + f.old_image])
                    self.assertEqual(json.loads(f.good.read_text())['image'], f.old_image)
                else:
                    self.assertEqual(f.current.resolve().name, f.new if success else f.old)
                    if not success:
                        self.assertFalse(any(x.startswith('up:') for x in f.log))

    def test_docker_hosted_build_retries_and_output(self):
        image_workflow = self.root / 'docker/ci-templates/.github/workflows/docker-image.yml'
        job = yaml.safe_load(image_workflow.read_text())['jobs']['image-build']
        build = next(step['run'] for step in job['steps'] if step.get('id') == 'build')
        for scenario in ('build-fails', 'build-retries'):
            with self.subTest(scenario=scenario):
                f = self.fixture('docker')
                env = {**f.env, 'SCENARIO': scenario, 'GITHUB_REPOSITORY': 'K1taru/status-web',
                       'GITHUB_SHA': f.new, 'PI_PLATFORM': 'linux/arm64', 'RUNNER_TEMP': str(f.root)}
                result = subprocess.run(['bash', '-c', build], env=env, capture_output=True, text=True)
                self.assertEqual(f.log.count('build'), 3)
                if scenario == 'build-fails':
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse((f.root / 'output').exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual((f.root / 'output').read_text().strip(), f'image={f.new_image}')

    def test_watchdog_runner_offline_queued_and_api_failure(self):
        watchdog_dir = self.root / 'docker/ci-templates/scripts'
        sys.path.insert(0, str(watchdog_dir))
        try:
            import watchdog
        finally:
            sys.path.remove(str(watchdog_dir))
        now = watchdog.NOW
        recent = (now - dt.timedelta(minutes=26)).isoformat()
        repo = 'K1taru/status-web'
        cases = {
            'runners': [{'status': 'offline', 'labels': [{'name': 'raspy'}]}],
            'workflow_runs': [{'id': 42, 'status': 'queued', 'event': 'push', 'head_branch': 'main',
                               'head_sha': 'b' * 40, 'updated_at': recent}],
            'jobs': [{'name': 'test / Hosted tests and build', 'status': 'completed', 'conclusion': 'success'},
                     {'name': 'deploy / Deploy to server', 'status': 'queued', 'created_at': recent}],
        }
        with patch.object(watchdog, 'pages', side_effect=lambda _, key: cases[key]), \
             patch.object(watchdog, 'get', return_value={'sha': 'a' * 40}), \
             patch.object(watchdog, 'notify', return_value=True) as alert:
            self.assertTrue(watchdog.inspect({'repo': repo}))
            self.assertEqual([(call.args[0], call.args[2], call.args[3]) for call in alert.call_args_list],
                             [('runner-offline', repo, 'a' * 40), ('deploy-queued', repo, 'b' * 40)])
        with patch.object(watchdog, 'pages', side_effect=RuntimeError), \
             patch.object(watchdog, 'notify', return_value=True) as alert, \
             patch.dict(os.environ, {'WATCHDOG_TARGETS': json.dumps([{'repo': repo}])}):
            self.assertEqual(watchdog.main(), 1)
            self.assertEqual(alert.call_args.args[0], 'watchdog-api-or-config')

    def test_public_and_worktree_hook(self):
        output = self.root / 'public'
        run([sys.executable, str(ROOT / 'scripts/render.py'), '--type', 'node', '--project', 'repo',
             '--service', 'repo.service', '--health-url', 'http://127.0.0.1:3000/health',
             '--private', 'no', '--out', str(output)])
        public = yaml.safe_load((output / 'project/.github/workflows/ci.yml').read_text())
        self.assertEqual(list(public['jobs']), ['test'])
        self.assertEqual(public['jobs']['test']['runs-on'], 'ubuntu-latest')
        self.assertFalse((output / 'host').exists())
        runner = self.root / 'runner'
        workspace = runner / '_work/repo/repo'
        neighbor = runner / '_work/keep'
        workspace.mkdir(parents=True)
        neighbor.mkdir()
        (workspace / 'data').touch()
        (neighbor / 'data').touch()
        hook = runner / 'job-completed.sh'
        shutil.copy(ROOT / 'assets/host/job-completed.sh', hook)
        run(['bash', str(hook)], env={**os.environ, 'GITHUB_WORKSPACE': str(workspace)})
        self.assertEqual(list(workspace.iterdir()), [])
        self.assertTrue((neighbor / 'data').exists())
        bad = subprocess.run(['bash', str(hook)], env={**os.environ, 'GITHUB_WORKSPACE': str(neighbor)})
        self.assertNotEqual(bad.returncode, 0)
        self.assertTrue((neighbor / 'data').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
