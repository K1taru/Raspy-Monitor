#!/usr/bin/env python3
"""Pull only a successful hosted release for the current public main commit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile


REPO = Path('/home/k1taru/srv/source/Raspy-Monitor')
REMOTE = 'https://github.com/K1taru/Raspy-Monitor.git'
API = 'https://api.github.com/repos/K1taru/Raspy-Monitor'
WORKFLOW = 'release.yml'
MAX_DOWNLOAD = 1024 ** 3
SHA = re.compile(r'[0-9a-f]{40}\Z')
DIGEST = re.compile(r'sha256:([0-9a-f]{64})\Z')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def token_from_file():
    path = REPO / '.deploy/config/actions-token'
    info = path.stat()
    require(info.st_uid == os.getuid() and info.st_mode & 0o077 == 0,
            'Actions token must be owned by this user and accessible only to this user')
    token = path.read_text().strip()
    require(token and '\n' not in token and '\r' not in token, 'invalid Actions token')
    return token


def request(path, token, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    return urllib.request.Request(API + path, headers={
        'Accept': 'application/vnd.github+json',
        'Authorization': f'Bearer {token}',
        'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'raspy-monitor-release-pull',
        **({'Content-Type': 'application/json'} if body is not None else {}),
    }, data=body)


def api_json(path, token, payload=None):
    with urllib.request.build_opener(NoRedirect()).open(request(path, token, payload), timeout=20) as response:
        raw = response.read(5 * 1024 * 1024 + 1)
    require(len(raw) <= 5 * 1024 * 1024, 'GitHub API response too large')
    return json.loads(raw)


def main_sha():
    command = ['git', '-c', 'credential.helper=', 'ls-remote', REMOTE, 'refs/heads/main']
    env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GIT_ASKPASS': '/bin/false'}
    result = subprocess.run(command, check=True, capture_output=True, text=True,
                            timeout=30, env=env)
    fields = result.stdout.strip().split()
    require(len(fields) == 2 and fields[1] == 'refs/heads/main' and SHA.fullmatch(fields[0]),
            'cannot verify public main SHA')
    return fields[0]


def select_run(data, sha):
    for run in data.get('workflow_runs', []):
        if (run.get('head_sha') == sha and run.get('head_branch') == 'main'
                and run.get('event') == 'push' and run.get('status') == 'completed'
                and run.get('conclusion') == 'success' and run.get('run_attempt') == 1
                and run.get('actor', {}).get('login') == 'K1taru'
                and run.get('repository', {}).get('full_name') == 'K1taru/Raspy-Monitor'
                and isinstance(run.get('id'), int) and run['id'] > 0):
            return run
    return None


def select_artifact(data, sha, run_id):
    expected = f'raspy-monitor-{sha}-1'
    for artifact in data.get('artifacts', []):
        if (artifact.get('name') == expected and artifact.get('expired') is False
                and isinstance(artifact.get('id'), int) and artifact['id'] > 0
                and (artifact.get('workflow_run') or {}).get('id') == run_id
                and isinstance(artifact.get('digest'), str)
                and DIGEST.fullmatch(artifact['digest'])):
            return artifact
    return None


def download(artifact, token, directory):
    artifact_id = artifact['id']
    opener = urllib.request.build_opener(NoRedirect())
    try:
        opener.open(request(f'/actions/artifacts/{artifact_id}/zip', token), timeout=20)
    except urllib.error.HTTPError as error:
        require(error.code == 302, f'artifact download returned HTTP {error.code}')
        location = error.headers.get('Location', '')
    else:
        raise RuntimeError('artifact download did not redirect')
    parsed = urllib.parse.urlsplit(location)
    require(parsed.scheme == 'https' and parsed.hostname and not parsed.username
            and not parsed.password, 'invalid artifact redirect')

    archive = directory / 'artifact.zip'
    digest = hashlib.sha256()
    size = 0
    # The signed redirect is fetched without the GitHub token header.
    with urllib.request.urlopen(location, timeout=30) as source, archive.open('wb') as output:
        while chunk := source.read(1024 * 1024):
            size += len(chunk)
            require(size <= MAX_DOWNLOAD, 'artifact archive too large')
            digest.update(chunk)
            output.write(chunk)
    require(digest.hexdigest() == DIGEST.fullmatch(artifact['digest']).group(1),
            'artifact digest mismatch')

    release = directory / 'release.tgz'
    with zipfile.ZipFile(archive) as bundle:
        members = bundle.infolist()
        require(len(members) == 1 and members[0].filename == 'release.tgz'
                and not members[0].is_dir() and 0 < members[0].file_size <= MAX_DOWNLOAD,
                'unexpected artifact contents')
        with bundle.open(members[0]) as source, release.open('wb') as output:
            shutil.copyfileobj(source, output)
    return release


def verify_marker(release, sha):
    with tarfile.open(release, 'r:gz') as bundle:
        marker = bundle.getmember('PI_BUILD_SHA')
        require(marker.isfile() and marker.size == 41, 'invalid release marker')
        require(bundle.extractfile(marker).read() == (sha + '\n').encode(),
                'release SHA does not match current main')


def eligible_release(sha, token):
    query = urllib.parse.urlencode({'branch': 'main', 'event': 'push', 'head_sha': sha,
                                    'actor': 'K1taru', 'status': 'completed', 'per_page': 20})
    runs = api_json(f'/actions/workflows/{WORKFLOW}/runs?{query}', token)
    run = select_run(runs, sha)
    if run is None:
        return None
    artifacts = api_json(f'/actions/runs/{run["id"]}/artifacts?per_page=100', token)
    artifact = select_artifact(artifacts, sha, run['id'])
    require(artifact is not None, f'No matching unexpired release artifact for {sha}')
    return run, artifact


def deployment_for(sha, token):
    query = urllib.parse.urlencode({'sha': sha, 'environment': 'production', 'per_page': 100})
    for deployment in api_json(f'/deployments?{query}', token):
        if (deployment.get('sha') == sha and deployment.get('environment') == 'production'
                and isinstance(deployment.get('id'), int) and deployment['id'] > 0
                and isinstance(deployment.get('payload'), dict)
                and deployment['payload'].get('source') == 'raspy-monitor-pull'):
            return deployment['id']
    return None


def create_deployment(sha, token, run_id=None):
    payload = {'source': 'raspy-monitor-pull'}
    if run_id is not None:
        payload['run_id'] = run_id
    # The successful hosted run was verified above; GitHub commit statuses are
    # not the authorization gate for this pull service.
    deployment = api_json('/deployments', token, {
        'ref': sha, 'environment': 'production', 'production_environment': True,
        'auto_merge': False, 'required_contexts': [], 'payload': payload,
        'description': 'Raspy Monitor Pi deployment',
    })
    require(deployment.get('sha') == sha and isinstance(deployment.get('id'), int)
            and deployment['id'] > 0, 'invalid deployment response')
    return deployment['id']


def deployment_status(deployment_id, token):
    statuses = api_json(f'/deployments/{deployment_id}/statuses?per_page=1', token)
    return statuses[0].get('state') if statuses else None


def set_deployment_status(deployment_id, token, state, description):
    require(state in ('in_progress', 'success', 'failure', 'error')
            and len(description) <= 140, 'invalid deployment status')
    if deployment_status(deployment_id, token) == state and state != 'in_progress':
        return
    result = api_json(f'/deployments/{deployment_id}/statuses', token, {
        'state': state, 'description': description,
    })
    require(result.get('state') == state, 'invalid deployment status response')


def ready():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open('http://127.0.0.1:8001/ready', timeout=5) as response:
            return response.status == 200
    except (OSError, ValueError):
        return False


def known_good(state):
    sha = json.loads((state / 'last-good.json').read_text())['sha']
    require(SHA.fullmatch(sha), 'invalid known-good SHA')
    return sha


def release_healthy(state, sha):
    current = state / 'current'
    try:
        return (current.is_symlink()
                and current.resolve(strict=True) == (state / 'releases' / sha).resolve(strict=True)
                and ready())
    except (OSError, RuntimeError):
        return False


def report_current(state, sha, token):
    deployment_id = deployment_for(sha, token)
    if deployment_id is None:
        deployment_id = create_deployment(sha, token)
    if release_healthy(state, sha):
        set_deployment_status(deployment_id, token, 'success', 'Pi release is healthy')
    else:
        set_deployment_status(deployment_id, token, 'failure', 'Pi readiness check failed')
        raise RuntimeError('current Pi release is unhealthy')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='inspect GitHub without deploying')
    mode.add_argument('--bootstrap-download', action='store_true',
                      help='download a verified artifact before the first service install')
    args = parser.parse_args()
    require(os.getuid() != 0 and pwd.getpwuid(os.getuid()).pw_name == 'k1taru',
            'run as k1taru')
    require(subprocess.run(['git', '-C', str(REPO), 'remote', 'get-url', 'origin'],
                           check=True, capture_output=True, text=True).stdout.strip() == REMOTE,
            'unexpected clone origin')
    state = REPO / '.deploy'
    sha = main_sha()
    token = token_from_file()
    if args.bootstrap_download:
        require(not (state / 'last-good.json').exists(), 'baseline already installed')
        local = subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'HEAD'],
                               check=True, capture_output=True, text=True).stdout.strip()
        branch = subprocess.run(['git', '-C', str(REPO), 'symbolic-ref', '-q', 'HEAD'],
                                check=True, capture_output=True, text=True).stdout.strip()
        require(local == sha and branch == 'refs/heads/main',
                'clone must be checked out at current main')
        selected = eligible_release(sha, token)
        require(selected is not None, f'No successful first-attempt hosted build for {sha}')
        run, artifact = selected
        with tempfile.TemporaryDirectory(prefix='pi-bootstrap-', dir=state) as temporary:
            release = download(artifact, token, Path(temporary))
            verify_marker(release, sha)
            require(main_sha() == sha, 'main changed while downloading artifact')
            bootstrap_dir = state / 'bootstrap'
            require(not bootstrap_dir.is_symlink(), 'bootstrap path is a symlink')
            bootstrap_dir.mkdir(mode=0o700, exist_ok=True)
            target_dir = bootstrap_dir / sha
            require(not target_dir.is_symlink(), 'bootstrap path is a symlink')
            target_dir.mkdir(mode=0o700, exist_ok=True)
            target = target_dir / 'release.tgz'
            require(not target.exists() and not target.is_symlink(), 'bootstrap artifact already exists')
            release.replace(target)
        print(f'Verified bootstrap artifact: {target} (run {run["id"]})')
        return
    good = known_good(state)
    if not args.check:
        report_current(state, good, token)
    if sha == good:
        if args.check:
            api_json(f'/actions/workflows/{WORKFLOW}', token)
        print(f'Already healthy at current main: {sha}')
        return
    selected = eligible_release(sha, token)
    if selected is None:
        print(f'No successful first-attempt hosted build for current main {sha}')
        return
    run, artifact = selected
    if args.check:
        print(f'Eligible release: {sha}, run {run["id"]}, artifact {artifact["id"]}')
        return
    deployment_id = deployment_for(sha, token)
    if deployment_id is None:
        deployment_id = create_deployment(sha, token, run['id'])
    set_deployment_status(deployment_id, token, 'in_progress', 'Pi is applying the verified release')
    try:
        with tempfile.TemporaryDirectory(prefix='pi-release-', dir=state) as temporary:
            release = download(artifact, token, Path(temporary))
            require(main_sha() == sha, 'main changed while downloading artifact')
            env = {**os.environ, 'GITHUB_RUN_ID': str(run['id']), 'GITHUB_RUN_ATTEMPT': '1'}
            result = subprocess.run(['bash', str(state / 'tools/deploy.sh'), '--pull', sha,
                                     str(release)], env=env, timeout=1200)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError,
            urllib.error.URLError, zipfile.BadZipFile):
        set_deployment_status(deployment_id, token, 'error',
                              'Pi deployment interrupted; inspect local logs')
        raise
    try:
        current = known_good(state)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        current = None
    if current == sha and release_healthy(state, sha):
        set_deployment_status(deployment_id, token, 'success', 'Pi release is healthy')
        if result.returncode != 0:
            print('Release is healthy; deployment script reported an error after activation')
    elif (state / 'pending.json').exists():
        set_deployment_status(deployment_id, token, 'error',
                              'Pi deployment failed; rollback needs inspection')
        raise RuntimeError('deployment failed and rollback is uncertain')
    elif result.returncode != 0 and current == good and release_healthy(state, good):
        set_deployment_status(deployment_id, token, 'failure',
                              'Pi deployment failed; previous release retained')
        raise RuntimeError('deployment failed; previous release retained')
    else:
        set_deployment_status(deployment_id, token, 'error',
                              'Pi deployment did not finish in a healthy state')
        raise RuntimeError('deployment did not finish in a healthy state')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError,
            urllib.error.URLError, zipfile.BadZipFile, tarfile.TarError) as error:
        raise SystemExit(f'Pull failed: {error}') from error
