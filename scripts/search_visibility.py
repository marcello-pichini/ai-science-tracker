"""Keep the public catalog intact while selecting permanent search destinations."""
from collections import Counter
from share_paths import RECORD_IDS
from datetime import date
import html
import json
import re
from urllib.parse import quote, unquote, urlsplit


def selection(root, items, archived, plain):
    config = json.loads((root / 'data/search-visibility.json').read_text())
    active = {d['id']: d for d in items}
    known = active.keys() | {d['id'] for d in archived}
    allowed = set(config['existing'])
    if not allowed or allowed - known or len(allowed) != len(config['existing']):
        raise ValueError('Invalid existing search destinations')
    daily = Counter()
    for key, day in config['promotions'].items():
        daily[date.fromisoformat(day)] += 1
        row = active.get(key, {})
        title = row.get('search_title', '').strip()
        if key in allowed or key not in plain.get('records', {}) or not 0 < len(title) <= 60 or title.endswith(('…', '...')):
            raise ValueError(f'Incomplete promotion: {key}')
        allowed.add(key)
    if max(daily.values(), default=0) > 30:
        raise ValueError('Too many promotions on one date')
    return allowed, set(config['organizations'])


def selected_context_links(page, eligible, visible_orgs, catalog_ids=None):
    """Keep excluded studies accessible in the catalog without advertising thin pages."""
    if eligible is None:
        return page

    def replace(match):
        before, href, after, label = match.groups()
        parsed = urlsplit(html.unescape(href))
        if parsed.netloc or parsed.scheme or parsed.query or parsed.fragment:
            return match.group(0)
        path = unquote(parsed.path).lstrip('/')
        if path.startswith('share/') and path.endswith('.html'):
            slug = path[len('share/'):-len('.html')]
            record_id = RECORD_IDS.get(slug, slug)
            if record_id not in eligible and (catalog_ids is None or record_id in catalog_ids):
                return f'<a{before}href="/#discovery={quote(record_id)}"{after}>{label}</a>'
        if visible_orgs is not None and path.startswith('profiles/org-') and path.endswith('.html'):
            if path[len('profiles/org-'):-len('.html')] not in visible_orgs:
                return label
        return match.group(0)

    return re.sub(r'<a\b([^>]*?\s)href="([^"]+)"([^>]*)>(.*?)</a>', replace, page, flags=re.S)
