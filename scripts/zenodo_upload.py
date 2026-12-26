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


class ZenodoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl)[:2] != ('https', 'zenodo.org'):
            raise ValueError('Refusing authenticated redirect outside Zenodo')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def call(method, url, body=None, data=None, size=None):
    if urllib.parse.urlsplit(url)[:2] != ('https', 'zenodo.org'):
        raise ValueError('Refusing authenticated request outside Zenodo')
    headers = {'Authorization': f'Bearer {os.environ["ZENODO_TOKEN"]}'}
    if body is not None:
        data, headers['Content-Type'] = json.dumps(body).encode(), 'application/json'
    if size is not None:
        headers['Content-Type'], headers['Content-Length'] = 'application/octet-stream', str(size)
    timeout = 120 if size is None else min(3600, 120 + size // (1024 * 1024))
    with urllib.request.build_opener(ZenodoRedirectHandler()).open(urllib.request.Request(url, data=data, method=method, headers=headers), timeout=timeout) as r:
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


VULNERABILITY_CONCEPT = '24694397'


def checked_url(url, prefix):
    if not isinstance(url, str) or not url.startswith(API + prefix):
        raise ValueError('Unexpected Zenodo resource URL')
    return url


def vulnerability_latest():
    selected = (os.environ.get('ZENODO_EXPECTED_PUBLISHED_ID') or VULNERABILITY_CONCEPT)
    if not selected.isdigit():
        raise ValueError('Invalid selected published record ID')
    record = call('GET', f'{API}/records/{selected}')
    record = call('GET', checked_url(record['links']['latest'], '/records/'))
    if selected != VULNERABILITY_CONCEPT and str(record['id']) != selected:
        raise ValueError('Selected published record is no longer latest')
    if str(record.get('conceptrecid')) != VULNERABILITY_CONCEPT or record['metadata']['title'] != TITLE:
        raise ValueError('Unexpected vulnerability concept or title')
    published = call('GET', f'{API}/deposit/depositions/{int(record["id"])}')
    if (str(published.get('conceptrecid')) != VULNERABILITY_CONCEPT
            or not published.get('submitted') or str(published['id']) != str(record['id'])
            or published.get('metadata', {}).get('title', published.get('title')) != TITLE):
        raise ValueError('Latest published deposition does not match the concept')
    return published


def checked_draft(draft, published):
    expected = os.environ.get('ZENODO_EXPECTED_DRAFT_ID')
    if expected and str(draft['id']) != expected:
        raise ValueError('Draft does not match the explicitly selected recovery draft')
    if (str(draft.get('conceptrecid')) != VULNERABILITY_CONCEPT
            or draft.get('submitted') or str(draft['id']) == str(published['id'])):
        raise ValueError('Refusing to modify an unrelated or published deposition')
    checked_url(draft['links']['bucket'], '/files/')
    return draft


def file_matches(remote, size, checksum):
    return (remote.get('filesize') == size
            and remote.get('checksum', '').removeprefix('md5:') == checksum)


def upload_vulnerability_files(folder, draft, published):
    import hashlib
    import time
    from urllib.error import HTTPError

    manifest = {}
    for path in sorted(Path(folder).iterdir()):
        if path.is_file():
            digest = hashlib.md5()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            manifest[path.name] = (path, path.stat().st_size, digest.hexdigest())
    if not manifest:
        raise ValueError('Refusing to publish an empty manifest')
    draft_url = f'{API}/deposit/depositions/{int(draft["id"])}'

    def listing():
        current = checked_draft(call('GET', draft_url), published)
        if current['links']['bucket'] != draft['links']['bucket']:
            raise ValueError('Draft bucket changed')
        files = {f['filename']: f for f in current.get('files', [])}
        if len(files) != len(current.get('files', [])) or set(files) - set(manifest):
            raise ValueError('Unexpected draft files; refusing to delete them')
        return files

    for name, (path, size, checksum) in manifest.items():
        remote = listing().get(name)
        if remote and file_matches(remote, size, checksum):
            print('verified', name)
            continue
        if remote:
            # Only replace an exact manifest filename in the validated series draft.
            call('DELETE', f'{draft_url}/files/{urllib.parse.quote(str(remote["id"]), safe="")}')
        for attempt in range(3):
            try:
                with path.open('rb') as stream:
                    call('PUT', f'{draft["links"]["bucket"]}/{urllib.parse.quote(name)}', data=stream, size=size)
            except HTTPError as error:
                if not 500 <= error.code < 600:
                    raise
                print('upload HTTP', error.code, name)
                if file_matches(listing().get(name, {}), size, checksum):
                    break
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
            else:
                if not file_matches(listing().get(name, {}), size, checksum):
                    raise ValueError(f'Uploaded file verification failed: {name}')
                break
        print('verified', name)
    files = listing()
    if set(files) != set(manifest) or any(not file_matches(files[n], s, c) for n, (_, s, c) in manifest.items()):
        raise ValueError('Draft manifest verification failed; not publishing')


def main(folder, version, kind='vulnerabilities'):
    if kind == 'vulnerabilities':
        payload = metadata(version)
    elif kind == 'open-problems':
        payload = open_problems_metadata(version)
    else:
        payload = component_metadata(kind, version)
    title = payload['metadata']['title']
    found = [vulnerability_latest()] if kind == 'vulnerabilities' else call('GET', f'{API}/deposit/depositions?' + urllib.parse.urlencode({'q': f'title:"{title}"', 'size': 50}))
    if kind != 'vulnerabilities':
        found = [d for d in found if d.get('title') == title and d.get('submitted')]
    if found and found[0].get('metadata', {}).get('version') == version:
        print('version', version, 'already on Zenodo; nothing to do')
        return
    if kind == 'vulnerabilities' and os.environ.get('ZENODO_EXPECTED_DRAFT_ID'):
        selected = os.environ['ZENODO_EXPECTED_DRAFT_ID']
        if not selected.isdigit():
            raise ValueError('Invalid selected draft ID')
        draft = call('GET', f'{API}/deposit/depositions/{selected}')
    elif found:
        draft = call('POST', f'{API}/deposit/depositions/{found[0]["id"]}/actions/newversion')
        draft = call('GET', draft['links']['latest_draft'])
        if kind != 'vulnerabilities':
            for f in draft.get('files', []):
                call('DELETE', f'{API}/deposit/depositions/{draft["id"]}/files/{f["id"]}')
    else:
        draft = call('POST', f'{API}/deposit/depositions', body={})
    if kind == 'vulnerabilities':
        checked_draft(draft, found[0])
        upload_vulnerability_files(folder, draft, found[0])
    else:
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
