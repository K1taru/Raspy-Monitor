"""Observe GitHub Actions on a hosted runner. All GitHub requests are GET."""
import datetime as dt
import json
import os
import re
import time
import urllib.parse
import urllib.request

from notify import NoRedirect, notify

NOW = dt.datetime.now(dt.timezone.utc)


def age(value):
    return (NOW - dt.datetime.fromisoformat(value.replace('Z', '+00:00'))).total_seconds()


def get(path):
    opener = urllib.request.build_opener(NoRedirect())
    for attempt in range(3):
        try:
            request = urllib.request.Request('https://api.github.com/' + path, headers={
                'Accept': 'application/vnd.github+json',
                'X-GitHub-Api-Version': '2022-11-28',
                'Authorization': 'Bearer ' + os.environ['WATCHDOG_TOKEN'],
            })
            with opener.open(request, timeout=12) as response:
                return json.load(response)
        except (OSError, ValueError):
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError('GitHub API request failed')


def pages(path, key):
    separator = '&' if '?' in path else '?'
    for page in range(1, 11):
        result = get(f'{path}{separator}per_page=100&page={page}')[key]
        yield from result
        if len(result) < 100:
            return
    raise RuntimeError('Response exceeds watchdog pagination limit')


def inspect(target):
    repo = target['repo']
    label = target.get('label', 'raspy')
    group_id = target.get('runner_group_id')
    org = target.get('runner_org')
    if not re.fullmatch(r'K1taru/[A-Za-z0-9_.-]+', repo) or (
        org and (not re.fullmatch(r'[A-Za-z0-9-]+', org) or not isinstance(group_id, int))
    ):
        raise ValueError('invalid watchdog target')
    scope = f'orgs/{org}/actions/runner-groups/{group_id}' if org else f'repos/{repo}/actions'
    matching = [r for r in pages(f'{scope}/runners', 'runners')
                if label.lower() in {x['name'].lower() for x in r['labels']}]
    delivered = True
    offline = not any(r['status'] == 'online' for r in matching)
    if offline or any(r['status'] != 'online' for r in matching):
        stage = 'runner-offline' if offline else 'runner-redundancy-degraded'
        sha = get(f'repos/{repo}/commits/main')['sha']
        delivered = notify(stage, 'not-rolled-back; runner capacity reduced', repo, sha)
    since = (NOW - dt.timedelta(hours=26)).strftime('%Y-%m-%dT%H:%M:%SZ')
    query = urllib.parse.urlencode({'created': '>=' + since})
    path = f'repos/{repo}/actions/workflows/ci.yml/runs?{query}'
    limit = int(target.get('queue_minutes', 15)) * 60
    for run in pages(path, 'workflow_runs'):
        if run['status'] != 'completed' and run['event'] == 'push' and run['head_branch'] == 'main':
            jobs = {job['name'].split(' / ')[-1]: job for job in
                    pages(f"repos/{repo}/actions/runs/{run['id']}/jobs", 'jobs')}
            predecessors = [jobs[name] for name in ('Hosted tests and build', 'Publish container image') if name in jobs]
            if not predecessors or any(job.get('conclusion') != 'success' for job in predecessors):
                continue
            for name, job in jobs.items():
                # Some queued jobs have no runner/labels assigned yet. Match the generated job name too.
                if name == 'Deploy to server' and job['status'] in ('queued', 'pending', 'waiting'):
                    since_queue = job.get('created_at') or run['updated_at']
                    if age(since_queue) >= limit:
                        delivered = notify('deploy-queued', 'not-rolled-back; waiting for capacity',
                                           repo, run['head_sha']) and delivered
        elif run['status'] == 'completed' and age(run['updated_at']) <= 1800:
            conclusion = run.get('conclusion')
            if conclusion in ('failure', 'cancelled', 'timed_out', 'action_required', 'startup_failure'):
                delivered = notify('workflow-' + conclusion, 'rollback-unknown; inspect Actions job',
                                   repo, run['head_sha']) and delivered
    return delivered


def main():
    try:
        targets = json.loads(os.environ['WATCHDOG_TARGETS'])
        if not isinstance(targets, list) or not targets:
            raise ValueError('targets must be a nonempty list')
    except (ValueError, KeyError):
        notify('watchdog-config', 'monitoring-impaired; rollback-unknown')
        return 1
    success = True
    for target in targets:
        try:
            success = inspect(target) and success
        except (RuntimeError, ValueError, KeyError, TypeError, AttributeError):
            repo = target.get('repo', 'unknown') if isinstance(target, dict) else 'unknown'
            notify('watchdog-api-or-config', 'monitoring-impaired; rollback-unknown', repo, 'unknown')
            success = False
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
