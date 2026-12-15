"""Calculated context for discovery pages, using the complete active catalog."""
import html
from collections import Counter
from urllib.parse import urlencode

MIN_COHORT = 10


def comparison_index(items):
    """Group all active entries; search eligibility never changes the denominator."""
    groups = {}
    for row in items:
        key = (row['field'], row['publication_date'][:4])
        groups.setdefault(key, Counter())[(row.get('evidence') or {}).get('test_type') or 'not annotated'] += 1
    return groups


def comparison_html(record, groups, snapshot):
    field, year = record['field'], record['publication_date'][:4]
    counts = groups.get((field, year), Counter())
    total = sum(counts.values())
    category = (record.get('evidence') or {}).get('test_type')
    if total < MIN_COHORT or not category or category == 'not reported':
        return ''
    count = counts[category]
    missing = counts['not annotated'] + counts['not reported']
    esc = html.escape
    query = urlencode({'field': field, 'year': year})
    return ('\n<section class="sez"><div class="wrap prosa"><h2>Validation context in this catalog</h2>'
            f'<p>Of {total:,} active {esc(field)} entries with a source publication date in {esc(year)}, '
            f'{count:,} ({100 * count / total:.1f}%) have the same annotated test type: <b>{esc(category)}</b>. '
            f'{missing:,} of {total:,} have no specified test type.</p>'
            f'<p>Catalog through {esc(snapshot)}. Test type alone cannot establish replication or study quality.</p>'
            f'<p><a href="index.html?{esc(query)}#elenco">Browse this field and year</a> · '
            '<a href="data/discoveries.json">Download the full active catalog</a></p></div></section>')
