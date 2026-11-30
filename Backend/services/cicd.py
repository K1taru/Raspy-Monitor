"""Read the installed release and collect public GitHub status independently."""

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, Lock, Thread
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


REPOSITORY = 'K1taru/Raspy-Monitor'
WORKFLOW = 'release.yml'
API = f'https://api.github.com/repos/{REPOSITORY}'
PULL_SERVICE = 'raspy-monitor-pull.service'
PULL_TIMER = 'raspy-monitor-pull.timer'
APP_SERVICE = 'raspy-monitor.service'
RELEASE_ROOT = Path(__file__).resolve().parents[2]
SHA = re.compile(r'[0-9a-f]{40}')
WORD = re.compile(r'[a-z][a-z0-9_-]{0,49}')
REFRESH_SECONDS = 600


def now():
    return datetime.now(timezone.utc).isoformat()


def revision(value):
    return value if isinstance(value, str) and SHA.fullmatch(value) else None


def identifier(value):
    return str(value) if type(value) is int and 0 < value < 10**20 else None


def date(value):
    if isinstance(value, str) and len(value) <= 40:
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            if parsed.tzinfo is not None:
                return parsed.isoformat()
        except ValueError:
            pass
    return None


def word(value):
    return value if isinstance(value, str) and WORD.fullmatch(value) else None


def github_json(path, **params):
    query = '?' + urlencode(params) if params else ''
    request = Request(API + path + query, headers={
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'raspy-monitor-cicd-dashboard',
    })
    with urlopen(request, timeout=5) as response:
        raw = response.read(512 * 1024 + 1)
    if len(raw) > 512 * 1024:
        raise ValueError('GitHub response exceeds limit')
    return json.loads(raw)


def run_summary(run):
    if not isinstance(run, dict):
        return None
    run_id, sha = identifier(run.get('id')), revision(run.get('head_sha'))
    if not run_id or not sha:
        return None
    actor = run.get('actor')
    owner_run = isinstance(actor, dict) and actor.get('login') == 'K1taru'
    return {
        'id': run_id, 'sha': sha, 'status': word(run.get('status')),
        'conclusion': word(run.get('conclusion')), 'updated_at': date(run.get('updated_at')),
        'first_owner_attempt': owner_run and run.get('run_attempt') == 1,
    }


def workflow_snapshot():
    head = revision(github_json('/git/ref/heads/main')['object']['sha'])
    if not head:
        raise ValueError('Invalid main revision')
    path = f'/actions/workflows/{WORKFLOW}/runs'
    query = {'branch': 'main', 'event': 'push'}
    recent = github_json(path, **query, per_page=5)['workflow_runs']
    current = github_json(path, **query, head_sha=head, actor='K1taru', per_page=10)['workflow_runs']
    runs = [summary for run in recent if (summary := run_summary(run))]
    main_run = next((summary for run in current
                     if (summary := run_summary(run)) and summary['sha'] == head
                     and summary['first_owner_attempt']), None)
    return {'main_sha': head, 'main_run': main_run, 'runs': runs}


def deployment_snapshot():
    records = github_json('/deployments', environment='production', per_page=10)
    deployments = []
    for record in records:
        deployment_id = identifier(record.get('id'))
        sha = revision(record.get('sha'))
        payload = record.get('payload')
        if (not deployment_id or not sha or not isinstance(payload, dict)
                or payload.get('source') != 'raspy-monitor-pull'):
            continue
        statuses = github_json(f'/deployments/{deployment_id}/statuses', per_page=1)
        status = statuses[0] if statuses else {}
        deployments.append({
            'id': deployment_id, 'sha': sha, 'status': word(status.get('state')),
            'updated_at': date(status.get('created_at') or record.get('created_at')),
        })
        if len(deployments) == 3:
            break
    return {'deployments': deployments}


class GitHubMonitor:
    def __init__(self):
        self.lock = Lock()
        self.values = {}
        self.stop = Event()

    def snapshot(self):
        with self.lock:
            return dict(self.values)

    def refresh(self):
        for source, fetch in (('actions', workflow_snapshot), ('deployments', deployment_snapshot)):
            try:
                data = fetch()
                entry = {'state': 'current', 'checked_at': now(), 'data': data}
            except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
                previous = self.snapshot().get(source, {})
                entry = {**previous, 'state': 'stale' if previous.get('data') else 'unavailable'}
            with self.lock:
                self.values[source] = entry

    def start(self):
        def collect():
            while not self.stop.is_set():
                self.refresh()
                self.stop.wait(REFRESH_SECONDS)

        Thread(target=collect, name='cicd-github', daemon=True).start()


def deployment_root():
    releases = RELEASE_ROOT.parent
    if (revision(RELEASE_ROOT.name) and releases.name == 'releases'
            and releases.parent.name == '.deploy'):
        return releases.parent
    return None


def state_sha(path):
    try:
        with path.open('rb') as stream:
            state = json.loads(stream.read(4096))
        return revision(state.get('sha')) if isinstance(state, dict) else None
    except (OSError, ValueError, RecursionError):
        return None


def current_sha(root):
    try:
        target = (root / 'current').resolve(strict=True)
        if target.parent == (root / 'releases').resolve(strict=True) and target.is_dir():
            return revision(target.name)
    except (OSError, RuntimeError):
        pass
    return None


def local_events(root):
    try:
        with (root / 'logs' / 'deploy.jsonl').open('rb') as stream:
            size = stream.seek(0, os.SEEK_END)
            stream.seek(max(0, size - 32768))
            lines = stream.read(32768).splitlines()
    except OSError:
        return []
    result = []
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(entry, dict):
            continue
        time = date(entry.get('time'))
        outcome = word(entry.get('outcome'))
        if not time or not outcome:
            continue
        run = entry.get('run')
        result.append({
            'time': time, 'sha': revision(entry.get('sha')), 'outcome': outcome,
            'stage': word(entry.get('stage')),
            'run': run if isinstance(run, str) and re.fullmatch(r'[0-9]{1,20}', run) else None,
        })
        if len(result) == 10:
            break
    return result


def systemctl(*args):
    return subprocess.run(
        ['/usr/bin/systemctl', '--user', '--no-pager', *args],
        capture_output=True, text=True, check=True, timeout=2,
    ).stdout


def unit_states():
    units = {}
    try:
        output = systemctl(
            'show', '--property=Id,LoadState,ActiveState,Result,UnitFileState',
            APP_SERVICE, PULL_SERVICE, PULL_TIMER,
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return units
    for block in output.split('\n\n'):
        fields = dict(line.split('=', 1) for line in block.splitlines() if '=' in line)
        if fields.get('Id') in {APP_SERVICE, PULL_SERVICE, PULL_TIMER}:
            units[fields['Id']] = {
                'available': fields.get('LoadState') == 'loaded',
                'state': word(fields.get('ActiveState')), 'result': word(fields.get('Result')),
                'enabled': word(fields.get('UnitFileState')),
            }
    return units


def pi_snapshot(is_ready):
    root = deployment_root()
    if root is None:
        return {'configured': False}
    units = unit_states()
    return {
        'configured': True, 'checked_at': now(), 'running_sha': RELEASE_ROOT.name,
        'current_sha': current_sha(root), 'known_good_sha': state_sha(root / 'last-good.json'),
        'pending': (root / 'pending.json').is_file(), 'ready': is_ready(),
        'app': units.get(APP_SERVICE), 'pull': units.get(PULL_SERVICE),
        'timer': units.get(PULL_TIMER), 'events': local_events(root),
    }
