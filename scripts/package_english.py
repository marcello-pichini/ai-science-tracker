#!/usr/bin/env python3
"""Consolidate a disposable, flattened Pages artifact into its English edition."""
import argparse
import hashlib
import html
import json
import os
import tempfile
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from search_visibility import selected_context_links
from share_paths import SLUGS, share_slug

LOCALES = ('it', 'de', 'fr', 'es', 'zh')
BASE = 'https://aisciencetracker.org/'
SOURCE = Path(__file__).resolve().parents[1]


def validate_root(root):
    root = Path(root)
    if root.is_symlink():
        raise ValueError('Package root must not be a symlink')
    root = root.resolve()
    temporary_root = Path(os.environ.get('RUNNER_TEMP') or tempfile.gettempdir()).resolve()
    if root == temporary_root or temporary_root not in root.parents:
        raise ValueError('Artifact must be a child of the temporary build directory')
    if root == Path(root.anchor) or root == SOURCE or root in SOURCE.parents or SOURCE in root.parents:
        raise ValueError('Use a disposable artifact outside the source checkout')
    if not root.is_dir() or (root / '.git').exists() or (root / 'site').exists():
        raise ValueError('Expected a flattened disposable artifact, not a checkout')
    if any(p.is_symlink() for p in root.rglob('*')):
        raise ValueError('Artifact symlinks are not supported')
    for name in ('index.html', 'sitemap.xml', '.well-known/ai-catalog.json'):
        if not (root / name).is_file():
            raise ValueError('Missing required artifact file: ' + name)
    if 'AI Science Tracker' not in (root / 'index.html').read_text():
        raise ValueError('Unexpected artifact identity')
    if BASE not in (root / 'sitemap.xml').read_text():
        raise ValueError('Unexpected sitemap identity')
    return root


def redirect_page(target):
    url = BASE + target
    shown = html.escape(url, quote=True)
    script = json.dumps('/' + target).replace('<', '\\u003c')
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="robots" content="noindex, follow">'
            '<title>Moved to the English edition · AI Science Tracker</title>'
            f'<link rel="canonical" href="{shown}">'
            f'<meta http-equiv="refresh" content="0; url={shown}">'
            f'<script>location.replace({script}+location.search+location.hash);</script>'
            '</head><body><main><h1>This page is available in English</h1>'
            f'<p><a href="{shown}">Continue to the English page</a>.</p>'
            '</main></body></html>\n')


def english_sitemap(source):
    """Serialize the public English sitemap for both packaging and verification."""
    tree = ET.fromstring(source)
    for entry in list(tree):
        loc = entry.find('{*}loc')
        if loc is not None and re.match(r'^' + re.escape(BASE) + r'(?:' + '|'.join(LOCALES) + r')/', loc.text or ''):
            tree.remove(entry)
        else:
            for child in list(entry):
                if child.tag.endswith('}link'):
                    entry.remove(child)
    ET.register_namespace('', 'http://www.sitemaps.org/schemas/sitemap/0.9')
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(tree, encoding='unicode') + '\n'


def package(root):
    root = validate_root(root)
    if (root / 'profiles').is_dir():
        from profile_redirects import materialize
        materialize(root)
    from safety_navigation import safety_navigation
    has_safety = (root / 'ai-safety.html').is_file()
    files = sorted(p for p in root.rglob('*.html') if p.is_file())
    # Static dossiers and homepage highlights also cite active studies outside the sitemap.
    data = root / 'data/discoveries.json'
    active = {row['id'] for row in json.loads(data.read_text())} if data.exists() else set()
    listed = {node.text for node in ET.parse(root / 'sitemap.xml').findall('{*}url/{*}loc')}
    eligible = {key for key in active if BASE + 'share/' + share_slug(key) + '.html' in listed}
    updates, mappings = {}, {}
    for file in files:
        rel = file.relative_to(root)
        if rel.parts[0] in LOCALES:
            rest = Path(*rel.parts[1:]).as_posix()
            target = '' if rest == 'index.html' else rest
            # Localized 404 files are not valid content destinations; use the English error page.
            destination = root / (target or 'index.html')
            if not destination.is_file():
                raise ValueError('Missing English counterpart: ' + rel.as_posix())
            mappings[rel.as_posix()] = target
            updates[file] = (root / '404.html').read_text() if rest == '404.html' else redirect_page(target)
        else:
            text = file.read_text()
            if 'http-equiv="refresh"' in text and 'name="robots"' not in text:
                text = text.replace('</head>', '<meta name="robots" content="noindex, follow"></head>', 1)
            # Featured in preserves the exact study URLs cited by other publications.
            if (active and len(rel.parts) == 1 and rel.name != 'featured.html'
                    and BASE + ('' if rel.name == 'index.html' else rel.name) in listed):
                text = selected_context_links(text, eligible, None, active)
            text = re.sub(r'<link\b(?=[^>]*\bhreflang\s*=)[^>]*>\s*', '', text, flags=re.I)
            text = re.sub(r'<meta\b(?=[^>]*\bproperty=[\"\']og:locale:alternate[\"\'])[^>]*>\s*', '', text, flags=re.I)
            # The shared navigation script uses lang-switch as its enclosing guard.
            # Retain an empty hidden guard so mobile navigation still initializes.
            text = re.sub(r'<details\b[^>]*\bid="lang-details"[^>]*>.*?</details>', '<nav id="lang-switch" hidden></nav>', text, flags=re.S)
            if has_safety:
                text = safety_navigation(text, '../' * (len(rel.parts) - 1))
            updates[file] = text
    from profile_redirects import moved
    for key in active.intersection(SLUGS):
        destination = f'share/{share_slug(key)}.html'
        alias = root / 'share' / (key + '.html')
        page = moved('../' + destination)
        if (not (root / destination).is_file() or (alias.exists() and alias.read_text() != page)
                or 'http-equiv="refresh"' in (root / destination).read_text()):
            raise ValueError(f'Invalid share alias: {key}')
        updates[alias] = page
    for rel in mappings:
        if rel.endswith('/404.html'):
            updates[root / rel] = updates.get(root / '404.html', (root / '404.html').read_text())
    sitemap_file = root / 'sitemap.xml'
    updates[sitemap_file] = english_sitemap(sitemap_file.read_text())
    # Finish every mapping and transformation before writing any artifact bytes.
    for file, text in updates.items():
        file.write_text(text)
    return {'locale_paths': mappings, 'english_html_files': len(files) - len(mappings),
            'files_sha256': {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(updates)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package_root', type=Path)
    args = parser.parse_args()
    result = package(args.package_root)
    print(json.dumps({'locale_paths': len(result['locale_paths']), 'english_html_files': result['english_html_files'], 'artifact_sha256': hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()}, sort_keys=True))


if __name__ == '__main__':
    main()
