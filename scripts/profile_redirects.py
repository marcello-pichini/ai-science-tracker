"""Keep historical profile URLs reachable on static hosts and in local previews."""
from functools import lru_cache
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / 'scripts/organization-redirects.json'
BASE = 'https://aisciencetracker.org/'


@lru_cache(maxsize=1)
def routes():
    organizations = json.loads(MAP.read_text())
    security = json.loads((ROOT / 'data/legacy-security-redirects.json').read_text())
    redirects = {**organizations, **{f'security-{key}.html': '../security.html' for key in security + ['index']}}
    for name, target in redirects.items():
        if not re.fullmatch(r'(?:org|security)-[a-zA-Z0-9_.%-]+\.html', name):
            raise ValueError(f'Invalid profile alias: {name}')
        if target in redirects or not re.fullmatch(
                r'index\.html|org-[a-z0-9-]+\.html|\.\./(?:security|share/[a-zA-Z0-9_.%-]+)\.html', target):
            raise ValueError(f'Invalid profile destination: {target}')
    return redirects


def moved(target):
    url = BASE + (target[3:] if target.startswith('../') else 'profiles/' + target)
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<title>Page moved · AI Science Tracker</title><meta name="robots" content="noindex">'
            f'<link rel="canonical" href="{url}"><meta http-equiv="refresh" content="0; url={target}">'
            f'<script>location.replace({json.dumps(target)}+location.search+location.hash);</script>'
            f'</head><body><p><a href="{target}">Continue to the new location</a>.</p></body></html>\n')


def materialize(root):
    """Only create redirects in the disposable deployment directory."""
    profiles = root / 'profiles'
    pending = {}
    for name, target in routes().items():
        path = profiles / name
        page = moved(target)
        if path.exists() and path.read_text() != page:
            raise ValueError(f'Profile alias collision: {name}')
        destination = profiles / target
        if not destination.is_file() or 'http-equiv="refresh"' in destination.read_text():
            raise ValueError(f'Missing or indirect profile destination: {target}')
        pending[path] = page
    for path, page in pending.items():
        path.write_text(page)
