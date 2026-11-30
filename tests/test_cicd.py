"""Fixtures for the dashboard's independent GitHub and Pi observations."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from services import cicd


HEAD = 'b' * 40
BASELINE = 'a' * 40
TIME = '2026-11-30T10:00:00+00:00'


class DashboardTests(unittest.TestCase):
    def test_failed_current_build_is_visible_and_cached_on_github_error(self):
        run = {
            'id': 123, 'head_sha': HEAD, 'status': 'completed', 'conclusion': 'failure',
            'actor': {'login': 'K1taru'}, 'run_attempt': 1, 'updated_at': TIME,
        }
        monitor = cicd.GitHubMonitor()
        with patch.object(cicd, 'github_json', side_effect=[
            {'object': {'sha': HEAD}}, {'workflow_runs': [run]},
            {'workflow_runs': [dict(run, id=456, run_attempt=2), run]},
            [{'id': 200, 'sha': BASELINE, 'payload': {'source': 'raspy-monitor-pull'}}],
            [{'state': 'success', 'created_at': TIME}],
        ]):
            monitor.refresh()
        initial = monitor.snapshot()
        self.assertEqual(initial['actions']['data']['main_run']['conclusion'], 'failure')
        self.assertEqual(initial['actions']['data']['main_run']['id'], '123')
        self.assertEqual(initial['deployments']['data']['deployments'][0]['sha'], BASELINE)

        with patch.object(cicd, 'github_json', side_effect=[OSError, []]):
            monitor.refresh()
        result = monitor.snapshot()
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
            (root / 'pending.json').write_text('{}')
            logs = root / 'logs'
            logs.mkdir()
            event = {'sha': HEAD, 'time': TIME, 'stage': 'health', 'outcome': 'rolled-back',
                     'run': '100', 'extra': 'private field'}
            (logs / 'deploy.jsonl').write_text('invalid line\n' + json.dumps(event) + '\n')
            unit = ('Id=raspy-monitor-pull.service\nLoadState=loaded\n'
                    'ActiveState=failed\nResult=exit-code\n')
            with patch.object(cicd, 'RELEASE_ROOT', baseline), patch.object(cicd, 'systemctl', return_value=unit):
                snapshot = cicd.pi_snapshot(lambda: False)
            self.assertEqual(snapshot['running_sha'], BASELINE)
            self.assertEqual(snapshot['current_sha'], HEAD)
            self.assertEqual(snapshot['known_good_sha'], BASELINE)
            self.assertEqual(snapshot['pull']['result'], 'exit-code')
            self.assertFalse(snapshot['ready'])
            self.assertTrue(snapshot['pending'])
            self.assertEqual(snapshot['events'], [{key: value for key, value in event.items() if key != 'extra'}])
