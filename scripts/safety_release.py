"""Prepare the AI Safety dataset and create new, distinct repositories only."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from urllib.parse import urlencode
from urllib.request import urlopen

import ai_safety as safety
from zenodo_upload import API, call

NAME = 'AI Safety Research Dataset'
SLUG = 'ai-safety-research'
HOME = 'https://aisciencetracker.org/ai-safety.html'
VERSION = '2026-12-18'
DIGEST = '5b24db8d8442ac28f862bdd6c169cc6d166482743f9e3aa74bb08a420d426ff6'
DESCRIPTION = ('A curated pilot from AI Science Tracker with eight claims from five studies of AI capabilities, '
               'assisted performance, adverse outcomes and safeguards. The unit is a finding. Several findings can '
               'share an experiment. Counts describe this selection and cannot estimate how often AI causes harm. '
               'Each row includes a comparison, a limitation and a primary source. Original catalog text is CC BY 4.0. '
               'Source publications retain their own rights.')


def prepare(folder, live=False):
    folder.mkdir(exist_ok=False)
    root = safety.ROOT
    index = json.loads((root / safety.API / 'index.json').read_bytes())
    if index['snapshot_sha256'] != DIGEST or index['snapshot_date'] != VERSION:
        raise ValueError('Unrecognized release')
    for item in index['files']:
        path = root / item['path'].lstrip('/')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != item['sha256']:
            raise ValueError(path.name)
        if live:
            with urlopen('https://aisciencetracker.org' + item['path'], timeout=45) as response:
                if response.read() != raw:
                    raise ValueError('Public bytes differ for ' + path.name)
        shutil.copyfile(path, folder / path.name)
    shutil.copyfile(root / safety.API / 'index.json', folder / 'manifest.json')
    shutil.copyfile(root / 'LICENSE', folder / 'LICENSE.txt')
    guide = (root / 'docs/ai-safety.md').read_text().split('## Reproduction')[0].replace('](../', '](https://aisciencetracker.org/')
    card = f"""---
license: cc-by-4.0
language: [en]
configs:
- config_name: default
  data_files:
  - split: train
    path: ai-safety.csv
---
# {NAME}

{DESCRIPTION}

[Dashboard]({HOME}) · [Evidence dossier](https://aisciencetracker.org/ai-safety-dossier.html)

Snapshot {VERSION} · source JSON SHA-256 `{DIGEST}`. The manifest paths refer to the website.
The CSV contains all claims in a single partition. The partition name does not indicate a training protocol.

{guide.strip()}
"""
    (folder / 'README.md').write_text(card + '\n')


def zenodo(folder):
    # A prior deposit, including an unfinished one, must be reviewed before retrying.
    query = urlencode({'q': f'title:"{NAME}"', 'size': 100})
    existing = call('GET', f'{API}/deposit/depositions?{query}')
    if existing:
        raise ValueError('A matching Zenodo deposit already exists')
    metadata = {'title': NAME, 'upload_type': 'dataset', 'version': VERSION, 'access_right': 'open',
                'license': 'cc-by-4.0', 'creators': [{'name': 'Pichini, Marcello', 'orcid': '0009-0007-4958-371X'}],
                'keywords': ['AI safety', 'evaluation', 'human interaction', 'research evidence'],
                'description': f'<p>{DESCRIPTION}</p><p><a href="{HOME}">AI Science Tracker</a></p>',
                'related_identifiers': [{'identifier': HOME, 'relation': 'isDocumentedBy', 'scheme': 'url',
                                         'resource_type': 'other'}]}
    draft = call('POST', f'{API}/deposit/depositions', body={})
    url = f'{API}/deposit/depositions/{draft["id"]}'
    print('New Zenodo draft', draft['id'], flush=True)
    call('PUT', url, body={'metadata': metadata})
    for path in sorted(folder.iterdir()):
        with path.open('rb') as stream:
            call('PUT', draft['links']['bucket'] + '/' + path.name, data=stream, size=path.stat().st_size)
    current = call('GET', url)
    checks = {f['filename']: f['checksum'].split(':')[-1] for f in current['files']}
    expected = {p.name: hashlib.md5(p.read_bytes()).hexdigest() for p in folder.iterdir()}
    if checks != expected or current['metadata']['title'] != NAME:
        raise ValueError('Zenodo draft mismatch')
    published = call('POST', url + '/actions/publish')
    print(published['id'], published.get('doi'), published.get('state'))


def huggingface(folder):
    from huggingface_hub import HfApi
    client = HfApi()
    repo = 'marcello-pichini/' + SLUG
    client.create_repo(repo_id=repo, repo_type='dataset', exist_ok=False)
    result = client.upload_folder(repo_id=repo, repo_type='dataset', folder_path=folder,
                                  commit_message='Publish AI Safety evidence and source snapshot')
    print(result.commit_url)


def kaggle(folder):
    import subprocess
    meta = {'id': 'marcellopichini/' + SLUG, 'title': NAME, 'licenses': [{'name': 'CC-BY-4.0'}],
            'description': DESCRIPTION + '\n\nSource and data guide: ' + HOME}
    (folder / 'dataset-metadata.json').write_text(json.dumps(meta))
    if os.environ['KAGGLE_KEY'].startswith('KGAT_'):
        os.environ['KAGGLE_API_TOKEN'] = os.environ.pop('KAGGLE_KEY')
    subprocess.run(['kaggle', 'datasets', 'create', '-p', str(folder), '--public'], check=True)


if __name__ == '__main__':
    destination = sys.argv[1]
    folder = Path(sys.argv[2])
    prepare(folder, live=destination != 'prepare')
    if destination != 'prepare':
        {'huggingface': huggingface, 'zenodo': zenodo, 'kaggle': kaggle}[destination](folder)
