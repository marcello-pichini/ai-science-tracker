"""Exact-byte component metadata; deterministic identity is separate from source dates."""
import csv
import hashlib
import json
import re
from pathlib import Path

from site_paths import site_root

CATALOG_DOI = 'https://doi.org/10.5281/zenodo.24217686'
RELEASES = 'https://github.com/marcello-pichini/ai-science-tracker/releases'
COMPONENTS = {
    'discoveries': ('Scientific discoveries', 'active scientific catalog entries', 'CC BY 4.0', 'Manual and incomplete; entries can overlap or bundle findings.'),
    'archived-discoveries': ('Archived discoveries', 'historical catalog entries', 'CC BY 4.0', 'Retained historical records; excluded from active science totals.'),
    'vulnerabilities-preview': ('Global vulnerability dataset, site preview', 'vulnerabilities (known exploited, or critical and published in the last 12 months)', 'Per source, see docs/vulnerability-sources.md; derived fields CC BY 4.0', 'Preview of the full dataset published on Hugging Face, Kaggle and in GitHub releases; absence is not safety.'),
    'vulnerabilities-overview': ('Global vulnerability dataset, overview', 'aggregate document', 'Per source, see docs/vulnerability-sources.md; derived counts CC BY 4.0', 'Counts reflect disclosure and research attention, not product safety.'),
    'models': ('Notable model releases', 'selected Epoch model releases', 'CC BY 4.0; attribute Epoch AI', 'Selected notable releases; overlaps model-progress inventory.'),
    'model-progress': ('Model progress', 'Epoch source entries', 'CC BY 4.0; attribute Epoch AI', 'Selected source entries; missing ECI and benchmark values are not zero.'),
    'swe-bench': ('SWE-bench Verified', 'mini-SWE-agent evaluation runs', 'CC BY-NC 4.0', 'Separate configurations, not unique models; excluded from current Hugging Face catalog export. Noncommercial reuse only.'),
    'citations': ('Citation metadata', 'OpenAlex records matched to catalog IDs', 'CC0; OpenAlex metadata', 'Selective matching; citation counts do not measure scientific evidence strength.'),
    'entity-aliases': ('Reviewed entity aliases', 'reviewed entity groups', 'CC BY 4.0', 'Exact aliases only; original labels and model-version uncertainty remain in records.'),
}


# Evidence prose the home page list omits; the page fetches it per record from api/v1/discoveries/ID.json.
LIST_OMITTED_EVIDENCE = ('ai_role', 'tested', 'unknown', 'evidence_urls')
LIST_PATH = 'data/discoveries-list.json'
SEARCH_PATH = 'data/catalog-search.json'


def record_bytes(record):
    """Exact bytes of api/v1/discoveries/ID.json as write_api in generate_share.py writes them."""
    return (json.dumps(record, indent=2, ensure_ascii=False) + '\n').encode('utf-8')


