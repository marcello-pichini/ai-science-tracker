"""Publication contracts for unchanged snapshots and existing archive identities."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
import urllib.error
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import sync_datasets as sync


class DatasetSyncTests(unittest.TestCase):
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
                    patch.object(sync.zenodo, 'call', return_value=records) as call:
                with self.assertRaisesRegex(ValueError, 'another snapshot'):
                    sync.sync_zenodo('discoveries', folder, 'current')
                self.assertEqual(call.call_count, 1)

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

    def test_kaggle_verifies_explicit_version_and_payload_bytes(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'records.json').write_text('[]\n')
            sync.seal(folder)
            client = Mock()

            def download(identifier, path, unzip):
                self.assertEqual(identifier, 'fixture/catalog/9')
                for file in folder.iterdir():
                    (Path(path) / file.name).write_bytes(file.read_bytes())

            client.dataset_download_files.side_effect = download
            sync.verify_kaggle(client, 'fixture/catalog', 9, folder)
            client.dataset_download_files.side_effect = lambda *a, **k: None
            with self.assertRaisesRegex(ValueError, 'bytes differ'):
                sync.verify_kaggle(client, 'fixture/catalog', 9, folder)


if __name__ == '__main__':
    unittest.main()
