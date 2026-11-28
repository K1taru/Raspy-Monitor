import hashlib
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import zipfile


SOURCE = Path(__file__).resolve().parents[1] / 'scripts/pi-cicd/pull-service.py'
spec = importlib.util.spec_from_file_location('pull_service', SOURCE)
pull = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pull)
SHA = 'a' * 40
OLD_SHA = 'b' * 40


class PullServiceTests(unittest.TestCase):
    def test_deployment_api_uses_exact_sha_and_no_automatic_merge(self):
        calls = []

        def fake_api(path, token, payload=None):
            calls.append((path, token, payload))
            if path == '/deployments':
                return {'id': 17, 'sha': SHA}
            if path.endswith('?per_page=1'):
                return []
            return {'state': payload['state']}

        with patch.object(pull, 'api_json', side_effect=fake_api):
            self.assertEqual(pull.create_deployment(SHA, 'token', 42), 17)
            pull.set_deployment_status(17, 'token', 'in_progress', 'Applying release')
            pull.set_deployment_status(17, 'token', 'success', 'Pi release is healthy')
        deployment = calls[0][2]
        self.assertEqual(deployment['ref'], SHA)
        self.assertEqual(deployment['environment'], 'production')
        self.assertIs(deployment['auto_merge'], False)
        self.assertEqual(deployment['required_contexts'], [])
        self.assertEqual(deployment['payload']['run_id'], 42)
        self.assertEqual([call[2]['state'] for call in calls if call[0].endswith('/statuses')],
                         ['in_progress', 'success'])

    def test_current_healthy_release_is_reported_only_once(self):
        statuses = []
        with patch.object(pull, 'deployment_for', return_value=17), \
             patch.object(pull, 'deployment_status', side_effect=lambda *args: statuses[-1] if statuses else None), \
             patch.object(pull, 'api_json', side_effect=lambda path, token, payload: statuses.append(payload['state']) or {'state': payload['state']}), \
             patch.object(pull, 'release_healthy', return_value=True):
            pull.report_current(Path('/unused'), SHA, 'token')
            pull.report_current(Path('/unused'), SHA, 'token')
        self.assertEqual(statuses, ['success'])

    def test_current_release_creates_deployment_when_reporting_is_installed(self):
        with patch.object(pull, 'deployment_for', return_value=None), \
             patch.object(pull, 'create_deployment', return_value=17) as create, \
             patch.object(pull, 'set_deployment_status') as status, \
             patch.object(pull, 'release_healthy', return_value=True):
            pull.report_current(Path('/unused'), SHA, 'token')
        create.assert_called_once_with(SHA, 'token')
        status.assert_called_once_with(17, 'token', 'success', 'Pi release is healthy')

    def test_health_requires_current_to_point_at_recorded_release(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            target = state / 'releases' / SHA
            target.mkdir(parents=True)
            current = state / 'current'
            current.symlink_to(target)
            with patch.object(pull, 'ready', return_value=True) as probe:
                self.assertTrue(pull.release_healthy(state, SHA))
                self.assertFalse(pull.release_healthy(state, OLD_SHA))
            self.assertEqual(probe.call_count, 1)

    def test_successful_pi_activation_reports_success(self):
        self._run_deployment_case(deploy_code=0, activate=True, expected='success')

    def test_healthy_rollback_reports_failure(self):
        self._run_deployment_case(deploy_code=1, activate=False, expected='failure')

    def test_unhealthy_rollback_reports_error(self):
        self._run_deployment_case(deploy_code=1, activate=False, expected='error', healthy=False)

    def test_failed_hosted_build_creates_no_deployment(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            state = repo / '.deploy'
            state.mkdir()
            (state / 'last-good.json').write_text(json.dumps({'sha': OLD_SHA}))
            with patch.object(pull, 'REPO', repo), \
                 patch.object(pull.os, 'getuid', return_value=1000), \
                 patch.object(pull.pwd, 'getpwuid', return_value=SimpleNamespace(pw_name='k1taru')), \
                 patch.object(pull.subprocess, 'run', return_value=SimpleNamespace(stdout=pull.REMOTE + '\n')), \
                 patch.object(pull, 'main_sha', return_value=SHA), \
                 patch.object(pull, 'token_from_file', return_value='token'), \
                 patch.object(pull, 'eligible_release', return_value=None), \
                 patch.object(pull, 'report_current') as current, \
                 patch.object(pull, 'create_deployment') as create, \
                 patch.object(sys, 'argv', ['pull-service.py']):
                pull.main()
            current.assert_called_once_with(state, OLD_SHA, 'token')
            create.assert_not_called()

    def _run_deployment_case(self, deploy_code, activate, expected, healthy=True):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            state = repo / '.deploy'
            state.mkdir()
            good_file = state / 'last-good.json'
            good_file.write_text(json.dumps({'sha': OLD_SHA}))
            statuses = []

            def fake_run(command, **kwargs):
                if command[-3:] == ['remote', 'get-url', 'origin']:
                    return SimpleNamespace(stdout=pull.REMOTE + '\n')
                if command[:2] == ['bash', str(state / 'tools/deploy.sh')]:
                    if activate:
                        good_file.write_text(json.dumps({'sha': SHA}))
                    return SimpleNamespace(returncode=deploy_code)
                raise AssertionError(command)

            def fake_download(artifact, token, directory):
                release = directory / 'release.tgz'
                release.write_bytes(b'fixture')
                return release

            with patch.object(pull, 'REPO', repo), \
                 patch.object(pull.os, 'getuid', return_value=1000), \
                 patch.object(pull.pwd, 'getpwuid', return_value=SimpleNamespace(pw_name='k1taru')), \
                 patch.object(pull.subprocess, 'run', side_effect=fake_run), \
                 patch.object(pull, 'main_sha', return_value=SHA), \
                 patch.object(pull, 'token_from_file', return_value='token'), \
                 patch.object(pull, 'eligible_release', return_value=({'id': 42}, {'id': 99})), \
                 patch.object(pull, 'download', side_effect=fake_download), \
                 patch.object(pull, 'report_current'), \
                 patch.object(pull, 'deployment_for', return_value=None), \
                 patch.object(pull, 'create_deployment', return_value=17), \
                 patch.object(pull, 'set_deployment_status', side_effect=lambda *args: statuses.append(args[2])), \
                 patch.object(pull, 'release_healthy', return_value=healthy), \
                 patch.object(sys, 'argv', ['pull-service.py']):
                if expected == 'success':
                    pull.main()
                else:
                    with self.assertRaises(RuntimeError):
                        pull.main()
            self.assertEqual(statuses, ['in_progress', expected])

    def test_only_successful_first_attempt_main_push_is_eligible(self):
        base = {
            'head_sha': SHA, 'head_branch': 'main', 'event': 'push',
            'status': 'completed', 'conclusion': 'success', 'run_attempt': 1,
            'actor': {'login': 'K1taru'},
            'repository': {'full_name': 'K1taru/Raspy-Monitor'}, 'id': 42,
        }
        self.assertEqual(pull.select_run({'workflow_runs': [base]}, SHA), base)
        for change in ({'head_sha': 'b' * 40}, {'event': 'pull_request'},
                       {'conclusion': 'failure'}, {'run_attempt': 2},
                       {'actor': {'login': 'someone-else'}},
                       {'repository': {'full_name': 'someone/fork'}}):
            with self.subTest(change=change):
                self.assertIsNone(pull.select_run({'workflow_runs': [{**base, **change}]}, SHA))

    def test_artifact_must_match_run_sha_and_digest(self):
        artifact = {
            'id': 99, 'name': f'raspy-monitor-{SHA}-1', 'expired': False,
            'workflow_run': {'id': 42}, 'digest': 'sha256:' + 'b' * 64,
        }
        self.assertEqual(pull.select_artifact({'artifacts': [artifact]}, SHA, 42), artifact)
        self.assertIsNone(pull.select_artifact({'artifacts': [artifact]}, SHA, 43))
        self.assertIsNone(pull.select_artifact(
            {'artifacts': [{**artifact, 'expired': True}]}, SHA, 42))

    def test_download_checks_archive_digest_and_shape(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w') as bundle:
            bundle.writestr('release.tgz', b'tested release')
        blob = output.getvalue()
        artifact = {'id': 99, 'digest': 'sha256:' + hashlib.sha256(blob).hexdigest()}

        class Redirect:
            def open(self, request, timeout):
                raise urllib.error.HTTPError(request.full_url, 302, 'Found',
                                             {'Location': 'https://example.test/artifact'}, None)

        with tempfile.TemporaryDirectory() as folder:
            with patch.object(pull.urllib.request, 'build_opener', return_value=Redirect()), \
                 patch.object(pull.urllib.request, 'urlopen', side_effect=lambda *a, **k: io.BytesIO(blob)):
                release = pull.download(artifact, 'read-only-token', Path(folder))
                self.assertEqual(release.read_bytes(), b'tested release')
                with self.assertRaisesRegex(RuntimeError, 'digest mismatch'):
                    pull.download({**artifact, 'digest': 'sha256:' + '0' * 64},
                                  'read-only-token', Path(folder))

    def test_bootstrap_download_uses_current_main_without_a_baseline(self):
        def git_result(command, **kwargs):
            if command[-3:] == ['remote', 'get-url', 'origin']:
                return SimpleNamespace(stdout=pull.REMOTE + '\n')
            if command[-2:] == ['rev-parse', 'HEAD']:
                return SimpleNamespace(stdout=SHA + '\n')
            if command[-3:] == ['symbolic-ref', '-q', 'HEAD']:
                return SimpleNamespace(stdout='refs/heads/main\n')
            raise AssertionError(command)

        def fake_download(artifact, token, directory):
            release = directory / 'release.tgz'
            marker = (SHA + '\n').encode()
            with tarfile.open(release, 'w:gz') as bundle:
                info = tarfile.TarInfo('PI_BUILD_SHA')
                info.size = len(marker)
                bundle.addfile(info, io.BytesIO(marker))
            return release

        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            (repo / '.deploy').mkdir()
            with patch.object(pull, 'REPO', repo), \
                 patch.object(pull.os, 'getuid', return_value=1000), \
                 patch.object(pull.pwd, 'getpwuid', return_value=SimpleNamespace(pw_name='k1taru')), \
                 patch.object(pull.subprocess, 'run', side_effect=git_result), \
                 patch.object(pull, 'main_sha', return_value=SHA), \
                 patch.object(pull, 'token_from_file', return_value='read-only-token'), \
                 patch.object(pull, 'eligible_release', return_value=({'id': 42}, {'id': 99})), \
                 patch.object(pull, 'download', side_effect=fake_download), \
                 patch.object(sys, 'argv', ['pull-service.py', '--bootstrap-download']):
                pull.main()
            saved = repo / '.deploy/bootstrap' / SHA / 'release.tgz'
            self.assertTrue(saved.is_file())
            pull.verify_marker(saved, SHA)
            with self.assertRaisesRegex(RuntimeError, 'SHA does not match'):
                pull.verify_marker(saved, 'b' * 40)


if __name__ == '__main__':
    unittest.main()