def discovery_list_bytes(records):
    """Compact list rows: every field except evidence prose. A tested text equal to the summary is kept,
    since the list labels that case; record_sha256 binds each row to its per-record API file."""
    rows = []
    for record in records:
        row = {key: value for key, value in record.items() if key != 'evidence'}
        if record.get('evidence') is not None:
            row['evidence'] = {key: value for key, value in record['evidence'].items()
                               if key not in LIST_OMITTED_EVIDENCE or (key == 'tested' and value == record.get('summary'))}
        row['record_sha256'] = hashlib.sha256(record_bytes(record)).hexdigest()[:16]
        rows.append(row)
    return (json.dumps(rows, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')


def write_discovery_list(root):
    root = Path(root)
    raw = discovery_list_bytes(json.loads((root / 'data/discoveries.json').read_bytes()))
    (root / LIST_PATH).write_bytes(raw)
    return raw


def write_search_collection(root):
    root = Path(root)
    source = root / 'data'
    citations = json.loads((source / 'citations.json').read_bytes())['records']
    discoveries = []
    for record in json.loads((source / 'discoveries.json').read_bytes()):
        row = {key: record[key] for key in
               ('id', 'title', 'summary', 'field', 'organization', 'ai_technology', 'source_url', 'paper_url')
               if key in record}
        doi = citations.get(record['id'], {}).get('doi')
        if doi is not None:
            row['doi'] = doi
        evidence = record.get('evidence') or {}
        if evidence:
            row['evidence'] = {key: evidence[key] for key in LIST_OMITTED_EVIDENCE if key in evidence}
        discoveries.append(row)
    vulnerabilities = [{key: record[key] for key in ('id', 'title', 'products', 'category', 'classes', 'advisory')
                        if key in record} for record in json.loads((source / 'vulnerabilities-preview.json').read_bytes())]
    (root / SEARCH_PATH).write_bytes(canonical({'discoveries': discoveries, 'vulnerabilities': vulnerabilities}) + b'\n')


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def span(rows, key):
    values = sorted(r[key] for r in rows if r.get(key))
    return {'first': values[0], 'last': values[-1]} if values else None


def benchmark_descriptors(root):
    registry_path = 'data/benchmarks/index.json'
    raw = (root / registry_path).read_bytes()
    registry = json.loads(raw)
    sources = registry['sources']
    if len({source['id'] for source in sources}) != len(sources):
        raise ValueError('Duplicate benchmark source identity')
    descriptors = {'benchmark-registry': {'path': registry_path, 'label': 'Independent benchmark directory',
        'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw), 'count': len(sources),
        'unit': 'separately licensed source components', 'dates': {'directory_retrieved_on': registry.get('retrieved_on')},
        'source_urls': ['https://aisciencetracker.org/docs/public-benchmarks.md'],
        'license': 'Per-component terms; no blanket catalog license', 'coverage': registry['scope'],
        'group': 'public-benchmarks', 'catalog_doi': None, 'doi_note': 'Source components retain their own identity and license.', 'release_url': RELEASES}}
    for source in sources:
        sid = source['id']
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', sid) or source['path'] != f'data/benchmarks/{sid}.json':
            raise ValueError('Unsafe benchmark component identity/path')
        content = (root / source['path']).read_bytes()
        data = json.loads(content)
        rows = data['records']
        digest = hashlib.sha256(content).hexdigest()
        if digest != source['sha256'] or len(rows) != source['record_count']:
            raise ValueError('Benchmark registry and component bytes differ')
        for key in ('id', 'name', 'license', 'license_url', 'license_notice', 'attribution', 'selection', 'scope', 'retrieved_on', 'maintenance', 'source_url'):
            if source[key] != data[key]:
                raise ValueError('Benchmark registry metadata differs: ' + key)
        descriptors['benchmark-' + sid] = {'path': source['path'], 'label': data['name'], 'sha256': digest,
            'bytes': len(content), 'count': len(rows), 'unit': 'source numerical observations',
            'record_units': sorted({row['unit'] for row in rows}),
            'dates': {'snapshot_retrieved_on': data['retrieved_on'], 'source_observation_dates': span(rows, 'date')},
            'source_date_basis': sorted({row['date_basis'] for row in rows}),
            'source_urls': [data['source_url']], 'license': data['license'], 'license_url': data['license_url'],
            'license_notice': data['license_notice'], 'attribution': data['attribution'], 'changes': data['changes'],
            'coverage': data['scope'], 'selection': data['selection'], 'maintenance': data['maintenance'],
            'group': 'public-benchmarks', 'hugging_face_export': False, 'catalog_doi': None,
            'doi_note': 'No component DOI assigned here; the catalog archive does not replace source citation.', 'release_url': RELEASES}
    return descriptors


def build_manifest(root):
    root = Path(root)
    components = {}
    for key, (label, unit, license_name, coverage) in COMPONENTS.items():
        path = f'data/{key}.json'
        raw = (root / path).read_bytes()
        data = json.loads(raw)
        rows = data if isinstance(data, list) else data.get('models', data.get('records', [data] if key == 'vulnerabilities-overview' else []))
        count = len(data['organizations']) + len(data['systems']) if key == 'entity-aliases' else len(rows)
        dates, sources = {}, []
        if key in ('discoveries', 'archived-discoveries'):
            dates = {'publication_dates': span(rows, 'publication_date'), 'addition_dates': span(rows, 'added_date')}
            sources = ['https://aisciencetracker.org/methodology.html']
        elif key == 'vulnerabilities-preview':
            dates = {'publication_dates': span(rows, 'published')}
            sources = ['https://aisciencetracker.org/security.html#t-sources']
        elif key == 'vulnerabilities-overview':
            dates = {'built_on': data['built']}
            sources = [s['url'] for s in data['sources']]
        elif key == 'models':
            dates = {'generated_on': data.get('generated'), 'source_downloaded_on': data.get('source', {}).get('downloaded'), 'release_dates': span(rows, 'date')}
            sources = [data.get('source', {}).get('url') or 'https://epoch.ai/data/notable-ai-models']
        elif key == 'model-progress':
            dates = {'snapshot_retrieved_on': data.get('fetched_on'), 'recorded_dates': span(rows, 'date')}
            sources = [data['source_url']]
        elif key == 'swe-bench':
            dates = {'snapshot_retrieved_on': data.get('fetched_on'), 'evaluation_dates': span(rows, 'evaluation_date')}
            sources = [data['source_url']]
        elif key == 'citations':
            dates = {'metadata_checked_on': data.get('checked')}
            sources = [data['source_url']]
        elif key == 'entity-aliases':
            dates = {'alias_review_dates': span(data['organizations'] + data['systems'], 'reviewed_on')}
            sources = sorted({u for row in data['organizations'] + data['systems'] for u in row.get('source_urls', [])})
        components[key] = {'path': path, 'label': label, 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw),
                           'count': count, 'unit': unit, 'dates': dates, 'source_urls': sources, 'license': license_name,
                           'coverage': coverage, 'release_url': RELEASES,
                           'catalog_doi': CATALOG_DOI if key in ('discoveries','archived-discoveries') else None,
                           'doi_note': 'Catalog archive DOI; upstream sources retain their own identity and license.'}
        if key == 'swe-bench':
            components[key].update(license_url=data['license_url'], license_notice=data['license_notice'],
                                   attribution=data['attribution'], changes=data['changes'], hugging_face_export=False)
        if key == 'model-progress':
            components[key]['coverage_counts'] = {'eci': sum(m.get('eci') is not None for m in rows),
                'any_displayed_benchmark': sum(any(m.get('benchmarks', {}).get(b['id'], {}).get('score') is not None for b in data['benchmarks']) for m in rows), 'total': len(rows)}
    # shortcut: minimal test roots lack the problem collections; tests/test_dataset_trust.py requires both in the real tree.
    path = 'data/research-problems/index.json'
    raw = (root / path).read_bytes() if (root / path).exists() else None
    data = json.loads(raw) if raw else None
    if raw: components['research-problems'] = {'path': path, 'label': data['name'] + ' (index)', 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw),
        'count': data['total'], 'unit': 'open research questions (this file is the index; question shards sit beside it in data/research-problems/)',
        'dates': {'updated_on': data.get('updated')}, 'source_urls': ['https://aisciencetracker.org/research-problems.html', 'https://europepmc.org/'],
        'license': data['license'], 'coverage': 'Model-written paraphrases of questions in recent papers; only part were screened against citing papers, and open means no answer was found there.',
        'catalog_doi': None, 'doi_note': 'No DOI of its own; the files are inside the catalog repository archive, and the full CSV and JSON are on Hugging Face and Kaggle.', 'release_url': RELEASES}
    path = 'data/open-problems.json'
    raw = (root / path).read_bytes() if (root / path).exists() else None
    data = json.loads(raw) if raw else None
    if raw: components['open-problems'] = {'path': path, 'label': 'Math attack: open problems attacked by AI agents', 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw),
        'result_files': [{'file': f['file'], 'sha256': hashlib.sha256((root / f['file']).read_bytes()).hexdigest(), 'bytes': (root / f['file']).stat().st_size} for f in data['result_files']],
        'count': data['results_total'], 'unit': 'agent results copied from two public sites (this file is the summary; one result file per month sits beside it in data/open-problems/)', 'dates': {'updated_on': data.get('updated'), 'checked_at': data.get('checked_at')},
        'source_urls': [s['url'] for s in data['sources'].values()], 'license': 'Copied from the public data of lefttosolve.com and pequalnp.com; each source keeps its own terms',
        'coverage': 'Results are decided by each source site\'s own Lean checker, not independently verified here; not counted as catalog discoveries.',
        'catalog_doi': None, 'doi_note': 'No DOI of its own; the file is inside the catalog repository archive.', 'release_url': RELEASES}
    raw = discovery_list_bytes(json.loads((root / 'data/discoveries.json').read_bytes()))
    components['discoveries-list'] = dict(components['discoveries'], path=LIST_PATH, label='Scientific discoveries, list view',
        sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw),
        coverage='Same entries as the scientific discoveries component without the evidence prose fields ' + ', '.join(LIST_OMITTED_EVIDENCE)
                 + '; record_sha256 is the first 16 hex digits of the SHA-256 of api/v1/discoveries/ID.json.')
    raw = (root / SEARCH_PATH).read_bytes()
    components['catalog-search'] = {'path': SEARCH_PATH, 'label': 'Catalog search fields',
        'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw),
        'count': components['discoveries']['count'] + components['vulnerabilities-preview']['count'],
        'unit': 'active scientific entries and preview vulnerabilities, counted separately in search',
        'dates': {}, 'source_urls': ['https://aisciencetracker.org/search.html'],
        'license': 'Scientific catalog CC BY 4.0, OpenAlex CC0, vulnerability sources retain their terms',
        'coverage': 'Only fields used by site search from discoveries, the vulnerability preview and citation DOIs.',
        'catalog_doi': None, 'doi_note': 'Cite the underlying collection and sources.', 'release_url': RELEASES}
    for key in ('discoveries',):
        path = f'data/{key}.csv'
        raw = (root / path).read_bytes()
        components[key + '-csv'] = dict(components[key], path=path, sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
    path = 'data/catalog-summary.csv'
    raw = (root / path).read_bytes()
    summary_rows = list(csv.DictReader(raw.decode('utf-8').splitlines()))
    components['catalog-summary'] = {'path': path, 'label': 'Catalog coverage summary', 'sha256': hashlib.sha256(raw).hexdigest(),
        'bytes': len(raw), 'count': len(summary_rows), 'unit': 'overlapping year/field aggregate rows',
        'dates': components['discoveries']['dates'], 'source_urls': ['https://aisciencetracker.org/profiles/catalog-evidence.html'],
        'license': 'CC BY 4.0', 'coverage': 'Each grouping separately sums to active catalog entries; never add the year and field groupings together. Counts describe collection coverage, not independent findings.',
        'catalog_doi': CATALOG_DOI, 'doi_note': 'Catalog archive DOI; choose a matching release for stable citation.', 'release_url': RELEASES}
    components.update(benchmark_descriptors(root))
    return {'schema_version': 1, 'scope': 'Current public collection files; snapshot identity is not a review or publication timestamp.',
            'snapshot_sha256': hashlib.sha256(canonical(components)).hexdigest(), 'components': components}


def write_manifest(root):
    write_discovery_list(root)
    write_search_collection(root)
    value = build_manifest(root)
    out = Path(root) / 'api/v1/manifest.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return value


def stamp_pages(root, snapshot):
    for name in ('index','profile','models','search','security','model-progress','methodology','dataset'):
        path = site_root(Path(root)) / (name + '.html')
        if not path.exists():
            continue
        text = path.read_text(encoding='utf-8')
        text = re.sub(r'(<html\b[^>]*?) data-page-snapshot="[^"]*"', r'\1', text, count=1)
        text = text.replace('<html lang="en"', f'<html lang="en" data-page-snapshot="{snapshot}"', 1)
        path.write_text(text, encoding='utf-8')


def write_component_jsonld(root, manifest):
    path = site_root(Path(root)) / 'dataset.html'
    if not path.exists():
        return
    datasets = []
    for key, component in manifest['components'].items():
        if component.get('group') != 'public-benchmarks' or key == 'benchmark-registry':
            continue
        datasets.append({'@type': 'Dataset', '@id': 'https://aisciencetracker.org/' + component['path'],
            'name': component['label'], 'description': component['coverage'], 'license': component['license_url'],
            'creditText': component['attribution'], 'url': 'https://aisciencetracker.org/' + component['path'],
            # The upstream benchmark authors created the data; this site only selects and republishes it.
            'creator': {'@type': 'Organization', 'name': component['attribution'],
                        **({'url': component['source_urls'][0]} if component.get('source_urls') else {})},
            'publisher': {'@type': 'Organization', 'name': 'AI Science Tracker', 'url': 'https://aisciencetracker.org/'},
            'distribution': {'@type': 'DataDownload', 'encodingFormat': 'application/json', 'contentUrl': 'https://aisciencetracker.org/' + component['path']}})
    block = '<script id="component-datasets" type="application/ld+json">\n' + json.dumps({'@context': 'https://schema.org/', '@graph': datasets}, ensure_ascii=False).replace('<', '\\u003c') + '\n</script>'
    page = path.read_text(encoding='utf-8')
    pattern = r'<script id="component-datasets" type="application/ld\+json">.*?</script>'
    page = re.sub(pattern, lambda _: block, page, flags=re.S) if re.search(pattern, page, re.S) else page.replace('</head>', block + '\n</head>', 1)
    path.write_text(page, encoding='utf-8')
