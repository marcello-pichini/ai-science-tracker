import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

spec = importlib.util.spec_from_file_location('zenodo_upload', Path(__file__).parents[1] / 'scripts/zenodo_upload.py')
z = importlib.util.module_from_spec(spec)
spec.loader.exec_module(z)


class ResumeTests(unittest.TestCase):
    def test_resume_and_server_error(self):
        for lands in (False, True):
            with self.subTest(lands=lands), tempfile.TemporaryDirectory() as folder:
                Path(folder, 'sample.txt').write_bytes(b'sample')
                remote = {'filename': 'sample.txt', 'filesize': 6, 'checksum': hashlib.md5(b'sample').hexdigest()}
                draft = {'id': 2, 'conceptrecid': z.VULNERABILITY_CONCEPT, 'submitted': False,
                         'links': {'bucket': z.API + '/files/test'}, 'files': []}
                streams = []
                def call(method, url, **kw):
                    if method == 'GET':
                        return draft
                    self.assertEqual(method, 'PUT')
                    streams.append(kw['data'])
                    self.assertEqual(kw['data'].read(), b'sample')
                    if len(streams) == 1:
                        if lands:
                            draft['files'] = [remote]
                        raise HTTPError(url, 500, 'server error', {}, None)
                    draft['files'] = [remote]
                with patch.object(z, 'call', side_effect=call), patch('time.sleep'):
                    z.upload_vulnerability_files(folder, draft, {'id': 1})
                    self.assertEqual(len(streams), 1 if lands else 2)
                    z.upload_vulnerability_files(folder, draft, {'id': 1})
                    self.assertEqual(len(streams), 1 if lands else 2)

    def test_unrelated_and_unexpected_files_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'sample.txt').write_bytes(b'sample')
            draft = {'id': 2, 'conceptrecid': 'other', 'submitted': False, 'links': {'bucket': z.API + '/files/test'}}
            with self.assertRaises(ValueError):
                z.checked_draft(draft, {'id': 1})
            draft.update(conceptrecid=z.VULNERABILITY_CONCEPT, files=[{'filename': 'unrelated'}])
            with patch.object(z, 'call', return_value=draft) as call, self.assertRaises(ValueError):
                z.upload_vulnerability_files(folder, draft, {'id': 1})
            self.assertEqual([c.args[0] for c in call.call_args_list], ['GET'])

    def test_retry_bound(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'sample.txt').write_bytes(b'sample')
            draft = {'id': 2, 'conceptrecid': z.VULNERABILITY_CONCEPT, 'submitted': False,
                     'links': {'bucket': z.API + '/files/test'}, 'files': []}
            def call(method, url, **kw):
                if method == 'GET':
                    return draft
                raise HTTPError(url, 500, 'server error', {}, None)
            with patch.object(z, 'call', side_effect=call) as mocked, patch('time.sleep'), self.assertRaises(HTTPError):
                z.upload_vulnerability_files(folder, draft, {'id': 1})
            self.assertEqual(sum(c.args[0] == 'PUT' for c in mocked.call_args_list), 3)

    def test_latest_selection_and_expected_draft(self):
        record = {'id': 1, 'conceptrecid': z.VULNERABILITY_CONCEPT, 'metadata': {'title': z.TITLE},
                  'links': {'latest': z.API + '/records/1/versions/latest'}}
        published = dict(record, submitted=True)
        with patch.object(z, 'call', side_effect=[record, record, published]):
            self.assertEqual(z.vulnerability_latest()['id'], 1)
        draft = {'id': 2, 'conceptrecid': z.VULNERABILITY_CONCEPT, 'submitted': False,
                 'links': {'bucket': z.API + '/files/test'}}
        with patch.dict(z.os.environ, {'ZENODO_EXPECTED_DRAFT_ID': '3'}), self.assertRaises(ValueError):
            z.checked_draft(draft, published)

    def test_authenticated_host_guard(self):
        with self.assertRaises(ValueError):
            z.call('GET', 'https://example.org/api/records/1')
        with self.assertRaises(ValueError):
            z.ZenodoRedirectHandler().redirect_request(None, None, 302, '', {}, 'https://example.org/')

    def test_selected_published_version_must_be_latest(self):
        record = {'id': 1, 'links': {'latest': z.API + '/records/1/versions/latest'}}
        with patch.dict(z.os.environ, {'ZENODO_EXPECTED_PUBLISHED_ID': '1'}), patch.object(z, 'call', side_effect=[record, {'id': 2}]), self.assertRaises(ValueError):
            z.vulnerability_latest()

    def test_explicit_draft_never_creates_deposition(self):
        published = {'id': 1, 'submitted': True, 'metadata': {'version': 'old', 'title': z.TITLE}}
        draft = {'id': 2, 'conceptrecid': z.VULNERABILITY_CONCEPT, 'submitted': False,
                 'links': {'bucket': z.API + '/files/test'}}
        with patch.dict(z.os.environ, {'ZENODO_EXPECTED_DRAFT_ID': '2'}), patch.object(z, 'vulnerability_latest', return_value=published), patch.object(z, 'upload_vulnerability_files'), patch.object(z, 'call', side_effect=[draft, {}, {}]) as call:
            z.main('unused', 'new')
        self.assertEqual([c.args[0] for c in call.call_args_list], ['GET', 'PUT', 'POST'])
        self.assertTrue(call.call_args_list[-1].args[1].endswith('/2/actions/publish'))
