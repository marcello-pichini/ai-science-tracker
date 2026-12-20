"""Select the verified Pages tree and the last completed IndexNow delivery."""
import json
import os
from pathlib import Path
import re
import subprocess

from deployment_state import api, select

RECEIPT = re.compile(r'indexnow-receipt-v1-([0-9a-f]{40})-[0-9]+')
# Base used for the first deployment, before any delivery receipt exists.
MIGRATION_BASE = '7d6b56985d3331f753d9e19913933570972499b6'


def last_delivery(repository, fetch=api):
    prefix = f'repos/{repository}/actions'
    candidates = []
    page = 1
    while True:
        batch = fetch(f'{prefix}/artifacts?per_page=100&page={page}')['artifacts']
        candidates.extend(row for row in batch if RECEIPT.fullmatch(row['name']))
        if len(batch) < 100:
            break
        page += 1
    for artifact in sorted(candidates, key=lambda row: (row['created_at'], row['id']), reverse=True):
        # Artifact names alone are forgeable by another workflow, including a PR.
        run = fetch(f"{prefix}/runs/{artifact['workflow_run']['id']}")
        if (run['path'] == '.github/workflows/indexnow.yml' and run['head_branch'] == 'main'
                and (run['head_repository'] or {}).get('full_name') == repository
                and run['event'] in ('workflow_run', 'workflow_dispatch')):
            # The upload step itself runs only after every notification succeeds.
            # Its authenticated name retains the SHA while its metadata is available.
            return RECEIPT.fullmatch(artifact['name']).group(1)
    return None


def verify_recovery_deployment(repository, sha, fetch=api):
    prefix = f'repos/{repository}/deployments'
    deployments = fetch(f'{prefix}?environment=github-pages&sha={sha}&per_page=100')
    for deployment in deployments:
        if deployment['sha'] == sha:
            statuses = fetch(f"{prefix}/{deployment['id']}/statuses?per_page=100")
            if any(status['state'] == 'success' for status in statuses):
                return
    raise ValueError('The supplied delivery baseline has no confirmed successful Pages deployment')


def choose_base(receipt, recovery, head, first_deployment):
    if receipt and recovery and recovery != receipt:
        raise ValueError('The supplied baseline conflicts with the successful delivery receipt')
    base = receipt or recovery
    if not base and first_deployment:
        base = MIGRATION_BASE
    if not base:
        raise ValueError('No delivery receipt. Dispatch IndexNow on main with the last confirmed '
                         'delivered SHA from the previous IndexNow run log.')
    if not re.fullmatch('[0-9a-f]{40}', base):
        raise ValueError('The delivery baseline must be a full commit SHA')
    subprocess.run(['git', 'merge-base', '--is-ancestor', base, head], check=True)
    return base


def reconciled_base(repository, base, head, reviewed):
    """Only accept a manual reconciliation for an unchanged public snapshot."""
    if not re.fullmatch('[0-9a-f]{40}', reviewed):
        raise ValueError('Expected a full reconciliation SHA')
    for start, end in ((base, reviewed), (reviewed, head)):
        subprocess.run(['git', 'merge-base', '--is-ancestor', start, end], check=True)
    subprocess.run(['git', 'diff', '--quiet', reviewed, head, '--', 'site', 'data', 'api'], check=True)
    verify_recovery_deployment(repository, reviewed)
    return reviewed


def main():
    repository = os.environ['GITHUB_REPOSITORY']
    deployed = select(repository, require_check=True)
    head = deployed['deployed_sha']
    # The checkout is always trusted main, even if an older Check wakes this run.
    subprocess.run(['git', 'merge-base', '--is-ancestor', head, 'HEAD'], check=True)
    introduced = subprocess.check_output([
        'git', 'log', '--first-parent', '-1', '--format=%H', '--diff-filter=A', 'HEAD', '--', 'scripts/indexnow_delivery.py',
    ], text=True).strip()
    previous = last_delivery(repository)
    # A receipt naming a commit this checkout does not have (history rewritten since) cannot be a baseline.
    missing = subprocess.run(['git', 'cat-file', '-e', f'{previous}^{{commit}}'], capture_output=True) if previous else None
    if getattr(missing, 'returncode', 0) == 128:
        previous = None
    recovery = os.getenv('RECOVERY_BASE')
    base = choose_base(previous, recovery, head, head == introduced)
    if recovery and not previous:
        verify_recovery_deployment(repository, base)
    if previous == head:
        print(f'IndexNow already delivered {head}.')
        return
    print(f'IndexNow range {base}..{head}, Pages deployment {deployed["deployment_id"]}', flush=True)
    reviewed = os.getenv('RECONCILED_SHA')
    if reviewed:
        if os.getenv('GITHUB_EVENT_NAME') != 'workflow_dispatch' or recovery or not previous:
            raise ValueError('Reconciliation requires a manual run and an existing receipt')
        base = reconciled_base(repository, base, head, reviewed)
    subprocess.run(['python3', 'scripts/indexnow.py', base, head], check=True)
    receipt = {'base': base, 'head': head, 'deployment_id': deployed['deployment_id']}
    if reviewed:
        receipt.update(previous=previous, reconciled=reviewed)
    (Path(os.environ['RUNNER_TEMP']) / 'receipt.json').write_text(json.dumps(receipt) + '\n')
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        print(f'delivered={head}', file=output)
    print(f'IndexNow delivered {head}.')


if __name__ == '__main__':
    main()
