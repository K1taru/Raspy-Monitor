import hashlib
import importlib.util
import io
from pathlib import Path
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


if __name__ == '__main__':
    unittest.main()
