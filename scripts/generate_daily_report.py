#!/usr/bin/env python3
"""Render the rolling daily intake report from the exact discovery snapshot.

No date from the host clock, external data access, or model calls. Imported by
generate_share after loading the active catalog, so the report updates with it.
"""
from collections import Counter
from datetime import date
from hashlib import sha256
import html
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

import evidence_levels
import generate_share as gs
from site_paths import site_root
from share_paths import share_slug

ROOT = Path(__file__).resolve().parents[1]
PATH = 'daily-report.html'
URL = gs.BASE + PATH
TITLE = 'Daily Research Report'
SEARCH_TITLE = 'Daily Research Report: Catalog Intake'
DESCRIPTION = ('Follow the latest dated additions to the AI Science Tracker discovery catalog, '
               'with a seven-day intake chart, reported tests and selected source-linked entries.')
COVER = 'assets/editorial/daily-report.webp'
COVER_SMALL = 'assets/editorial/daily-report-600.webp'
COVER_ALT = 'Engraving: a research notebook open at first light'
TEST_TYPES = tuple((key, label) for key, (_, label) in evidence_levels.LEVELS.items())

# The site-wide catalog is not an editorial whitelist. Feature only records in
# narrow observational, environmental or cultural topics, and never echo summaries.
TOPICS = {
    'astronomy': re.compile(r'\b(exoplanets?|galax(?:y|ies|ies’)|rr lyrae|variable stars?|stellar (?:spectra|photometry)|spectral classifications?|quasars?|gravitational lens(?:es|ing)|telescope observations?)\b'),
    'climate': re.compile(r'\b(weather forecasts?|rainfall|precipitation|river warming|river temperature|ocean warming|ocean temperature|sea surface temperature|mangroves?|snow cover|climate emulat\w*|glacier retreat|heatwaves?)\b'),
    'humanities': re.compile(r'\b(manuscripts?|inscriptions?|papyri|papyrus|scrolls?|geoglyphs?|cultural heritage|museum collections?|art ratings?|musical scores?)\b'),
}
UNSUITABLE = re.compile(
    r'\b(?:geo[ -]?engineer\w*|climate intervention\w*|weather modification|aerosol injection|'
    r'solar radiation management|cloud seeding|marine cloud brightening|ocean fertilization|'
    r'weapons?|weaponiz\w*|missiles?|drones?|munition\w*|military|combat|battlefield|reconnaissance|targeting|surveillance|'
    r'explosi\w*|attacks?|malware|exploit\w*|intrusion\w*|payload\w*|ransomware|CVE|OSV|'
    r'vulnerabilit\w*|evasion|password\w*|bypass\w*|injection|'
    r'clinical\w*|medical|patients?|hospitals?|diagnos\w*|surg\w*|treatments?|therap\w*|prescriptions?|dosing|'
    r'pathogen\w*|viruses?|viral|virolog\w*|bacteri\w*|infect\w*|vaccin\w*|toxins?|'
    r'dna|rna|genes?|genom\w*|biolog\w* weapon\w*|chain of custody evasion)\b',
    flags=re.IGNORECASE,
)
SLUG = re.compile(r'[0-9]{4}-[0-9]{2}-[a-z0-9][a-z0-9-]*')
ISO_DAY = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
RANK = {kind: level for kind, (level, _) in evidence_levels.LEVELS.items()}
CATALOG_FIELDS = frozenset(('astronomy', 'biology', 'chemistry', 'climate', 'computer science',
                            'humanities', 'materials', 'mathematics', 'medicine', 'multidisciplinary',
                            'other', 'physics'))


def esc(value):
    return html.escape(str(value), quote=True)


def iso_day(value):
    if isinstance(value, str) and ISO_DAY.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def active_dated(items):
    """Count distinct IDs with valid intake dates; ignore ambiguous duplicate IDs."""
    rows = [row for row in items if isinstance(row, dict) and
            isinstance(row.get('id'), str) and row['id'].strip()]
    occurrences = Counter(row['id'] for row in rows)
    return [(day, row) for row in rows
            if occurrences[row['id']] == 1 and (day := iso_day(row.get('added_date')))]


