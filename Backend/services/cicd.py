"""Read the installed release and collect public GitHub status independently."""

import json
import os
import re
import stat
import subprocess
from collections import deque
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
from threading import Event, Lock, Thread
from time import monotonic
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from services.cicd_projects import OWNER, RASPY_NAME, RELEASE_ROOT, projects, trusted

SHA = re.compile(r'[0-9a-f]{40}')
WORD = re.compile(r'[a-z][a-z0-9_-]{0,49}')
REFRESH_SECONDS = 600
DISCOVERY_SECONDS = 15
INITIAL_REFRESH_LIMIT = 2
INITIAL_REFRESH_WINDOW = 3600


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


def github_json(project, path, **params):
    query = '?' + urlencode(params) if params else ''
    request = Request(f'https://api.github.com/repos/{project.repository}{path}{query}', headers={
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
    owner_run = isinstance(actor, dict) and actor.get('login') == OWNER
    return {
        'id': run_id, 'sha': sha, 'status': word(run.get('status')),
        'conclusion': word(run.get('conclusion')), 'updated_at': date(run.get('updated_at')),
        'first_owner_attempt': owner_run and run.get('run_attempt') == 1,
    }


def workflow_snapshot(project):
    head = revision(github_json(project, '/git/ref/heads/main')['object']['sha'])
    if not head:
        raise ValueError('Invalid main revision')
    path = f'/actions/workflows/{project.workflow}/runs'
    query = {'branch': 'main', 'event': 'push'}
    recent = github_json(project, path, **query, per_page=5)['workflow_runs']
    current = github_json(project, path, **query, head_sha=head, actor=OWNER, per_page=10)['workflow_runs']
    runs = [summary for run in recent if (summary := run_summary(run))]
    main_run = next((summary for run in current
                     if (summary := run_summary(run)) and summary['sha'] == head
                     and summary['first_owner_attempt']), None)
    return {'main_sha': head, 'main_run': main_run, 'runs': runs}


def deployment_snapshot(project):
    records = github_json(project, '/deployments', environment='production', per_page=10)
    deployments = []
    for record in records:
        deployment_id = identifier(record.get('id'))
        sha = revision(record.get('sha'))
        payload = record.get('payload')
        if (not deployment_id or not sha or not isinstance(payload, dict)
                or payload.get('source') != project.deployment_source):
            continue
        statuses = github_json(project, f'/deployments/{deployment_id}/statuses', per_page=1)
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
        self.wake = Event()
        self.pending = set()
        self.in_flight = None
        self.initial_refreshes = deque()

    def snapshot(self, project):
        with self.lock:
            return dict(self.values.get(project, {}))

    def ensure_initial(self, project):
        with self.lock:
            if project not in self.values and project != self.in_flight:
                self.pending.add(project)
                self.wake.set()

    def refresh(self, project):
        for source, fetch in (('actions', workflow_snapshot), ('deployments', deployment_snapshot)):
            try:
                data = fetch(project)
                entry = {'state': 'current', 'checked_at': now(), 'data': data}
            except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
                previous = self.snapshot(project).get(source, {})
                entry = {**previous, 'state': 'stale' if previous.get('data') else 'unavailable'}
            with self.lock:
                self.values.setdefault(project, {})[source] = entry

    def start(self):
        def collect():
            last = None
            next_regular = monotonic()
            while not self.stop.is_set():
                registered = projects()
                now_time = monotonic()
                with self.lock:
                    self.values = {project: value for project, value in self.values.items()
                                   if registered.get(project.name) == project}
                    self.pending = {project for project in self.pending
                                    if registered.get(project.name) == project and project not in self.values}
                    while self.initial_refreshes and now_time - self.initial_refreshes[0] >= INITIAL_REFRESH_WINDOW:
                        self.initial_refreshes.popleft()
                    if self.pending and len(self.initial_refreshes) < INITIAL_REFRESH_LIMIT:
                        project = next(project for project in registered.values() if project in self.pending)
                        self.pending.remove(project)
                        self.initial_refreshes.append(now_time)
                    elif now_time >= next_regular:
                        ordered = list(registered)
                        index = (ordered.index(last) + 1) % len(ordered) if last in registered else 0
                        last = ordered[index]
                        project = registered[last]
                        self.pending.discard(project)
                        next_regular = now_time + REFRESH_SECONDS
                    else:
                        project = None
                    self.in_flight = project
                if project is None:
                    self.wake.wait(min(DISCOVERY_SECONDS, max(0, next_regular - now_time)))
                    self.wake.clear()
                    continue
                self.refresh(project)
                with self.lock:
                    self.in_flight = None

        thread = Thread(target=collect, name='cicd-github', daemon=True)
        thread.start()
        return thread


def probe_ready(port, path):
    connection = HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        connection.request('GET', path)
        return 200 <= connection.getresponse().status < 300
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


def open_state(path):
    if path.parent.is_symlink():
        raise OSError('State directory is a symlink')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    stream = os.fdopen(fd, 'rb')
    if not trusted(os.fstat(stream.fileno()), stat.S_ISREG):
        stream.close()
        raise OSError('Expected a trusted regular state file')
    return stream


def state_sha(path):
    try:
        with open_state(path) as stream:
            state = json.loads(stream.read(4096))
        return revision(state.get('sha')) if isinstance(state, dict) else None
    except (OSError, ValueError, RecursionError):
        return None


def current_sha(root):
    try:
        target = (root / 'current').resolve(strict=True)
        if target.parent == root / 'releases' and target.is_dir():
            return revision(target.name)
    except (OSError, RuntimeError):
        pass
    return None


def local_events(root):
    try:
        with open_state(root / 'logs' / 'deploy.jsonl') as stream:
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


def unit_states(project):
    units = {}
    names = [name for name in (project.app_unit, project.pull_unit, project.timer_unit) if name]
    try:
        output = systemctl(
            'show', '--property=Id,LoadState,ActiveState,Result,UnitFileState',
            *names,
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return units
    for block in output.split('\n\n'):
        fields = dict(line.split('=', 1) for line in block.splitlines() if '=' in line)
        if fields.get('Id') in names:
            units[fields['Id']] = {
                'available': fields.get('LoadState') == 'loaded',
                'state': word(fields.get('ActiveState')), 'result': word(fields.get('Result')),
                'enabled': word(fields.get('UnitFileState')),
            }
    return units


def pi_snapshot(project, is_ready):
    root = project.root
    if root is None:
        return {'configured': False}
    units = unit_states(project)
    raspy = project.name == RASPY_NAME
    ready = is_ready() if raspy else None
    if project.readiness is not None:
        ready = probe_ready(*project.readiness)
    return {
        'configured': True, 'checked_at': now(), 'running_sha': RELEASE_ROOT.name if raspy else None,
        'current_sha': current_sha(root), 'known_good_sha': state_sha(root / 'last-good.json'),
        'pending': (root / 'pending.json').is_file(), 'ready': ready,
        'app': units.get(project.app_unit), 'has_app_unit': project.app_service,
        'pull': units.get(project.pull_unit),
        'timer': units.get(project.timer_unit), 'events': local_events(root),
    }
