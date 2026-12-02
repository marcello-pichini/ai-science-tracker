#!/usr/bin/env python3
"""Publish a dataset folder (the global vulnerability dataset, or the open problems dataset) as a new Zenodo version.

Usage: ZENODO_TOKEN=... zenodo_upload.py DIR VERSION [open-problems|discoveries|ai-models|math-attack]
The first run creates the record; later runs add a version to the record whose title matches TITLE.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

API = 'https://zenodo.org/api'
TITLE = 'Global Vulnerability Dataset'


def call(method, url, body=None, data=None, size=None):
    headers = {'Authorization': f'Bearer {os.environ["ZENODO_TOKEN"]}'}
    if body is not None:
        data, headers['Content-Type'] = json.dumps(body).encode(), 'application/json'
    if size is not None:
        headers['Content-Type'], headers['Content-Length'] = 'application/octet-stream', str(size)
    with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers), timeout=3600) as r:
        text = r.read()
    return json.loads(text) if text else {}


def metadata(version):
    sources = 'https://github.com/marcello-pichini/ai-science-tracker/blob/main/docs/vulnerability-sources.md'
    schema = 'https://github.com/marcello-pichini/ai-science-tracker/blob/main/docs/vulnerability-global-schema.md'
    return {'metadata': {
        'title': TITLE, 'upload_type': 'dataset', 'version': version, 'access_right': 'open', 'license': 'other-open',
        'creators': [{'name': 'Pichini, Marcello', 'orcid': '0009-0007-4958-371X'}],
        'keywords': ['vulnerabilities', 'CVE', 'cybersecurity', 'security advisories', 'dataset'],
        'description': ('Public CVE and open-source advisory records, one record per vulnerability, joined from more than '
                        'twenty public sources with every source\'s data kept and attributed. Each field keeps its '
                        f'source\'s terms, listed in <a href="{sources}">the sources and reuse terms</a>; fields derived '
                        'by AI Science Tracker are CC BY 4.0. This product uses the NVD API but is not endorsed or '
                        f'certified by the NVD. Field reference: <a href="{schema}">schema</a>.'),
        'related_identifiers': [{'identifier': 'https://aisciencetracker.org/security.html', 'relation': 'isDocumentedBy',
                                 'scheme': 'url', 'resource_type': 'other'}]}}


OPEN_PROBLEMS = 'Open problems in science'


def open_problems_metadata(version):
    page = 'https://aisciencetracker.org/research-problems.html'
    return {'metadata': {
        'title': OPEN_PROBLEMS, 'upload_type': 'dataset', 'version': version, 'access_right': 'open', 'license': 'cc-by-4.0',
        'creators': [{'name': 'Pichini, Marcello', 'orcid': '0009-0007-4958-371X'}],
        'keywords': ['open problems', 'research questions', 'literature mining', 'science', 'dataset'],
        'description': ('Open research questions that the authors of recent papers state in their abstracts, extracted by a '
                        'language model, sorted by field and checked against the titles and abstracts of later citing papers '
                        'in Europe PMC where citing papers exist; questions a citing paper answers are left out. The questions are model '
                        'paraphrases and may misread a paper; many are next steps a single study leaves untested. Paper titles and '
                        'DOIs stay with their publishers. Provided as is, without warranty. CC BY 4.0: credit AI Science Tracker '
                        f'with a link to <a href="{page}">{page}</a>, link the license and say if you changed the data.'),
        'related_identifiers': [{'identifier': page, 'relation': 'isDocumentedBy', 'scheme': 'url', 'resource_type': 'other'},
                                {'identifier': 'https://europepmc.org/', 'relation': 'isDerivedFrom', 'scheme': 'url', 'resource_type': 'other'}]}}


def component_metadata(kind, version):
    from build_component_dataset import COMPONENTS, SITE

    title, page, license_id, _, description = COMPONENTS[kind]
    # The card stores Markdown links. Zenodo renders an HTML description.
    import re
    description = re.sub(r'\[([^]]+)\]\((https://[^)]+)\)', r'<a href="\2">\1</a>', description)
    details = open_problems_metadata(version)['metadata']
    details.update(title=title, license='other-open' if license_id == 'other' else license_id,
                   keywords=['AI Science Tracker', 'dataset', kind],
                   description=description + f' <a href="{SITE + page}">AI Science Tracker</a>.',
                   related_identifiers=[{'identifier': SITE + page, 'relation': 'isDocumentedBy',
                                         'scheme': 'url', 'resource_type': 'other'}])
    return {'metadata': details}


def main(folder, version, kind='vulnerabilities'):
    if kind == 'vulnerabilities':
        payload = metadata(version)
    elif kind == 'open-problems':
        payload = open_problems_metadata(version)
    else:
        payload = component_metadata(kind, version)
    title = payload['metadata']['title']
    found = call('GET', f'{API}/deposit/depositions?' + urllib.parse.urlencode({'q': f'title:"{title}"', 'size': 50}))
    found = [d for d in found if d.get('title') == title and d.get('submitted')]
    if found and found[0].get('metadata', {}).get('version') == version:
        print('version', version, 'already on Zenodo; nothing to do')
        return
    if found:
        draft = call('POST', f'{API}/deposit/depositions/{found[0]["id"]}/actions/newversion')
        draft = call('GET', draft['links']['latest_draft'])
        for f in draft.get('files', []):
            call('DELETE', f'{API}/deposit/depositions/{draft["id"]}/files/{f["id"]}')
    else:
        draft = call('POST', f'{API}/deposit/depositions', body={})
    for path in sorted(Path(folder).iterdir()):
        if path.is_file():
            with path.open('rb') as fh:
                call('PUT', f'{draft["links"]["bucket"]}/{urllib.parse.quote(path.name)}', data=fh, size=path.stat().st_size)
            print('uploaded', path.name)
    call('PUT', f'{API}/deposit/depositions/{draft["id"]}', body=payload)
    done = call('POST', f'{API}/deposit/depositions/{draft["id"]}/actions/publish')
    print('published', done.get('doi_url') or done.get('links', {}).get('record_html'))


if __name__ == '__main__':
    if len(sys.argv) not in (3, 4) or not os.environ.get('ZENODO_TOKEN'):
        sys.exit(__doc__)
    main(*sys.argv[1:])
