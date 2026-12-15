"""Keep the public catalog intact while selecting permanent search destinations."""
from collections import Counter
from datetime import date
import json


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
