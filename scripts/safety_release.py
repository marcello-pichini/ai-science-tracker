"""Publish a verified AI Safety snapshot to the existing dataset archives."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from urllib.request import Request, urlopen

import ai_safety as safety
from zenodo_upload import API, call

NAME = 'AI Safety Research Dataset'
SLUG = 'ai-safety-research'
HOME = 'https://aisciencetracker.org/ai-safety.html'
INDEX = json.loads((safety.ROOT / safety.API / 'index.json').read_bytes())
SNAPSHOT_DATE = INDEX['snapshot_date']
DIGEST = INDEX['snapshot_sha256']
VERSION = SNAPSHOT_DATE + '.' + DIGEST[:12]
DESCRIPTION = (f"A curated selection from AI Science Tracker with {INDEX['active']['claims']:,} findings from "
               f"{INDEX['active']['papers']:,} studies of AI capabilities, "
               'assisted performance, adverse outcomes and safeguards. The unit is a finding. Several findings can '
               'share an experiment. Counts describe this selection and cannot estimate how often AI causes harm. '
               'Each row includes a comparison, a limitation and a primary source. Original catalog text is CC BY 4.0. '
               'Source publications retain their own rights.')


def prepare(folder, live=False):
    folder.mkdir(exist_ok=False)
    root = safety.ROOT
    index = json.loads((root / safety.API / 'index.json').read_bytes())
    actual = hashlib.sha256((root / 'data/ai-safety.json').read_bytes()).hexdigest()
    if index['snapshot_sha256'] != actual or actual != DIGEST or index['snapshot_date'] != SNAPSHOT_DATE:
        raise ValueError('Unrecognized release')
    if live:
        request = Request('https://aisciencetracker.org/' + safety.API + 'index.json',
                          headers={'User-Agent': 'AI-Science-Tracker-dataset-sync/1.0'})
        with urlopen(request, timeout=45) as response:
            if response.read() != (root / safety.API / 'index.json').read_bytes():
                raise ValueError('Public manifest differs')
    for item in index['files']:
        path = root / item['path'].lstrip('/')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != item['sha256']:
            raise ValueError(path.name)
        if live:
            request = Request('https://aisciencetracker.org' + item['path'],
                              headers={'User-Agent': 'AI-Science-Tracker-dataset-sync/1.0'})
            with urlopen(request, timeout=45) as response:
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
    concept = '25410932'
    predecessor = '25444785'
    record = call('GET', f'{API}/records/{predecessor}/versions/latest')
    if str(record['conceptrecid']) != concept or record['metadata']['title'] != NAME:
        raise ValueError('Unexpected Zenodo dataset')
    if record['metadata']['version'] == VERSION:
        print('Already published', record['id'])
        return
    metadata = {'title': NAME, 'upload_type': 'dataset', 'version': VERSION, 'access_right': 'open',
                'license': 'cc-by-4.0', 'creators': [{'name': 'Pichini, Marcello', 'orcid': '0009-0007-4958-371X'}],
                'keywords': ['AI safety', 'evaluation', 'human interaction', 'research evidence'],
                'description': f'<p>{DESCRIPTION}</p><p><a href="{HOME}">AI Science Tracker</a></p>',
                'related_identifiers': [{'identifier': HOME, 'relation': 'isDocumentedBy', 'scheme': 'url',
                                         'resource_type': 'other'}]}
    parent = f'{API}/deposit/depositions/{record["id"]}'
    version = call('POST', parent + '/actions/newversion')
    draft = call('GET', version['links']['latest_draft'])
    if (str(draft['conceptrecid']) != concept or draft['submitted']
            or str(draft['id']) == str(record['id']) or draft['metadata']['title'] != NAME):
        raise ValueError('Unexpected Zenodo draft')
    url = f'{API}/deposit/depositions/{draft["id"]}'
    print('New Zenodo draft', draft['id'], flush=True)
    expected = {p.name: hashlib.md5(p.read_bytes()).hexdigest() for p in folder.iterdir()}
    if any(f['filename'] not in expected for f in draft['files']):
        raise ValueError('Unexpected files in the new version')
    for f in draft['files']:
        call('DELETE', f'{url}/files/{f["id"]}')
    call('PUT', url, body={'metadata': metadata})
    for path in sorted(folder.iterdir()):
        with path.open('rb') as stream:
            call('PUT', draft['links']['bucket'] + '/' + path.name, data=stream, size=path.stat().st_size)
    current = call('GET', url)
    checks = {f['filename']: f['checksum'].split(':')[-1] for f in current['files']}
    if (checks != expected or current['metadata']['title'] != NAME
            or current['metadata']['version'] != VERSION or str(current['conceptrecid']) != concept):
        raise ValueError('Zenodo draft mismatch')
    published = call('POST', url + '/actions/publish')
    print(published['id'], published.get('doi'), published.get('state'))


def huggingface(folder):
    from huggingface_hub import HfApi
    client = HfApi()
    repo = 'marcello-pichini/' + SLUG
    result = client.upload_folder(repo_id=repo, repo_type='dataset', folder_path=folder,
                                  commit_message='Update AI Safety evidence and source snapshot')
    print(result.commit_url)


def kaggle(folder):
    import subprocess
    meta = {'id': 'marcellopichini/' + SLUG, 'title': NAME, 'licenses': [{'name': 'CC-BY-4.0'}],
            'description': DESCRIPTION + '\n\nSource and data guide: ' + HOME}
    (folder / 'dataset-metadata.json').write_text(json.dumps(meta))
    if os.environ['KAGGLE_KEY'].startswith('KGAT_'):
        os.environ['KAGGLE_API_TOKEN'] = os.environ.pop('KAGGLE_KEY')
    subprocess.run(['kaggle', 'datasets', 'version', '-p', str(folder),
                    '-m', 'AI Safety evidence update ' + VERSION], check=True)


if __name__ == '__main__':
    destination = sys.argv[1]
    folder = Path(sys.argv[2])
    prepare(folder, live=destination != 'prepare')
    if destination != 'prepare':
        {'huggingface': huggingface, 'zenodo': zenodo, 'kaggle': kaggle}[destination](folder)
