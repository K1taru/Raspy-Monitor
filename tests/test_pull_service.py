import hashlib
import importlib.util
import io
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


class PullServiceTests(unittest.TestCase):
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
