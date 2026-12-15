"""Stable public slugs are independent of catalog IDs and API resource names."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SLUGS = json.loads((ROOT / 'data/share-paths.json').read_text())
RECORD_IDS = {slug: key for key, slug in SLUGS.items()}


def share_slug(key):
    return SLUGS.get(key, key)


def prepare_paths(site, records):
    ids = {r['id'] for r in records}
    if (SLUGS.keys() - ids or ids.intersection(RECORD_IDS) or len(RECORD_IDS) != len(SLUGS)
            or any(not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', s) for s in RECORD_IDS)):
        raise ValueError('Invalid, missing or colliding discovery URL mapping')
    # Keep the browser exporter synchronous, including on the offline catalog.
    asset = site / 'assets/catalog-ui.js'
    source = asset.read_text()
    mapping = json.dumps(SLUGS, sort_keys=True, indent=2)
    updated, count = re.subn(r'const shareSlugs = Object.freeze\(\{.*?\}\);',
                             lambda _: 'const shareSlugs = Object.freeze(' + mapping + ');',
                             source, flags=re.S)
    if count != 1:
        raise ValueError('Missing browser share slug map')
    if updated != source:
        asset.write_text(updated)
    for name in ('catalog-ui', 'catalog-search', 'webmcp'):
        path = f'assets/{name}.js'
        digest = hashlib.sha256((site / path).read_bytes()).hexdigest()[:12]
        for page in site.glob('*.html'):
            text = page.read_text()
            refreshed = re.sub(re.escape(path) + r'\?v=[0-9a-f]+', path + '?v=' + digest, text)
            if text != refreshed:
                page.write_text(refreshed)


def retire_generated_paths(folder):
    # Deployment and the preview server supply aliases for the former generated files.
    for key, slug in SLUGS.items():
        old = folder / (key + '.html')
        if old.is_file():
            if (not (folder / (slug + '.html')).is_file()
                    or f'id="{key}"' not in old.read_text()):
                raise ValueError(f'Unexpected file at former share path: {key}')
            old.unlink()
