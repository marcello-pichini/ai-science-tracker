"""Publication contracts for unchanged snapshots and existing archive identities."""
import hashlib
from contextlib import chdir, redirect_stdout
import gzip
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
import urllib.error
import zipfile
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import sync_datasets as sync


class DatasetSyncTests(unittest.TestCase):
    def setUp(self):
        identity = patch.object(sync, 'ZENODO_CONCEPTS', {})
        identity.start()
        self.addCleanup(identity.stop)

    def test_zenodo_selects_canonical_series_among_legacy_titles(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json').write_bytes(b'[]\n')
            record = {'id': 42, 'conceptrecid': 21, 'submitted': True,
                      'metadata': {'title': 'Fixture'},
                      'files': [{'filename': 'records.json', 'filesize': 3,
                                 'checksum': hashlib.md5(b'[]\n').hexdigest()}]}
            legacy = dict(record, id=44, conceptrecid=22)
            with patch.object(sync, 'ZENODO_CONCEPTS', {'discoveries': '21'}), \
                    patch.object(sync, 'zenodo_metadata', return_value={'metadata': {'title': 'Fixture'}}), \
                    patch.object(sync.zenodo, 'call', return_value=[legacy, record]):
                result = sync.sync_zenodo('discoveries', folder, 'current')
            self.assertEqual(result['record'], 42)

    def test_digest_ignores_destination_metadata_and_changes_with_payload(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json').write_text('[1]\n')
            original = sync.seal(folder)
            (folder / 'dataset-metadata.json').write_text('{"id":"fixture/example"}')
            self.assertEqual(sync.seal(folder), original)
            (folder / 'records.json').write_text('[2]\n')
            self.assertNotEqual(sync.seal(folder), original)

    def test_zenodo_same_bytes_skip_even_with_different_version_label(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json').write_bytes(b'[]\n')
            previous = {'id': 42, 'conceptrecid': 21, 'submitted': True,
                        'metadata': {'title': 'Fixture', 'version': 'older-label'},
                        'files': [{'filename': 'records.json', 'filesize': 3,
                                   'checksum': hashlib.md5(b'[]\n').hexdigest()}]}
            with patch.object(sync, 'zenodo_metadata', return_value={'metadata': {'title': 'Fixture'}}), \
                    patch.object(sync.zenodo, 'call', return_value=[previous]) as call:
                result = sync.sync_zenodo('discoveries', folder, 'new-label')
            self.assertEqual(result['status'], 'unchanged')
            self.assertEqual(call.call_count, 1)

    def test_zenodo_refuses_new_collection_and_unrelated_pending_snapshot(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json').write_bytes(b'[]\n')
            with patch.object(sync.zenodo, 'call', return_value=[]):
                with self.assertRaisesRegex(ValueError, 'Existing Zenodo collection'):
                    sync.sync_zenodo('discoveries', folder, 'current')
            records = [{'id': 42, 'conceptrecid': 21, 'submitted': True,
                        'metadata': {'title': 'Fixture'}, 'files': []},
                       {'id': 43, 'conceptrecid': 21, 'submitted': False,
                        'metadata': {'title': 'Fixture', 'version': 'unrelated'}}]
            with patch.object(sync, 'zenodo_metadata', return_value={'metadata': {'title': 'Fixture'}}), \
                    patch.object(sync.zenodo, 'call', side_effect=[records, records[1]]) as call:
                with self.assertRaisesRegex(ValueError, 'another snapshot'):
                    sync.sync_zenodo('discoveries', folder, 'current')
                self.assertEqual(call.call_count, 2)

    def test_hub_missing_file_cannot_count_as_success(self):
        client = Mock()
        client.upload_folder.return_value = types.SimpleNamespace(oid='fixture')
        client.list_repo_tree.return_value = []
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json').write_text('[]')
            with patch.dict(sys.modules, {'huggingface_hub': types.SimpleNamespace(HfApi=lambda: client)}):
                with self.assertRaisesRegex(ValueError, 'missing expected files'):
                    sync.sync_huggingface('discoveries', folder)

    def test_only_deployment_workflow_automatically_publishes_all_catalogs(self):
        workflow = (ROOT / '.github/workflows/weekly-release.yml').read_text()
        for kind in sync.COLLECTIONS:
            self.assertIn(kind, workflow)
        self.assertIn('destination: [zenodo, huggingface, kaggle]', workflow)
        self.assertIn('--require-check --require-current', workflow)
        self.assertIn('ref: ${{ needs.release.outputs.sha }}', workflow)
        self.assertIn('cancel-in-progress: false', workflow)
        self.assertIn('git rev-parse --short=12 HEAD:data', workflow)
        for name in ('kaggle.yml', 'component-datasets.yml', 'open-problems-dataset.yml', 'vulnerability-dataset.yml'):
            legacy = (ROOT / '.github/workflows' / name).read_text()
            self.assertNotIn('\n  schedule:', legacy)
            self.assertNotIn('\n  push:', legacy)
            self.assertNotIn('\n  release:', legacy)

    def test_safety_package_uses_actual_source_and_rejects_mismatch(self):
        import safety_release
        index = json.loads((ROOT / 'api/v1/ai-safety/index.json').read_bytes())
        self.assertEqual(safety_release.DIGEST, index['snapshot_sha256'])
        self.assertIn(f"{index['active']['claims']:,}", safety_release.DESCRIPTION)
        with tempfile.TemporaryDirectory() as name:
            with patch.object(safety_release, 'DIGEST', '0' * 64):
                with self.assertRaisesRegex(ValueError, 'Unrecognized release'):
                    safety_release.prepare(Path(name) / 'export')

    def test_rate_limited_upload_rewinds_the_file(self):
        payload = io.BytesIO(b'fixture data')
        received = []

        def call(method, url, **kwargs):
            received.append(kwargs['data'].read())
            if len(received) == 1:
                raise urllib.error.HTTPError(url, 429, 'rate limit', {'Retry-After': '1'}, None)
            return {'ok': True}

        with patch.object(sync.zenodo, 'call', side_effect=call), patch.object(sync.time, 'sleep'):
            sync.zenodo_call('PUT', 'https://zenodo.org/api/files/fixture', data=payload)
        self.assertEqual(received, [b'fixture data', b'fixture data'])

    def test_cli_recovers_a_transient_zenodo_listing_500_without_new_version(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'data').mkdir()
            for filename in ('models.json', 'model-progress.json'):
                (root / 'data' / filename).write_bytes(b'[]\n')
            folder = root / 'export'
            requests = []

            def open_request(request, **kwargs):
                requests.append(request)
                self.assertEqual(request.get_method(), 'GET')
                query = sync.urllib.parse.parse_qs(sync.urllib.parse.urlsplit(request.full_url).query)
                self.assertEqual(query['q'], ['title:"AI Science Tracker Models"'])
                self.assertEqual(query['all_versions'], ['true'])
                if len(requests) == 1:
                    raise urllib.error.HTTPError(request.full_url, 500, 'server error', {'Retry-After': '1'}, None)
                record = {'id': 42, 'conceptrecid': 21, 'submitted': True,
                          'metadata': {'title': 'AI Science Tracker Models', 'version': 'previous'},
                          'files': [{'filename': path.name, 'filesize': path.stat().st_size,
                                     'checksum': hashlib.md5(path.read_bytes()).hexdigest()}
                                    for path in folder.iterdir()]}
                return io.BytesIO(json.dumps([record]).encode())

            output = io.StringIO()
            with chdir(root), redirect_stdout(output), \
                    patch.object(sync.component, 'ROOT', root), \
                    patch.object(sync, 'ZENODO_CONCEPTS', {'ai-models': '21'}), \
                    patch.dict(sync.os.environ, {'ZENODO_TOKEN': 'synthetic-fixture-token'}), \
                    patch.object(sys, 'argv', ['sync_datasets.py', 'ai-models', 'zenodo', str(folder)]), \
                    patch.object(sync.zenodo.urllib.request, 'build_opener', return_value=types.SimpleNamespace(open=open_request)), \
                    patch.object(sync.time, 'sleep'):
                sync.main()
            receipt = json.loads((root / 'work/dataset-sync-receipt.json').read_text())
            self.assertEqual(receipt['result'], {'status': 'unchanged', 'record': 42, 'concept': '21'})
            self.assertEqual(json.loads(output.getvalue()), receipt)
            self.assertEqual(len(requests), 2)
            self.assertEqual(requests[0].full_url, requests[1].full_url)

    def test_persistent_zenodo_get_500_exhausts_bounded_retries(self):
        error = urllib.error.HTTPError('https://zenodo.org/api/deposit/depositions', 500, 'server error', {}, None)
        with patch.object(sync.zenodo, 'call', side_effect=error) as call, \
                patch.object(sync.time, 'sleep'), self.assertRaises(urllib.error.HTTPError):
            sync.zenodo_call('GET', error.url)
        self.assertEqual(call.call_count, 4)

    def test_zenodo_500_does_not_blindly_repeat_mutations(self):
        for method, suffix, kwargs in (
                ('POST', '/actions/newversion', {}), ('POST', '/actions/publish', {}),
                ('DELETE', '/files/fixture', {}), ('PUT', '/files/fixture', {'data': io.BytesIO(b'fixture')})):
            with self.subTest(method=method, suffix=suffix):
                url = 'https://zenodo.org/api/deposit/depositions/42' + suffix
                error = urllib.error.HTTPError(url, 500, 'server error', {}, None)
                with patch.object(sync.zenodo, 'call', side_effect=error) as call, \
                        patch.object(sync.time, 'sleep'), self.assertRaises(urllib.error.HTTPError):
                    sync.zenodo_call(method, url, **kwargs)
                self.assertEqual(call.call_count, 1)

    def test_kaggle_verifies_explicit_version_and_payload_bytes(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json').write_text('[]\n')
            sync.seal(folder)
            client = Mock()

            def download(identifier, path, unzip):
                self.assertEqual(identifier, 'fixture/catalog/9')
                with zipfile.ZipFile(Path(path) / 'catalog.zip', 'w') as archive:
                    for file in folder.iterdir():
                        archive.write(file, file.name)

            client.dataset_download_files.side_effect = download
            sync.verify_kaggle(client, 'fixture/catalog', 9, folder)
            client.dataset_download_files.side_effect = lambda *a, **k: None
            with self.assertRaisesRegex(ValueError, 'download is missing'):
                sync.verify_kaggle(client, 'fixture/catalog', 9, folder)

    def test_new_kaggle_version_download_can_lag_ready_status(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json').write_text('[]\n')
            sync.seal(folder)
            client = Mock()
            calls = []

            def download(identifier, path, unzip):
                calls.append(identifier)
                if len(calls) == 1:
                    error = RuntimeError('Version download is not ready')
                    error.response = types.SimpleNamespace(status_code=404)
                    raise error
                with zipfile.ZipFile(Path(path) / 'catalog.zip', 'w') as archive:
                    for file in folder.iterdir():
                        archive.write(file, file.name)

            client.dataset_download_files.side_effect = download
            with patch.object(sync.time, 'sleep'):
                sync.verify_kaggle(client, 'fixture/catalog', 15, folder)
            self.assertEqual(calls, ['fixture/catalog/15', 'fixture/catalog/15'])

    def test_kaggle_exhausted_propagation_wait_keeps_version_unverified(self):
        client = Mock()
        error = RuntimeError('Version download is not ready')
        error.response = types.SimpleNamespace(status_code=404)
        client.dataset_download_files.side_effect = error
        with patch.object(sync.time, 'sleep') as sleep:
            with self.assertRaisesRegex(TimeoutError, r'v21 download is unverified \(HTTP 404\)'):
                sync.verify_kaggle(client, 'fixture/catalog', 21, Path('.'))
        self.assertEqual(client.dataset_download_files.call_count, 8)
        self.assertTrue(all(call.args == ('fixture/catalog/21',)
                            for call in client.dataset_download_files.call_args_list))
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [10, 20, 40, 60, 60, 60, 60])

    def test_kaggle_missing_or_invalid_current_manifest_never_starts_upload(self):
        client = Mock()
        client.dataset_status.return_value = '{"status":"ready","current_version_number":21}'
        kaggle = types.SimpleNamespace(KaggleApi=lambda: client)
        for code, marker in ((1, None), (0, None), (0, b'not a checksum\n')):
            def download(args, **kwargs):
                self.assertEqual(args[1:5], ['datasets', 'download', '-d', 'marcellopichini/math-attack/21'])
                if marker is not None:
                    (Path(args[args.index('-p') + 1]) / 'content.sha256').write_bytes(marker)
                return types.SimpleNamespace(returncode=code)

            with self.subTest(code=code, marker=marker), \
                    patch.dict(sys.modules, {'kaggle.api.kaggle_api_extended': kaggle}), \
                    patch.object(sync.subprocess, 'run', side_effect=download) as command:
                with self.assertRaisesRegex(RuntimeError, 'v21 checksum is unavailable or invalid; upload deferred'):
                    sync.sync_kaggle('math-attack', Path('.'), 'fixture')
                self.assertEqual(command.call_count, 1)
                client.dataset_download_files.assert_not_called()

    def test_kaggle_current_checksum_still_requires_matching_download_bytes(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json').write_text('[]\n')
            sync.seal(folder)
            client = Mock()
            client.dataset_status.return_value = '{"status":"ready","current_version_number":21}'
            kaggle = types.SimpleNamespace(KaggleApi=lambda: client)

            def download(identifier, path, unzip):
                self.assertEqual(identifier, 'marcellopichini/math-attack/21')
                with zipfile.ZipFile(Path(path) / 'math-attack.zip', 'w') as archive:
                    archive.writestr('records.json', 'different\n')
                    archive.write(folder / 'content.sha256', 'content.sha256')

            client.dataset_download_files.side_effect = download
            with patch.dict(sys.modules, {'kaggle.api.kaggle_api_extended': kaggle}), \
                    patch.object(sync, 'read_kaggle_manifest', return_value=(folder / 'content.sha256').read_bytes()), \
                    patch.object(sync.subprocess, 'run') as command:
                with self.assertRaisesRegex(ValueError, 'Kaggle version bytes differ: records.json'):
                    sync.sync_kaggle('math-attack', folder, 'fixture')
                command.assert_not_called()

    def test_kaggle_gzip_expansion_is_checked_losslessly(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json.gz').write_bytes(gzip.compress(b'[{"id":1}]\n'))
            sync.seal(folder)
            client = Mock()

            def download(identifier, path, unzip):
                self.assertFalse(unzip)
                with zipfile.ZipFile(Path(path) / 'catalog.zip', 'w') as archive:
                    archive.writestr('records.json', gzip.decompress((folder / 'records.json.gz').read_bytes()))
                    archive.write(folder / 'content.sha256', 'content.sha256')

            client.dataset_download_files.side_effect = download
            result = sync.verify_kaggle(client, 'fixture/catalog', 12, folder)
            self.assertEqual(result['lossless_gzip_expansions'][0]['download'], 'records.json')

    def test_interrupted_zenodo_upload_is_reconciled_without_uploading_twice(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'records.json'
            path.write_bytes(b'[]\n')
            uploaded = []

            def call(method, url, **kwargs):
                if method == 'GET':
                    return {'files': uploaded}
                uploaded.append({'filename': path.name, 'filesize': path.stat().st_size,
                                 'checksum': sync.checksum(path, 'md5')})
                raise urllib.error.URLError(BrokenPipeError('Response lost after upload'))

            with patch.object(sync, 'zenodo_call', side_effect=call) as transport:
                sync.upload_zenodo_file('https://zenodo.org/api/deposit/depositions/43',
                                       'https://zenodo.org/api/files/fixture', path)
            self.assertEqual(sum(c.args[0] == 'PUT' for c in transport.call_args_list), 1)

    def test_inherited_zenodo_draft_can_resume_after_metadata_timeout(self):
        self.assert_zenodo_draft_resumes('old')

    def test_blank_zenodo_draft_can_resume_after_interrupted_creation(self):
        self.assert_zenodo_draft_resumes(None)

    def assert_zenodo_draft_resumes(self, draft_version):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            path = folder / 'records.json'
            path.write_bytes(b'[]\n')
            previous = {'id': 42, 'conceptrecid': 21, 'submitted': True,
                        'metadata': {'title': 'Fixture', 'version': 'old'}, 'files': []}
            draft = {'id': 43, 'conceptrecid': 21, 'submitted': False,
                     'metadata': {'title': 'Fixture', 'version': draft_version}, 'files': [],
                     'links': {'bucket': 'https://zenodo.org/api/files/fixture'}}

            def call(method, url, **kwargs):
                if '?' in url:
                    # The default listing hides a published predecessor when its draft is newer.
                    self.assertIn('all_versions=true', url)
                    return [previous, draft]
                if method == 'PUT':
                    draft['metadata'] = kwargs['body']['metadata']
                if method == 'POST':
                    return {'id': 43, 'conceptrecid': 21, 'submitted': True}
                return draft

            def upload(*args):
                draft['files'] = [{'filename': path.name, 'filesize': path.stat().st_size,
                                   'checksum': sync.checksum(path, 'md5')}]

            with patch.object(sync, 'zenodo_metadata', return_value={'metadata': {'title': 'Fixture', 'version': 'new'}}), \
                    patch.object(sync, 'zenodo_call', side_effect=call), \
                    patch.object(sync, 'upload_zenodo_file', side_effect=upload):
                self.assertEqual(sync.sync_zenodo('discoveries', folder, 'new')['record'], 43)

    def test_control_requests_have_a_shorter_bound_than_large_uploads(self):
        opener = Mock()
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b'{}'
        opener.open.return_value = response
        with patch.dict(sync.os.environ, {'ZENODO_TOKEN': 'synthetic-fixture-token'}), \
                patch.object(sync.zenodo.urllib.request, 'build_opener', return_value=opener):
            sync.zenodo.call('GET', 'https://zenodo.org/api/deposit/depositions/42')
            control = opener.open.call_args.kwargs['timeout']
            sync.zenodo.call('PUT', 'https://zenodo.org/api/files/fixture/records.gz',
                             data=io.BytesIO(b'fixture'), size=800 * 1024 * 1024)
            upload = opener.open.call_args.kwargs['timeout']
        self.assertLessEqual(control, 120)
        self.assertGreater(upload, control)
        self.assertLessEqual(upload, 3600)

    def test_superseded_draft_requires_exact_immutable_public_archive(self):
        payload = b'[{"id":1}]\n'
        state = (hashlib.sha256(payload).hexdigest() + '  records.json\n').encode()
        version = hashlib.sha256(state).hexdigest()[:16]
        revision = 'a' * 40

        def get(url):
            if '/commits/' in url:
                return io.BytesIO(json.dumps([{'id': revision}]).encode())
            self.assertIn('/resolve/' + revision + '/', url)
            return io.BytesIO(state if url.endswith('content.sha256') else payload)

        with patch.object(sync, 'get', side_effect=get):
            result = sync.public_archive_files('math-attack', version, ['records.json'])
        self.assertEqual(result['files']['records.json'], (hashlib.md5(payload).hexdigest(), len(payload)))
        self.assertEqual(result['commit'], revision)
        self.assertIsNone(sync.public_archive_files('math-attack', 'unrelated-manual-draft', []))


if __name__ == '__main__':
    unittest.main()
