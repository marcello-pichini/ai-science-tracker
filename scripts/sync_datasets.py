"""Synchronize existing dataset collections from a verified site snapshot."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import build_component_dataset as component
import build_hf_dataset
import zenodo_upload as zenodo

ROOT = Path(__file__).resolve().parents[1]
COLLECTIONS = {
    'discoveries': ('ai-science-tracker', 'ai-science-tracker-ai-enabled-discoveries'),
    'ai-models': ('ai-models', 'ai-models'),
    'math-attack': ('math-attack', 'math-attack'),
    'open-problems': ('open-research-problems', 'open-research-problems'),
    'ai-safety': ('ai-safety-research', 'ai-safety-research'),
    'vulnerabilities': ('global-vulnerability-dataset', 'global-vulnerability-dataset'),
}
ZENODO_CONCEPTS = {
    'discoveries': '24837495', 'ai-models': '24837499', 'math-attack': '24837497',
    'open-problems': '24694390', 'ai-safety': '25410932',
    'vulnerabilities': zenodo.VULNERABILITY_CONCEPT,
}
USER_AGENT = 'AI-Science-Tracker-dataset-sync/1.0 (+https://aisciencetracker.org/)'


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': USER_AGENT}), timeout=120)


def zenodo_call(method, url, **kwargs):
    stream = kwargs.get('data')
    position = stream.tell() if hasattr(stream, 'tell') else None
    for attempt in range(4):
        try:
            if attempt and position is not None:
                stream.seek(position)
            return zenodo.call(method, url, **kwargs)
        except urllib.error.HTTPError as error:
            idempotent = method == 'GET' or (method == 'PUT' and kwargs.get('body') is not None)
            if attempt == 3 or not (error.code == 429 or (idempotent and error.code in (500, 502, 503, 504))):
                raise
            delay = error.headers.get('Retry-After', '15')
            time.sleep(min(60, max(1, int(delay) if delay.isdigit() else 15)))


def checksum(path, algorithm='sha256'):
    digest = hashlib.new(algorithm)
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def manifest(folder):
    return {p.name: checksum(p) for p in sorted(folder.iterdir())
            if p.is_file() and p.name not in ('content.sha256', 'dataset-metadata.json')}


def seal(folder):
    raw = ''.join(f'{digest}  {name}\n' for name, digest in manifest(folder).items()).encode()
    (folder / 'content.sha256').write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()[:16]


def build(kind, folder):
    if kind in ('ai-models', 'math-attack'):
        component.build(kind, folder)
    elif kind == 'discoveries':
        date = subprocess.check_output(['git', 'log', '-1', '--format=%cs', '--',
                                       'data/discoveries.json', 'data/discoveries.csv', 'huggingface/README.md'],
                                      cwd=ROOT, text=True).strip()
        build_hf_dataset.build(folder, date)
    elif kind == 'open-problems':
        subprocess.run(['python3', 'scripts/research_problems.py', '--release', str(folder)], cwd=ROOT, check=True)
    elif kind == 'ai-safety':
        import safety_release
        safety_release.prepare(folder)
    else:
        overview = json.loads((ROOT / 'data/vulnerabilities-overview.json').read_bytes())
        tag = 'vuln-dataset-' + overview['built'][:10]
        if not re.fullmatch(r'vuln-dataset-\d{4}-\d{2}-\d{2}', tag):
            raise ValueError('Invalid vulnerability snapshot date')
        folder.mkdir(parents=True, exist_ok=False)
        repository = os.environ.get('GITHUB_REPOSITORY', 'marcello-pichini/ai-science-tracker')
        release = json.loads(subprocess.check_output(['gh', 'release', 'view', tag, '--repo', repository,
                                                     '--json', 'assets'], text=True))
        subprocess.run(['gh', 'release', 'download', tag, '--repo', repository, '--dir', str(folder)], check=True)
        for asset in release['assets']:
            name = asset['name']
            if Path(name).name != name or asset.get('digest') != 'sha256:' + checksum(folder / name):
                raise ValueError('Vulnerability release asset digest mismatch')
        for name in ('vulnerability-global-schema.md', 'vulnerability-sources.md'):
            shutil.copyfile(ROOT / 'docs' / name, folder / name)
        shutil.copyfile(ROOT / 'huggingface/vulnerabilities.md', folder / 'README.md')
    return seal(folder)


def zenodo_metadata(kind, version):
    if kind == 'vulnerabilities':
        return zenodo.metadata(version)
    if kind == 'open-problems':
        return zenodo.open_problems_metadata(version)
    if kind != 'ai-safety':
        return zenodo.component_metadata(kind, version)
    import safety_release
    result = zenodo.open_problems_metadata(version)
    result['metadata'].update(title=safety_release.NAME,
                              description=safety_release.DESCRIPTION + ' ' + safety_release.HOME,
                              keywords=['AI safety', 'evaluation', 'research evidence'],
                              related_identifiers=[{'identifier': safety_release.HOME, 'relation': 'isDocumentedBy',
                                                    'scheme': 'url', 'resource_type': 'other'}])
    return result


def zenodo_matches(files, folder):
    expected = {p.name: (p.stat().st_size, checksum(p, 'md5')) for p in folder.iterdir() if p.is_file()}
    actual = {f.get('filename', f.get('key')): (f.get('filesize', f.get('size')),
               f.get('checksum', '').removeprefix('md5:')) for f in files}
    return actual == expected


def upload_zenodo_file(base, bucket, path):
    size, digest = path.stat().st_size, checksum(path, 'md5')

    def present():
        current = zenodo_call('GET', base)
        remote = next((f for f in current.get('files', []) if f['filename'] == path.name), {})
        return zenodo.file_matches(remote, size, digest)

    for attempt in range(3):
        if present():
            return
        try:
            with path.open('rb') as stream:
                zenodo_call('PUT', bucket + '/' + urllib.parse.quote(path.name), data=stream, size=size)
        except (urllib.error.URLError, OSError, TimeoutError) as error:
            code = getattr(error, 'code', None)
            if code is not None and code not in (408, 429, 500, 502, 503, 504):
                raise
            # A lost response does not imply a failed upload. Inspect the same draft first.
            if present():
                return
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
        else:
            if present():
                return
            if attempt == 2:
                raise ValueError('Zenodo upload checksum not confirmed: ' + path.name)
            time.sleep(2 ** attempt)


def public_archive_files(kind, version, names):
    """Recognize a superseded draft only through an immutable public archive."""
    if not re.fullmatch(r'[0-9a-f]{16}', version or ''):
        return None
    repo = 'marcello-pichini/' + COLLECTIONS[kind][0]
    with get('https://huggingface.co/api/datasets/' + repo + '/commits/main') as response:
        commits = json.load(response)
    for commit in commits[:20]:
        revision = commit['id']
        if not re.fullmatch(r'[0-9a-f]{40}', revision):
            raise ValueError('Invalid public archive revision')
        base = f'https://huggingface.co/datasets/{repo}/resolve/{revision}/'
        try:
            with get(base + 'content.sha256') as response:
                state = response.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                continue
            raise
        if hashlib.sha256(state).hexdigest()[:16] != version:
            continue
        listed = {line.split('  ', 1)[1]: line.split('  ', 1)[0] for line in state.decode().splitlines()}
        files = {}
        for name in names:
            if Path(name).name != name or name not in {*listed, 'content.sha256'}:
                continue
            sha, md5, size = hashlib.sha256(), hashlib.md5(), 0
            with get(base + urllib.parse.quote(name)) as response:
                for block in iter(lambda: response.read(1024 * 1024), b''):
                    sha.update(block)
                    md5.update(block)
                    size += len(block)
            expected = hashlib.sha256(state).hexdigest() if name == 'content.sha256' else listed[name]
            if sha.hexdigest() != expected:
                raise ValueError('Public archive file differs from its manifest')
            files[name] = (md5.hexdigest(), size)
        return {'commit': revision, 'files': files}
    return None


def sync_zenodo(kind, folder, version):
    payload = zenodo_metadata(kind, version)
    title = payload['metadata']['title']
    query = urllib.parse.urlencode({'q': f'title:"{title}"', 'size': 100, 'sort': 'mostrecent', 'all_versions': 'true'})
    found = zenodo_call('GET', zenodo.API + '/deposit/depositions?' + query)
    published = sorted((d for d in found if d.get('submitted') and
                        d.get('metadata', {}).get('title', d.get('title')) == title),
                       key=lambda d: int(d['id']), reverse=True)
    if not published:
        raise ValueError('Existing Zenodo collection not found; refusing to create a different collection')
    expected_concept = ZENODO_CONCEPTS.get(kind)
    if expected_concept:
        published = [d for d in published if str(d['conceptrecid']) == expected_concept]
    if not published:
        raise ValueError('Canonical Zenodo collection not found')
    previous = published[0]
    concept = str(previous['conceptrecid'])
    if len({str(record['conceptrecid']) for record in published}) != 1:
        raise ValueError('Ambiguous Zenodo collections with the same title')
    if expected_concept and concept != expected_concept:
        raise ValueError('Unexpected Zenodo concept')
    if zenodo_matches(previous.get('files', []), folder):
        return {'status': 'unchanged', 'record': previous['id'], 'concept': concept}
    # Resume only a draft in this exact concept, with no unexpected files.
    drafts = [d for d in found if not d.get('submitted') and str(d.get('conceptrecid')) == concept]
    superseded = None
    if len(drafts) > 1:
        raise ValueError('Multiple Zenodo drafts require explicit recovery')
    if drafts:
        draft = zenodo_call('GET', f'{zenodo.API}/deposit/depositions/{int(drafts[0]["id"])}')
        known_versions = (None, version, previous.get('metadata', {}).get('version'))
        if kind == 'vulnerabilities':
            known_versions += (json.loads((ROOT / 'data/vulnerabilities-overview.json').read_bytes())['built'][:10],)
        if draft.get('metadata', {}).get('version') not in known_versions:
            superseded = public_archive_files(kind, draft.get('metadata', {}).get('version'),
                                              [f['filename'] for f in draft.get('files', [])])
            if superseded is None:
                raise ValueError('Existing Zenodo draft belongs to another snapshot: ' + str(draft.get('metadata', {}).get('version')))
    else:
        draft = zenodo_call('POST', f'{zenodo.API}/deposit/depositions/{previous["id"]}/actions/newversion')
        draft = zenodo_call('GET', zenodo.checked_url(draft['links']['latest_draft'], '/deposit/depositions/'))
    if str(draft.get('conceptrecid')) != concept or draft.get('submitted'):
        raise ValueError('Unexpected Zenodo draft')
    base = f'{zenodo.API}/deposit/depositions/{int(draft["id"])}'
    bucket = zenodo.checked_url(draft['links']['bucket'], '/files/')
    expected = {p.name: p for p in folder.iterdir() if p.is_file()}
    inherited = {f['filename']: f for f in previous.get('files', [])}
    for item in draft.get('files', []):
        name = item['filename']
        if name not in expected:
            raise ValueError('Unexpected files in draft; refusing to delete them')
        old = inherited.get(name, {})
        matches_expected = zenodo.file_matches(item, expected[name].stat().st_size, checksum(expected[name], 'md5'))
        matches_public = superseded and superseded['files'].get(name) == (
            item.get('checksum', '').removeprefix('md5:'), item.get('filesize'))
        if not matches_expected and not matches_public and (item.get('checksum'), item.get('filesize')) != (old.get('checksum'), old.get('filesize')):
            raise ValueError('Draft contains unrecognized edited files; preserving them')
        if not matches_expected:
            zenodo_call('DELETE', base + '/files/' + item['id'])
    zenodo_call('PUT', base, body=payload)
    for name, path in sorted(expected.items()):
        upload_zenodo_file(base, bucket, path)
    current = zenodo_call('GET', base)
    if (not zenodo_matches(current.get('files', []), folder)
            or current.get('metadata', {}).get('version') != version
            or current.get('metadata', {}).get('title') != title
            or str(current.get('conceptrecid')) != concept):
        raise ValueError('Zenodo draft files differ; refusing publication')
    done = zenodo_call('POST', base + '/actions/publish')
    if not done.get('submitted') or str(done['conceptrecid']) != concept:
        raise ValueError('Zenodo publication not confirmed')
    return {'status': 'published', 'record': done['id'], 'concept': concept, 'doi': done.get('doi'),
            'superseded_public_archive': superseded['commit'] if superseded else None}


def sync_huggingface(kind, folder):
    from huggingface_hub import HfApi
    repo = 'marcello-pichini/' + COLLECTIONS[kind][0]
    client = HfApi()
    result = client.upload_folder(repo_id=repo, repo_type='dataset', folder_path=str(folder),
                                  commit_message='Synchronize published dataset snapshot')
    # LFS object IDs are SHA-256; regular Hub files are downloaded for exact verification.
    seen = set()
    for entry in client.list_repo_tree(repo, repo_type='dataset', revision=result.oid):
        name = entry.path
        if not (folder / name).is_file():
            continue
        expected = checksum(folder / name)
        seen.add(name)
        lfs = getattr(entry, 'lfs', None)
        if lfs:
            digest = getattr(lfs, 'sha256', None) or lfs['sha256']
            if digest != expected:
                raise ValueError('Hugging Face LFS content differs: ' + name)
        else:
            url = f'https://huggingface.co/datasets/{repo}/resolve/{result.oid}/{urllib.parse.quote(name)}'
            with get(url) as response:
                if hashlib.sha256(response.read()).hexdigest() != expected:
                    raise ValueError('Hugging Face content differs: ' + name)
    if seen != {p.name for p in folder.iterdir() if p.is_file()}:
        raise ValueError('Hugging Face is missing expected files')
    return {'status': 'synchronized', 'repository': repo, 'commit': result.oid}


def verify_kaggle(client, identifier, number, folder):
    expanded = []
    with tempfile.TemporaryDirectory() as temporary:
        # A new version can report ready before its exact download becomes available.
        for delay in (10, 20, 40, 60, 60, 60, 60, None):
            try:
                client.dataset_download_files(identifier + '/' + str(number), path=temporary, unzip=False)
                break
            except Exception as error:
                code = getattr(getattr(error, 'response', None), 'status_code', None)
                if code not in (404, 429, 502, 503, 504):
                    raise
                if delay is None:
                    raise TimeoutError(
                        f'Kaggle {identifier} v{number} download is unverified (HTTP {code})'
                    ) from error
                time.sleep(delay)
        download = Path(temporary) / (identifier.split('/')[1] + '.zip')
        if not download.is_file():
            raise ValueError('Kaggle version download is missing')
        expected = {**manifest(folder), 'content.sha256': checksum(folder / 'content.sha256')}
        with zipfile.ZipFile(download) as archive:
            for name, digest in expected.items():
                remote = name
                if remote not in archive.namelist() and name.endswith('.gz') and name[:-3] in archive.namelist():
                    # Kaggle expands gzip inputs. Compare the exact decompressed source bytes.
                    remote = name[:-3]
                    source_hash = hashlib.sha256()
                    with gzip.open(folder / name, 'rb') as source:
                        for block in iter(lambda: source.read(1024 * 1024), b''):
                            source_hash.update(block)
                    digest = source_hash.hexdigest()
                    expanded.append({'source': name, 'download': remote, 'sha256': digest})
                if remote not in archive.namelist():
                    raise ValueError('Kaggle version file is missing: ' + name)
                actual = hashlib.sha256()
                with archive.open(remote) as data:
                    for block in iter(lambda: data.read(1024 * 1024), b''):
                        actual.update(block)
                if actual.hexdigest() != digest:
                    raise ValueError('Kaggle version bytes differ: ' + name)
    return {'lossless_gzip_expansions': expanded}


def read_kaggle_manifest(identifier, number):
    """Require a readable checksum file from the current version before uploading."""
    with tempfile.TemporaryDirectory() as temporary:
        result = subprocess.run(['kaggle', 'datasets', 'download', '-d', identifier + '/' + str(number),
                                 '-f', 'content.sha256', '-p', temporary, '--unzip'], capture_output=True, text=True)
        path = Path(temporary) / 'content.sha256'
        if result.returncode == 0 and path.is_file():
            content = path.read_bytes()
            if re.fullmatch(rb'(?:[0-9a-f]{64}  [^/\\\r\n]+\n)+', content):
                return content
    raise RuntimeError(f'Kaggle {identifier} v{number} checksum is unavailable or invalid; upload deferred')


def sync_kaggle(kind, folder, version):
    slug = COLLECTIONS[kind][1]
    identifier = 'marcellopichini/' + slug
    if os.environ.get('KAGGLE_KEY', '').startswith('KGAT_'):
        os.environ['KAGGLE_API_TOKEN'] = os.environ.pop('KAGGLE_KEY')
    from kaggle.api.kaggle_api_extended import KaggleApi
    client = KaggleApi()
    client.authenticate()
    state = json.loads(client.dataset_status(identifier, format='json'))
    if state['status'] != 'ready':
        raise ValueError('Existing Kaggle version is still processing; refusing a duplicate upload')
    previous_version = int(state['current_version_number'])
    if read_kaggle_manifest(identifier, previous_version) == (folder / 'content.sha256').read_bytes():
        verification = verify_kaggle(client, identifier, previous_version, folder)
        return {'status': 'unchanged', 'dataset': identifier, 'version_number': previous_version,
                'verification': verification}
    metadata = zenodo_metadata(kind, version)['metadata']
    license_name = 'CC-BY-4.0' if kind not in ('vulnerabilities', 'math-attack') else 'other'
    (folder / 'dataset-metadata.json').write_text(json.dumps({
        'id': identifier, 'title': metadata['title'], 'licenses': [{'name': license_name}],
        'description': metadata['description'], 'keywords': ['artificial intelligence', 'research']}) + '\n')
    result = subprocess.run(['kaggle', 'datasets', 'version', '-p', str(folder), '-m', 'Published dataset ' + version],
                            capture_output=True, text=True)
    print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    if result.returncode or re.search(r'(?im)^(?:.*HTTP.*(?:401|403|404)|.*error:|.*forbidden)', result.stdout + result.stderr):
        raise RuntimeError('Kaggle version upload failed')
    for attempt in range(24):
        current = json.loads(client.dataset_status(identifier, format='json'))
        number = int(current['current_version_number'])
        if current['status'] == 'ready' and number > previous_version:
            verification = verify_kaggle(client, identifier, number, folder)
            return {'status': 'verified', 'dataset': identifier, 'version_number': number,
                    'verification': verification,
                    'url': 'https://www.kaggle.com/datasets/' + identifier + '/versions/' + str(number)}
        time.sleep(15)
    raise TimeoutError('Kaggle version uploaded but not yet verified ready; do not upload again')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=COLLECTIONS)
    parser.add_argument('destination', choices=('prepare', 'zenodo', 'huggingface', 'kaggle'))
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    version = build(args.kind, args.folder)
    if args.destination == 'prepare':
        result = {'status': 'prepared'}
    else:
        required = {'zenodo': 'ZENODO_TOKEN', 'huggingface': 'HF_TOKEN', 'kaggle': 'KAGGLE_USERNAME'}[args.destination]
        if not os.environ.get(required):
            raise ValueError(required + ' is not configured')
        if args.destination == 'kaggle' and not (os.environ.get('KAGGLE_KEY') or os.environ.get('KAGGLE_API_TOKEN')):
            raise ValueError('Kaggle credentials are not configured')
        if args.destination == 'zenodo':
            result = sync_zenodo(args.kind, args.folder, version)
        elif args.destination == 'huggingface':
            result = sync_huggingface(args.kind, args.folder)
        else:
            result = sync_kaggle(args.kind, args.folder, version)
    receipt = {'dataset': args.kind, 'destination': args.destination, 'content_version': version,
               'files': manifest(args.folder), 'result': result}
    print(json.dumps(receipt), flush=True)
    Path('work').mkdir(exist_ok=True)
    Path('work/dataset-sync-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')


if __name__ == '__main__':
    main()
