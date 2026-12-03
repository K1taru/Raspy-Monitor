"""Fixtures for the dashboard's independent GitHub and Pi observations."""

import json
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from services import cicd
from services import cicd_projects as registry


HEAD = 'b' * 40
BASELINE = 'a' * 40
TIME = '2026-11-30T10:00:00+00:00'


class DashboardTests(unittest.TestCase):
    def test_selected_project_gets_initial_github_check_before_regular_slot(self):
        raspy = registry.Project(registry.RASPY_NAME, None)
        portfolio = registry.Project('Portfolio', None, 'ci.yml', 'portfolio-pull')
        monitor = cicd.GitHubMonitor()
        raspy_checked = Event()
        portfolio_checked = Event()
        seen = []

        def refresh(project):
            seen.append(project.name)
            (raspy_checked if project == raspy else portfolio_checked).set()

        with patch.object(cicd, 'projects', return_value={raspy.name: raspy, portfolio.name: portfolio}), \
             patch.object(cicd, 'REFRESH_SECONDS', 3600), \
             patch.object(monitor, 'refresh', side_effect=refresh):
            thread = monitor.start()
            try:
                self.assertTrue(raspy_checked.wait(3))
                monitor.ensure_initial(portfolio)
                monitor.ensure_initial(portfolio)
                self.assertTrue(portfolio_checked.wait(3))
            finally:
                monitor.stop.set()
                monitor.wake.set()
                thread.join(3)

        self.assertFalse(thread.is_alive())
        self.assertEqual(seen, [raspy.name, portfolio.name])

    def test_failed_current_build_is_visible_and_cached_on_github_error(self):
        run = {
            'id': 123, 'head_sha': HEAD, 'status': 'completed', 'conclusion': 'failure',
            'actor': {'login': 'K1taru'}, 'run_attempt': 1, 'updated_at': TIME,
        }
        monitor = cicd.GitHubMonitor()
        project = registry.projects()[registry.RASPY_NAME]
        other = registry.Project('Other-App', None, 'build.yml', 'other-app-pull')
        with patch.object(cicd, 'github_json', side_effect=[
            {'object': {'sha': HEAD}}, {'workflow_runs': [run]},
            {'workflow_runs': [dict(run, id=456, run_attempt=2), run]},
            [{'id': 200, 'sha': BASELINE, 'payload': {'source': 'raspy-monitor-pull'}}],
            [{'state': 'success', 'created_at': TIME}],
        ]):
            monitor.refresh(project)
        initial = monitor.snapshot(project)
        self.assertEqual(initial['actions']['data']['main_run']['conclusion'], 'failure')
        self.assertEqual(initial['actions']['data']['main_run']['id'], '123')
        self.assertEqual(initial['deployments']['data']['deployments'][0]['sha'], BASELINE)

        with patch.object(cicd, 'github_json', side_effect=[OSError, [
            {'id': 200, 'sha': BASELINE, 'payload': {'source': 'raspy-monitor-pull'}},
        ]]) as github:
            monitor.refresh(other)
            self.assertEqual(github.call_args.args[0], other)
            self.assertEqual(monitor.snapshot(other)['deployments']['data']['deployments'], [])
            self.assertEqual(monitor.snapshot(project), initial)

        with patch.object(cicd, 'github_json', side_effect=[OSError, []]):
            monitor.refresh(project)
        result = monitor.snapshot(project)
        self.assertEqual(result['actions'], {**initial['actions'], 'state': 'stale'})
        self.assertEqual(result['deployments']['state'], 'current')
        self.assertEqual(result['deployments']['data']['deployments'], [])

    def test_pi_snapshot_separates_releases_and_filters_event_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / '.deploy'
            baseline = root / 'releases' / BASELINE
            candidate = root / 'releases' / HEAD
            baseline.mkdir(parents=True)
            candidate.mkdir()
            (root / 'current').symlink_to(candidate)
            (root / 'last-good.json').write_text(json.dumps({'sha': BASELINE}))
            (root / 'last-good.json').chmod(0o600)
            (root / 'pending.json').write_text('{}')
            logs = root / 'logs'
            logs.mkdir()
            event = {'sha': HEAD, 'time': TIME, 'stage': 'health', 'outcome': 'rolled-back',
                     'run': '100', 'extra': 'private field'}
            (logs / 'deploy.jsonl').write_text('invalid line\n' + json.dumps(event) + '\n')
            (logs / 'deploy.jsonl').chmod(0o600)
            unit = ('Id=raspy-monitor-pull.service\nLoadState=loaded\n'
                    'ActiveState=failed\nResult=exit-code\n')
            with patch.object(cicd, 'RELEASE_ROOT', baseline), patch.object(cicd, 'systemctl', return_value=unit):
                project = registry.Project(registry.RASPY_NAME, root, app_service=True)
                snapshot = cicd.pi_snapshot(project, lambda: False)
            self.assertEqual(snapshot['running_sha'], BASELINE)
            self.assertEqual(snapshot['current_sha'], HEAD)
            self.assertEqual(snapshot['known_good_sha'], BASELINE)
            self.assertEqual(snapshot['pull']['result'], 'exit-code')
            self.assertFalse(snapshot['ready'])
            self.assertTrue(snapshot['pending'])
            self.assertEqual(snapshot['events'], [{key: value for key, value in event.items() if key != 'extra'}])

    def test_release_titles_use_workflow_subjects_and_cache_older_commit_lookups(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / '.deploy'
            candidate = root / 'releases' / HEAD
            candidate.mkdir(parents=True)
            (root / 'current').symlink_to(candidate)
            baseline_state = root / 'last-good.json'
            baseline_state.write_text(json.dumps({'sha': BASELINE}))
            baseline_state.chmod(0o600)
            project = registry.Project(registry.RASPY_NAME, root)
            monitor = cicd.GitHubMonitor()
            calls = []

            def github_json(_project, path, **_params):
                calls.append(path)
                if path == '/git/ref/heads/main':
                    return {'object': {'sha': HEAD}}
                if path.endswith('/runs'):
                    return {'workflow_runs': [{
                        'id': 42, 'head_sha': HEAD, 'head_commit': {
                            'message': 'v2.4.0: Improve Pi readiness\n\nInternal release notes',
                        },
                    }]}
                if path == '/deployments':
                    return []
                if path == f'/git/commits/{BASELINE}':
                    if calls.count(path) == 1:
                        raise OSError('GitHub unavailable')
                    return {'sha': BASELINE, 'message': 'v2.3.0: Restore dashboard (#42)\n\nCommit body'}
                self.fail(f'Unexpected GitHub request {path}')

            with patch.object(cicd, 'RELEASE_ROOT', candidate), \
                 patch.object(cicd, 'github_json', side_effect=github_json):
                monitor.refresh(project)
                snapshot = monitor.snapshot(project)
                self.assertEqual(snapshot['actions']['state'], 'current')
                self.assertEqual(snapshot['deployments']['state'], 'current')
                self.assertEqual(snapshot['release_titles'], {HEAD: 'v2.4.0: Improve Pi readiness'})

                monitor.refresh(project)
                monitor.refresh(project)
                self.assertEqual(monitor.snapshot(project)['release_titles'], {
                    HEAD: 'v2.4.0: Improve Pi readiness',
                    BASELINE: 'v2.3.0: Restore dashboard (#42)',
                })
                self.assertEqual(calls.count(f'/git/commits/{BASELINE}'), 2)

    def test_discovery_requires_an_explicit_trusted_descriptor(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            raspy = source / registry.RASPY_NAME / '.deploy'

            def enroll(name, **fields):
                config = source / name / '.deploy' / 'config'
                for folder in (source / name, config.parent, config):
                    folder.mkdir(mode=0o700)
                descriptor = config / 'monitor.json'
                descriptor.write_text(json.dumps({'version': 1, **fields}))
                descriptor.chmod(0o600)
                return descriptor

            (source / 'Plain-Clone').mkdir()
            enroll('Worker', allow_pull=True)
            enroll('Web-App', workflow='build.yaml', app_service=True,
                   readiness={'port': 9000, 'path': '/health/ready'})
            enroll('Wrong-Path', readiness={'port': 80, 'path': '//not-loopback'})
            enroll('External-Host', readiness={'url': 'https://external.test/health'})
            enroll('User-Script', unit='other.service')
            enroll('Writable').chmod(0o666)
            file = enroll('Linked')
            file.unlink()
            file.symlink_to(source / 'Worker' / '.deploy' / 'config' / 'monitor.json')
            enroll('Ambiguous')
            enroll('ambiguous')
            enroll('Worker-pull', app_service=True)  # Collides with Worker's pull service.

            with patch.object(registry, 'deployment_root', return_value=raspy):
                result = registry.projects()
            self.assertEqual(list(result), [registry.RASPY_NAME, 'Web-App'])
            project = result['Web-App']
            self.assertEqual(project.repository, 'K1taru/Web-App')
            self.assertEqual(project.pull_unit, 'web-app-pull.service')
            self.assertFalse(project.allow_pull)
            self.assertEqual(project.readiness, (9000, '/health/ready'))
            with patch.object(cicd, 'probe_ready', return_value=True) as ready, \
                 patch.object(cicd, 'unit_states', return_value={}):
                snapshot = cicd.pi_snapshot(project, lambda: self.fail('Probed the Raspy Monitor process'))
            ready.assert_called_once_with(9000, '/health/ready')
            self.assertTrue(snapshot['ready'])
            self.assertIsNone(snapshot['running_sha'])
