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
        category = (row.get('evidence') or {}).get('test_type') or 'not annotated'
        groups.setdefault(key, Counter())[category] += 1
        groups.setdefault((row['field'], None), Counter())[category] += 1
    return groups


def comparison_html(record, groups, snapshot):
    field, year = record['field'], record['publication_date'][:4]
    counts = groups.get((field, year), Counter())
    total = sum(counts.values())
    category = (record.get('evidence') or {}).get('test_type')
    all_years = total < MIN_COHORT
    if all_years:
        counts = groups.get((field, None), Counter())
        total = sum(counts.values())
    missing = counts['not annotated'] + counts['not reported']
    if total < MIN_COHORT or total == missing:
        return ''

    esc = html.escape
    scope = 'across all publication years' if all_years else f'with a source publication date in {esc(year)}'
    query = urlencode({'field': field} if all_years else {'field': field, 'year': year})
    label = 'Browse this field across all years' if all_years else 'Browse this field and year'
    if category in (None, '', 'not reported', 'not annotated'):
        text = ('The catalog does not specify a test type for this study. '
                f'Of {total:,} active {esc(field)} entries {scope}, '
                f'{total - missing:,} have a specified test type. '
                'A missing label does not tell us whether the researchers tested the result.')
    else:
        count = counts[category]
        text = (f'Of {total:,} active {esc(field)} entries {scope}, '
                f'{count:,} ({100 * count / total:.1f}%) have the same annotated test type: <b>{esc(category)}</b>. '
                f'{missing:,} of {total:,} have no specified test type.')
    return ('\n<section class="sez"><div class="wrap prosa"><h2>Validation context in this catalog</h2>'
            f'<p>{text}</p>'
            f'<p>Catalog through {esc(snapshot)}. Test type alone cannot establish replication or study quality.</p>'
            f'<p><a href="index.html?{esc(query)}#elenco">{label}</a> · '
            '<a href="data/discoveries.json">Download the full active catalog</a></p></div></section>')