def can_link(url):
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url)
        return parts.scheme == 'https' and bool(parts.hostname) and not parts.username and not parts.password
    except ValueError:
        return False


def evidence(row):
    data = row.get('evidence')
    return data if isinstance(data, dict) else {}


def test_type(row):
    value = evidence(row).get('test_type')
    return value if isinstance(value, str) else None


def highlight_key(dated):
    day, row = dated
    return (-day.toordinal(), -RANK.get(test_type(row), 0), row['id'])


def candidate(row):
    field = row.get('field')
    title = row.get('title')
    return (
        isinstance(field, str) and field in TOPICS
        and isinstance(title, str) and 0 < len(title) <= 150
        and title.isprintable() and '<' not in title and '>' not in title
        and row.get('verification_status') == 'verified'
        and bool(SLUG.fullmatch(row['id']))
        and iso_day(row.get('publication_date')) is not None
        and any(can_link(row.get(k)) for k in ('paper_url', 'source_url'))
        and bool(TOPICS[field].search(unicodedata.normalize('NFKC', title).casefold()))
        and not UNSUITABLE.search(unicodedata.normalize('NFKC', ' '.join(
            str(row.get(key) or '') for key in ('title', 'summary', 'ai_technology', 'id', 'source_url', 'paper_url'))))
    )


def select_highlights(window):
    selected = {}
    for day, row in sorted(window, key=highlight_key):
        if candidate(row):
            selected.setdefault(row['field'], (day, row))
    return tuple(selected.values())


def calendar_days(latest):
    end = latest.toordinal()
    return tuple(date.fromordinal(number) for number in range(max(1, end - 6), end + 1))


def date_label(day):
    return gs.nice_date(day.isoformat())


def dated_markup(day):
    return f'<time datetime="{day.isoformat()}">{esc(date_label(day))}</time>'


def table(caption, headers, rows):
    heading = ''.join(f'<th scope="col">{esc(text)}</th>' for text in headers)
    body = '\n'.join(f'<tr><th scope="row">{esc(label)}</th><td>{n:,}</td></tr>' for label, n in rows)
    return (f'<div class="tabella-scorre" tabindex="0" role="region" aria-label="{esc(caption)}">\n'
            f'<table class="tab-rilasci"><caption>{esc(caption)}</caption><thead><tr>{heading}</tr></thead>\n'
            f'<tbody>\n{body}\n</tbody></table></div>')


def trend(dated_counts):
    scale = max(n for _, n in dated_counts)
    bars = '\n'.join(f'<li class="report-bar"><span class="report-label">{dated_markup(day)}</span>'
                     f'<span class="report-track" aria-hidden="true"><span class="report-fill" style="--report-fill:{n * 100 / scale:.2f}%"></span></span>'
                     f'<strong class="report-value">{n:,}</strong></li>' for day, n in dated_counts)
    return ('<h2 id="trend">Daily catalog intake</h2>\n'
            f'<figure class="report-chart"><figcaption>Active catalog records added per calendar day. Shared scale: 0 to {scale:,} records.</figcaption>\n'
            f'<ul class="report-bars">\n{bars}\n</ul>\n</figure>\n'
            + table('Daily counts from the active discovery snapshot', ('Added date', 'Records'),
                    [(date_label(day), n) for day, n in dated_counts]) +
            '\n<p class="nota">Source: the active AI Science Tracker discovery dataset. '
            'A zero means this snapshot contains no active entries with that added date. '
            'Batch intake and record archiving can change these counts.</p>')


