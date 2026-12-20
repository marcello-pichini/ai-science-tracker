import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import indexnow_delivery as delivery


BASE = 'a' * 40
HEAD = 'c' * 40
REPO = 'owner/catalog'


class DeliveryTests(unittest.TestCase):
    def test_newest_trusted_receipt_across_pages_and_reruns(self):
        def artifact(identifier, date, run, sha):
            return {'id': identifier, 'created_at': date, 'workflow_run': {'id': run},
                    'name': f'indexnow-receipt-v1-{sha}-1'}

        old = artifact(7, '2026-11-25', 1, '1' * 40)
        latest = artifact(9, '2026-12-04', 2, BASE)
        forged = artifact(10, '2026-12-05', 3, HEAD)
        trusted = {'path': '.github/workflows/indexnow.yml', 'head_branch': 'main',
                   'head_repository': {'full_name': REPO}, 'event': 'workflow_dispatch'}

        def fetch(path):
            if 'page=100&page=1' in path:
                return {'artifacts': [old] * 99 + [forged]}
            if 'page=100&page=2' in path:
                return {'artifacts': [latest]}
            if path.endswith('/runs/3'):
                return dict(trusted, event='pull_request')
            return trusted

        self.assertEqual(delivery.last_delivery(REPO, fetch), BASE)
        latest['expired'] = True
        self.assertEqual(delivery.last_delivery(REPO, fetch), BASE)
        latest['name'] = 'github-pages-1'
        self.assertEqual(delivery.last_delivery(REPO, fetch), '1' * 40)

    def test_recovery_requires_a_previously_successful_pages_deployment(self):
        deployments = [{'sha': BASE, 'id': 31}]
        fetch = Mock(side_effect=[deployments, [{'state': 'inactive'}, {'state': 'success'}]])
        delivery.verify_recovery_deployment(REPO, BASE, fetch)
        fetch.assert_called_with(f'repos/{REPO}/deployments/31/statuses?per_page=100')
        with self.assertRaises(ValueError):
            delivery.verify_recovery_deployment(REPO, BASE, Mock(side_effect=[deployments, [{'state': 'failure'}]]))

    def test_manual_reconciliation_requires_an_unchanged_deployed_snapshot(self):
        reviewed = 'b' * 40
        with patch.object(delivery, 'verify_recovery_deployment') as verify, patch.object(subprocess, 'run') as git:
            with self.assertRaises(ValueError):
                delivery.reconciled_base(REPO, BASE, HEAD, 'main')
            self.assertEqual(delivery.reconciled_base(REPO, BASE, HEAD, reviewed), reviewed)
            verify.assert_called_once_with(REPO, reviewed)
            git.assert_called_with(['git', 'diff', '--quiet', reviewed, HEAD, '--', 'site', 'data', 'api'], check=True)
            git.side_effect = [None, None, subprocess.CalledProcessError(1, 'git')]
            with self.assertRaises(subprocess.CalledProcessError):
                delivery.reconciled_base(REPO, BASE, HEAD, reviewed)

    def test_read_errors_propagate(self):
        with self.assertRaises(OSError):
            delivery.last_delivery(REPO, Mock(side_effect=OSError('GitHub unavailable')))

    def test_missing_receipt_rollout_and_manual_recovery(self):
        with patch.object(subprocess, 'run') as git:
            self.assertEqual(delivery.choose_base(None, '', HEAD, True), delivery.MIGRATION_BASE)
            git.assert_called_once_with(['git', 'merge-base', '--is-ancestor', delivery.MIGRATION_BASE, HEAD],
                                        check=True)
            self.assertEqual(delivery.choose_base(None, BASE, HEAD, False), BASE)
        for previous, recovery in ((None, ''), (None, 'HEAD~1'), (BASE, HEAD)):
            with self.subTest(previous=previous, recovery=recovery), self.assertRaises(ValueError):
                delivery.choose_base(previous, recovery, HEAD, False)
        with patch.object(subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'git')):
            with self.assertRaises(subprocess.CalledProcessError):
                delivery.choose_base(BASE, None, HEAD, False)

    def test_reconcile_verified_current_deployment_from_last_delivery(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'github_output'
            env = {'RUNNER_TEMP': directory, 'GITHUB_OUTPUT': str(output), 'GITHUB_REPOSITORY': REPO,
                   'RECOVERY_BASE': ''}
            with (patch.dict(os.environ, env),
                  patch.object(delivery, 'select', return_value={'deployed_sha': HEAD, 'deployment_id': 3}) as select,
                  patch.object(delivery, 'last_delivery', return_value=BASE) as latest,
                  patch.object(subprocess, 'check_output', return_value=HEAD),
                  patch.object(subprocess, 'run') as run):
                # A dispatch deployed the intermediate commit; a later push wakes the relay.
                # A failed batch must not write a cursor or enable the receipt upload.
                def fail_notify(args, **kwargs):
                    if args[0] == 'python3':
                        raise subprocess.CalledProcessError(1, args)
                run.side_effect = fail_notify
                with self.assertRaises(subprocess.CalledProcessError):
                    delivery.main()
                receipt = Path(directory) / 'receipt.json'
                self.assertFalse(receipt.exists())
                self.assertFalse(output.exists())

                run.side_effect = None
                delivery.main()
                select.assert_called_with(REPO, require_check=True)
                run.assert_called_with(['python3', 'scripts/indexnow.py', BASE, HEAD], check=True)
                self.assertEqual(json.loads(receipt.read_text()), {'base': BASE, 'head': HEAD, 'deployment_id': 3})
                self.assertEqual(output.read_text().strip(), 'delivered=' + HEAD)

                # A delayed Check now resolves to the same live deployment and cannot rewind the cursor.
                latest.return_value = HEAD
                run.reset_mock()
                delivery.main()
                self.assertNotIn('python3', [call.args[0][0] for call in run.call_args_list])

    def test_receipt_outside_rewritten_history_yields_to_recovery_base(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {'RUNNER_TEMP': directory, 'GITHUB_OUTPUT': str(Path(directory) / 'out'),
                   'GITHUB_REPOSITORY': REPO, 'RECOVERY_BASE': BASE}
            with (patch.dict(os.environ, env),
                  patch.object(delivery, 'select', return_value={'deployed_sha': HEAD, 'deployment_id': 3}),
                  patch.object(delivery, 'last_delivery', return_value='e' * 40),
                  patch.object(delivery, 'verify_recovery_deployment') as verify,
                  patch.object(subprocess, 'check_output', return_value=HEAD),
                  patch.object(subprocess, 'run', side_effect=lambda args, **kw: Mock(
                      returncode=128 if args[1] == 'cat-file' else 0)) as run):
                delivery.main()
                verify.assert_called_once_with(REPO, BASE)
                run.assert_called_with(['python3', 'scripts/indexnow.py', BASE, HEAD], check=True)