def daily_tests(latest_rows, latest):
    labels = dict(TEST_TYPES)
    counts = Counter(test_type(row) for row in latest_rows)
    declared = [(label, counts[key]) for key, label in TEST_TYPES]
    declared.append((evidence_levels.NOT_REPORTED[1], sum(n for key, n in counts.items() if key not in labels)))
    fields = Counter(row['field'] for row in latest_rows
                     if isinstance(row.get('field'), str) and row['field'] in CATALOG_FIELDS)
    named = sorted(fields.items(), key=lambda pair: (-pair[1], pair[0]))[:3]
    mix = ', '.join(f'{esc(field.capitalize())} ({n:,})' for field, n in named)
    fields_line = f'<p>Largest fields in that intake: {mix}.</p>\n' if mix else ''
    return ('<h2 id="evidence">How the latest entries were tested</h2>\n' + fields_line +
            f'<p>These categories describe the strongest test the source reports for each record added on {dated_markup(latest)}, '
            f'not a reanalysis or an independent check by the Tracker. The denominator is {len(latest_rows):,} records.</p>\n' +
            table('Reported test types for the latest intake day', ('Catalog test category', 'Records'), declared))


def highlight_section(highlights):
    if not highlights:
        return ''
    cards = '\n'.join(f'<li><a href="share/{share_slug(esc(row["id"]))}.html">{esc(row["title"])}</a> '
                      f'<span class="nota">({esc(row["field"])}; added {dated_markup(day)}; source dated '
                      f'{dated_markup(iso_day(row["publication_date"]))})</span></li>'
                      for day, row in highlights)
    return ('<h2 id="highlights">Selected recent entries</h2>\n'
            '<p>These source-linked entries come from the seven-day intake window, not necessarily its latest day. '
            'Open a record for the original source, the reported test and its limits.</p>\n'
            f'<ul>\n{cards}\n</ul>\n')


def report_intro(dated_counts, latest):
    recent = sum(n for _, n in dated_counts)
    latest_n = dated_counts[-1][1]
    previous_six = recent - latest_n
    peak = max(n for _, n in dated_counts)
    peak_days = [date_label(day) for day, n in dated_counts if n == peak]
    peak_text = ('The largest count in the window was '
                 f'{peak:,} on {esc(", ".join(peak_days))}.')
    previous_days = len(dated_counts) - 1
    comparison = (f'The latest day had {latest_n:,} entries, versus an average of '
                  f'{previous_six / previous_days:,.1f} per day over the preceding days. '
                  if previous_days else '')
    return ('<h2 id="snapshot">Latest intake at a glance</h2>\n'
            '<dl class="report-highlights">'
            f'<div><dt>Added on {dated_markup(latest)}</dt><dd>{latest_n:,}</dd></div>'
            f'<div><dt>Added over the seven-day window</dt><dd>{recent:,}</dd></div>'
            f'<div><dt>Added over the preceding six days</dt><dd>{previous_six:,}</dd></div></dl>\n'
            f'<p>{comparison}{peak_text} The dates describe when entries were added to the catalog; they do not measure scientific output or research growth.</p>')


def head_html(site, custom_image, dates):
    image_url = gs.BASE + (COVER if custom_image else 'og/default.png')
    data = {'@context': 'https://schema.org', '@type': 'WebPage', 'name': TITLE,
            'description': DESCRIPTION, 'url': URL, 'inLanguage': 'en',
            'publisher': gs.PUBLISHER, 'isPartOf': {'@type': 'CollectionPage', '@id': gs.BASE + 'reports.html'},
            'breadcrumb': {'@type': 'BreadcrumbList', 'itemListElement': [
                {'@type': 'ListItem', 'position': i, 'name': name, 'item': url}
                for i, (name, url) in enumerate(((gs.SITE, gs.BASE), ('Reports', gs.BASE + 'reports.html'), (TITLE, URL)), 1)]}}
    if custom_image:
        data['primaryImageOfPage'] = {'@type': 'ImageObject', 'url': image_url}
    if dates:
        data['temporalCoverage'] = f'{dates[0].isoformat()}/{dates[-1].isoformat()}'
    head = gs.PAGE.split('<body', 1)[0].replace('content="article"', 'content="website"')
    head = head.replace('{base}og/{img}.png', '{image_url}')
    head = head.replace('<meta name="twitter:image:alt"', '<meta name="twitter:image" content="{image_url}">\n<meta name="twitter:image:alt"')
    head = head.format(title=esc(SEARCH_TITLE), desc=esc(DESCRIPTION), path=PATH, base=gs.BASE,
                       site=gs.SITE, image_url=esc(image_url), imgalt=esc(COVER_ALT if custom_image else gs.DEFAULT_ALT),
                       jsonld=gs.jsonld(data))
    css, i18n = site / 'styles.css', site / 'assets' / 'i18n.css'
    if css.is_file():
        head = head.replace('href="styles.css"', f'href="styles.css?v={sha256(css.read_bytes()).hexdigest()[:12]}"')
    return head.replace('__I18N_CSS__', 'assets/i18n.css' +
                        (f'?v={sha256(i18n.read_bytes()).hexdigest()[:12]}' if i18n.is_file() else ''))


def render(items, root=ROOT):
    site = site_root(Path(root))
    dated = active_dated(items)
    dates = calendar_days(max(day for day, _ in dated)) if dated else ()
    custom_image = (site / COVER).is_file()
    responsive = (f' srcset="{COVER_SMALL} 600w, {COVER} 1200w" sizes="(max-width: 720px) calc(100vw - 4rem), 650px"'
                  if (site / COVER_SMALL).is_file() else '')
    cover = (f'<figure class="editorial-figure"><img class="dossier-thumb" src="{COVER}"{responsive} '
             f'alt="{esc(COVER_ALT)}" width="1200" height="630" loading="lazy" decoding="async">'
             '<figcaption>Concept illustration, not a chart of the report data.</figcaption></figure>\n'
             if custom_image else '')
    if dates:
        latest = dates[-1]
        window = [(day, row) for day, row in dated if dates[0] <= day <= latest]
        counts = Counter(day for day, _ in window)
        dated_counts = [(day, counts[day]) for day in dates]
        latest_rows = [row for day, row in window if day == latest]
        period = f'<p class="nota">Intake window: {dated_markup(dates[0])} to {dated_markup(latest)} inclusive.</p>'
        intro = report_intro(dated_counts, latest)
        content = '\n'.join((trend(dated_counts), daily_tests(latest_rows, latest),
                             highlight_section(select_highlights(window))))
    else:
        period = content = ''
        intro = '<p>No active catalog entries with usable intake dates are available in this snapshot.</p>'
    header, footer = gs.site_frame()
    page = (f'{head_html(site, custom_image, dates)}<body class="static-page">\n{header}\n<main id="content" tabindex="-1">\n'
            '<section class="banda banda-bassa" aria-labelledby="daily-title"><div class="wrap">\n'
            f'<h1 id="daily-title">{TITLE}</h1>\n'
            '<p class="lead">What was added to the discovery catalog, how it was tested, and what changed over the latest seven days.</p>'
            '</div></section>\n<article class="sez" aria-labelledby="daily-title"><div class="wrap prosa">\n'
            '<p><a href="reports.html" class="dossier-breadcrumb">Reports</a></p>\n'
            f'{period}\n{intro}\n{cover}{content}\n'
            '<h2 id="scope">What this report counts</h2>\n'
            '<p>Each active discovery ID with a usable added date is counted once. The report ends on the latest date '
            'recorded in the data, which may not be today. It changes when the site is rebuilt from an updated discovery '
            'catalog, not because the clock passed midnight. The counts cover this selection of source-linked records, '
            'not all AI-enabled research. Research questions, AI models, vulnerabilities and Math attack are separate collections.</p>\n'
            '<p><a href="dataset.html">Discovery dataset</a> · <a href="methodology.html">Catalog methodology</a> · '
            '<a href="insights.html#by-year">Publication trends</a> · <a href="reports.html">Report archive</a></p>\n'
            f'</div></article>\n</main>\n{footer}\n</body>\n</html>\n')
    return '\n'.join(line.rstrip() for line in gs.fit_title(page).splitlines()) + '\n'


def write_daily_report(items, root=ROOT):
    (site_root(Path(root)) / PATH).write_text(render(items, root), encoding='utf-8')
