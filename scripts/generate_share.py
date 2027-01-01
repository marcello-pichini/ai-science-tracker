#!/usr/bin/env python3
"""Generate the files that make discoveries shareable and the site indexable.

Outputs (all generated, never edit by hand; rerun this script instead):
  og/<id>.png      1200x630 social preview card, rendered with headless Chrome and
                   saved as a 32-color PNG with Pillow (`python3 -m pip install --user pillow`)
  share/<slug>.html  full discovery page with a stable canonical,
                   reusing the live header/footer from index.html and assets/catalog-ui.js
                   for the same source-check and correction text as the catalog
  sitemap.xml, robots.txt  list eligible discovery and collection pages

Usage:
  python3 scripts/generate_share.py            # pages, sitemap, robots, and changed cards
  python3 scripts/generate_share.py --force    # re-render every card
  python3 scripts/generate_share.py --no-images  # skip Chrome, retain existing entry images
  python3 scripts/generate_share.py --reuse-images  # refresh hashes after verifying unchanged card visuals

Cards use styles.css and the self-hosted font, so they follow docs/DESIGN.md automatically.
Discovery pages are generated, not hand-written, but still obey docs/DESIGN.md: same frame,
same stylesheet, same wording as the live catalog, extracted from index.html rather than
retyped, so they automatically track any nav or footer change made there.
"""
import argparse
import datetime
import html
import hashlib
import json
import math
import os
import re
import unicodedata
import csv
import subprocess
import sys
import tempfile
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

from model_families import discovery_links
from entities import organization as canonical_organization
from dataset_manifest import write_manifest, stamp_pages, write_component_jsonld
import evidence_levels
from share_detail import comparison_index, comparison_html

from site_paths import site_root
from share_paths import share_slug, prepare_paths, retire_generated_paths
from search_visibility import selected_context_links, selection

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://aisciencetracker.org/'
CHROME = os.environ.get('CHROME', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
SITE = 'AI Science Tracker'
DEFAULT_ALT = 'Preview card: AI Science Tracker, scientific discoveries enabled by AI, tracked from papers, preprints and institutional announcements since 2020.'
NOT_ROOT_RELATIVE = re.compile(r'^(https?:|data:|mailto:|#|\.\./|/)')
DOSSIERS = {
    'materials': {
        '2023-11-gnome': 'gnome',
        '2023-11-a-lab': 'a-lab',
        '2025-01-mattergen': 'mattergen',
    },
    'mathematics': {
        '2023-12-funsearch': 'funsearch',
        '2025-11-alphaevolve-tao': 'alphaevolve',
        '2024-07-alphaproof-imo': 'alphaproof',
        '2026-09-openai-navier-stokes': 'navier-stokes',
    },
    'seismology': {
        '2025-09-ai-enhanced-seismic-catalog-exposes-a-ring-fault-system-at-campi-flegrei': 'campi-flegrei',
        '2025-04-regional-deep-learning-phase-picking-reveals-24-additional-earthquakes-in-a-gorda-ridge-swarm': 'gorda-ridge',
        '2024-08-machine-learning-identifies-regional-low-magnitude-seismic-unrest-before-the-ridgecrest-and-anchorage-earthquakes':
            'ridgecrest-anchorage',
    },
    'astronomy': {
        '2021-11-exominer': 'exominer',
        '2023-05-exominer-69': 'kepler-multiplicity',
        '2025-03-euclid-lenti': 'euclid',
    },
    'floods': {
        '2024-03-previsione-alluvioni': 'ungauged-basins',
        '2024-11-flood-hub-globale': 'seven-day-forecasts',
    },
}
DOSSIER_IDS = {entry_id: (topic, section) for topic, cases in DOSSIERS.items()
               for entry_id, section in cases.items()}


def esc(s):
    return html.escape(str(s), quote=True)


def lead_org(name):
    """Same rule as index.html: organizations listed together count under the first one named."""
    return canonical_organization(name)['label']


def score(d):
    r = d['relevance']
    # Same rule as CatalogUI.score: never more than one level above the evidence.
    return min(round((r['impact'] + r['validation'] + r['novelty']) / 3 * 20), (r['validation'] + 1) * 20)


CITE_GUIDANCE = ('For a scientific claim, cite the original source linked in the entry and say that you found it through '
                 'AI Science Tracker (aisciencetracker.org), with a link to the entry page. For an evidence classification, '
                 'a count or a comparison across entries, cite AI Science Tracker with the entry or page URL and the '
                 'catalog date given after "As of".')


def snapshot_date(items):
    """The catalog snapshot date: the newest addition, so counts quoted elsewhere can be dated."""
    return max(d['added_date'] for d in items)


def count_sentence(items, grouped=True):
    """One dated count sentence, reused by the homepage, llms.txt and llms-full.txt.

    The locale catalogs key on a single {n}, so a grouped number is regrouped per language."""
    count = f'{len(items):,}' if grouped else len(items)
    return (f'As of {snapshot_date(items)}, {SITE} lists {count} catalog entries in '
            f'{len({d["field"] for d in items})} fields, each linked to its original source.')


def nice_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f'{d.day} {d:%b %Y}'


# Field labels that read awkwardly after "AI in".
FIELD_HEAD = {'other': 'other fields', 'multidisciplinary': 'multiple fields'}


GENERIC_ORG_WORDS = {'university', 'hospital', 'institute', 'school', 'college', 'department', 'research',
                     'center', 'centre', 'first', 'affiliated', 'the', 'of', 'and', 'for', 'national', 'state',
                     'medical', 'medicine', 'science', 'sciences', 'technology', 'academy', 'laboratory',
                     'faculty', 'general', 'clinical', 'foundation', 'health', 'international', 'central', 'federal',
                     'cancer', 'heart', 'eye', 'child', 'children', 'people', 's', 'division', 'unit', 'section', 'program'}


def distinctive_words(slug_text):
    return {w for w in slug_text.split('-') if w and w not in GENERIC_ORG_WORDS}


def short_org_name(name, limit=60):
    """A complete form of an organization name that fits limit: the name, its shortest alias, or its
    trailing acronym in parentheses. None when no complete form fits (the caller then clips)."""
    if len(name) <= limit:
        return name
    forms = [*canonical_organization(name).get('aliases', []), *re.findall(r'\(([A-Z][A-Za-z0-9-]{1,9})\)$', name)]
    return min((f for f in forms if len(f) <= limit), key=len, default=None)


def hub_title(text):
    # None keeps the default title when " · AI Science Tracker" would pass 60 characters.
    return text if len(text) + len(f' · {SITE}') <= 60 else None


def clip(text, n):
    return text if len(text) <= n else text[:n - 1].rsplit(' ', 1)[0].rstrip(',;:') + '…'


# The second lookbehind keeps an initial such as "Mortimer B. Zuckerman" in one sentence.
SENTENCE_END = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9“"(])')
# A trailing initial is part of a name ("Mortimer B. Zuckerman", "J. R. R. Tolkien") only after a
# capitalised name or another initial, so "vitamin C. Results" and "Phase I. Patients" still split.
# Abbreviations that end in a full stop but rarely end a sentence in record summaries.
_ABBREVIATION = re.compile(r'(?:\b(?:St|Dr|Inc|vs|sp|spp|et al)|\b(?:e\.g|i\.e|U\.S|U\.K))\.$')
_NAME_INITIAL = re.compile(r"(?:\b[A-Z]\.|\b(?!(?:Phase|Type|Stage|Grade|Group|Class|Vitamin|Factor|Hepatitis|Arm|Cohort|Series|Section|Table|Figure|Part|Appendix|Compound|Model|Panel|Lot|Site|Trial)\b)[A-Z][a-z'’-]+) [A-Z]\.$")


def split_sentences(text):
    parts = []
    for piece in SENTENCE_END.split(text.strip()):
        if parts and (_NAME_INITIAL.search(parts[-1]) or _ABBREVIATION.search(parts[-1])):
            parts[-1] += ' ' + piece
        else:
            parts.append(piece)
    return parts


DESC_MIN = 110  # meta description length limits


def describe(text, n=155, hard=160, lead=None, keep=''):
    """Meta description made of whole sentences: as many as fit in n characters, or the first
    sentence alone when it fits in hard; only longer first sentences fall back to clip().
    A too-short result is prefixed with lead (usually the title) when given. A period inside
    keep (an organization name such as "V. P. Kukhar Institute" or "Huai’an No. 1") never ends a sentence."""
    shield = keep.replace('. ', '.\x00')
    parts = [part.replace('\x00', ' ') for part in split_sentences(text.replace(keep, shield) if keep else text)]
    out = ''
    for part in parts:
        candidate = f'{out} {part}'.strip()
        if len(candidate) > n:
            break
        out = candidate
    if not out and len(parts[0]) <= hard:
        out = parts[0]
    out = out or clip(text, n)
    if lead and len(out) < DESC_MIN:
        combined = f'{lead.rstrip(".")}. {text}'
        out = describe(combined, n, hard)
        return out if len(out) >= DESC_MIN else clip(combined, n)
    return out


TITLE_FILLER = {'in', 'of', 'for', 'and', 'the', 'at', 'on', 'to', 'a', 'an', 'with', 'by', 'from', 'into', 'onto', 'between',
                'among', 'across', 'over', 'under', 'via', 'through', 'during', 'after', 'before', 'as', 'or', 'but', 'nor',
                'than', 'that', 'this', 'these', 'those', 'its', 'their', 'our', 'using', 'versus', 'vs', 'per', 'within',
                'without', 'toward', 'towards', 'against', 'about', 'each', 'both', 'is', 'are', 'was', 'were', 'be', 'not',
                'who', 'whom', 'whose', 'which', 'what', 'when', 'where', 'while', 'whether', 'if', 'because', 'although',
                'though', 'since', 'unless', 'until', 'whereas', 'once', 'how', 'why', 'so', 'yet', 'then', 'up', 'down', 'out',
                'off', 'upon', 'like', 'unlike', 'near', 'beyond', 'despite', 'throughout', 'plus', 'no', 'more', 'less', 'most',
                'least', 'very', 'too', 'also', 'only', 'even', 'still', 'rather', 'much', 'many', 'few', 'fewer', 'several',
                'some', 'any', 'all', 'other', 'another', 'such', 'same', 'often', 'just', 'almost', 'nearly', 'it', 'they',
                'we', 'he', 'she', 'his', 'her', 'been', 'being', 'has', 'have', 'had', 'do', 'does', 'did', 'can', 'could',
                'may', 'might', 'must', 'shall', 'should', 'will', 'would', 'one', 'two', 'three', 'four', 'five', 'six',
                'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve',
                # Participles and adjectives that need a following noun or complement ("based on", "patient-specific").
                'based', 'associated', 'integrated', 'guided', 'driven', 'derived', 'related', 'linked', 'dependent',
                'specific', 'induced', 'mediated', 'enabled', 'assisted', 'powered', 'inspired', 'informed', 'aided'}
# First halves of fixed terms ("machine learning", "deep learning", "artificial intelligence", "neural network").
TITLE_TERM_HEADS = {'machine', 'deep', 'artificial', 'neural', 'convolutional'}
TITLE_FILLER |= TITLE_TERM_HEADS
# Words ending in -ly that are nouns or adjectives, not dangling adverbs such as "previously" or "experimentally".
TITLE_LY_WORDS = {'early', 'assembly', 'anomaly', 'supply', 'family', 'elderly', 'daily', 'weekly', 'monthly', 'yearly',
                  'hourly', 'quarterly', 'friendly', 'acromegaly', 'italy', 'july', 'monopoly', 'reply', 'ally', 'rally',
                  'costly', 'orderly', 'acly'}


def title_end_ok(word, loose=False):
    """A clipped title may end on this word: no function word, initial, 1-2 character fragment or dangling -ly adverb.
    loose allows a term head ("Artificial") and a hyphenated participle ("Vesicles-Based") as the last word."""
    word = word.rstrip(',;:')
    low = word.lower()
    tail = low.rsplit('-', 1)[-1]
    if loose:
        filler = low in TITLE_FILLER - TITLE_TERM_HEADS
    else:
        filler = low in TITLE_FILLER or tail in TITLE_FILLER
    return not (filler or re.fullmatch(r'\w\.', word) or (len(word) <= 2 and word not in ('AI', 'CT'))
                or (tail.endswith('ly') and len(tail) > 4 and tail not in TITLE_LY_WORDS))


def clip_title(title, limit, at_comma=True):
    """Clip at a comma or word boundary, backing off until the last word before the ellipsis can end a title.
    Discovery titles pass at_comma=False: their commas usually separate list items ("Development, validation"),
    so a comma cut would leave a fragment; organization names keep the cut between units."""
    if len(title) <= limit:
        return title
    head = title[:limit - 1]
    open_paren = lambda text: text.count('(') > text.count(')')  # never end inside a parenthesis
    if at_comma and ', ' in head and head.rindex(', ') >= 20 and title[head.rindex(', ')] == ',' \
            and title_end_ok(head[:head.rindex(', ')].split()[-1]) and not open_paren(head[:head.rindex(', ')]):
        return head[:head.rindex(', ')]
    words = head.rsplit(' ', 1)[0].split()
    strict = list(words)
    while len(strict) > 1 and (not title_end_ok(strict[-1]) or open_paren(' '.join(strict))):
        strict.pop()
    if len(' '.join(strict)) < limit * 3 // 5:
        # Backing off past hyphenated participles and term heads can leave a generic stub ("Comparison of the
        # Efficacy…"); then only drop function words, allowing a term head ("…of Artificial…").
        while len(words) > 1 and (not title_end_ok(words[-1], loose=True) or open_paren(' '.join(words))):
            words.pop()
        if len(' '.join(words)) > len(' '.join(strict)):
            strict = words
    return ' '.join(strict).rstrip(',;:') + '…'


def fit_title(page, limit=60):
    """Drop the site suffix, then clip, so search titles stay within limit characters."""
    def fix(m):
        title = html.unescape(m.group(1))
        if len(title) > limit:
            title = title.removesuffix(f' · {SITE}')
        return f'<title>{esc(clip_title(title, limit))}</title>'
    return re.sub(r'<title>(.*?)</title>', fix, page, count=1, flags=re.S)


def relocate(fragment):
    """Rewrite href/src values for a page one directory below the site root (share/id.html),
    so root-relative links copied verbatim out of a top-level page (index.html, "styles.css", ...)
    still resolve. Absolute, data:, mailto:, anchor and already-relocated links are left alone."""
    i18n_css = site_root(Path(__file__).resolve().parents[1]) / 'assets' / 'i18n.css'
    if i18n_css.is_file():
        digest = hashlib.sha256(i18n_css.read_bytes()).hexdigest()[:12]
        fragment = fragment.replace('__I18N_CSS__', f'assets/i18n.css?v={digest}')
    def fix(m):
        attr, quote_char, value = m.group(1), m.group(2), m.group(3)
        if value == 'styles.css':
            value += '?v=' + hashlib.sha256((site_root(ROOT) / 'styles.css').read_bytes()).hexdigest()[:12]
        if NOT_ROOT_RELATIVE.match(value):
            return m.group(0)
        return f'{attr}={quote_char}../{value}{quote_char}'
    return re.sub(r'(href|src)=(["\'])([^"\']+)\2', fix, fragment)


def site_frame():
    """Pull the live header and footer out of index.html instead of retyping them, so a
    discovery page's nav/footer never drifts from the real site (docs/DESIGN.md: copy the
    frame, don't retype it). Drop aria-current, since no nav item is "current" on this page,
    the same choice already made for profile.html. Links stay root-relative here; the page
    writer applies relocate() once, over the whole assembled page."""
    source = (site_root(ROOT) / 'index.html').read_text()
    header = re.search(r'<header class="header">.*?</header>', source, re.S).group(0)
    footer = re.search(r'<footer class="footer">.*?</footer>', source, re.S).group(0)
    return header.replace(' aria-current="page"', ''), footer


def run_catalog_ui(items, archived=False):
    """Render each record's source links, source-check disclosure and correction-issue link with the same
    assets/catalog-ui.js the live pages use (one Node process for all records), so a discovery
    page never repeats that wording or that URL-building logic in a second, Python copy."""
    cites_path = ROOT / 'data/citations.json'
    snapshot = json.loads(cites_path.read_text()) if cites_path.exists() else {}
    cites = snapshot.get('records', {})
    # Relationship links show the target's title; an archived target is marked as such.
    archive_file = ROOT / 'data/archived-discoveries.json'
    archived_rows = json.loads(archive_file.read_text()) if archive_file.exists() else []
    archived_ids = {r['id'] for r in archived_rows}
    titles = {r['id']: {'title': r['title'], 'archived': r['id'] in archived_ids} for r in [*archived_rows, *items]}
    items = [dict(r, citation=dict(cites[r['id']], checked=snapshot.get('checked'))) if r['id'] in cites else r for r in items]
    script = ("require(process.argv[1]);"
              "const {items, titles, archived} = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "CatalogUI.recordTitles = titles;"
              "const out = {};"
              "for (const r of items) out[r.id] = {links: CatalogUI.sourceLinks(r), details: CatalogUI.sourceDetails(r, archived), status: CatalogUI.sourceBadge(r), correction: CatalogUI.correctionUrl(r), reference: CatalogUI.reference(r)};"
              "process.stdout.write(JSON.stringify(out));")
    result = subprocess.run(['node', '-e', script, str(site_root(ROOT) / 'assets/catalog-ui.js')],
                            input=json.dumps({'items': items, 'titles': titles, 'archived': archived}), capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


CARD = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<link rel="stylesheet" href="{css}">
</head><body class="og-card">
<div class="og-frame">
  <p class="og-brand"><svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#f2f6ff"/><path d="M8 24v-6M12 24v-11M16 24v-15M20 24v-8M24 24v-4" stroke="#12367e" stroke-width="2.6" stroke-linecap="round"/></svg>{site}</p>
  <h1>{title}</h1>
  <p class="og-meta">{meta}</p>
  {score_row}
</div></body></html>"""


def card_html(css, title, meta, score_row=''):
    return CARD.format(css=css, site=SITE, title=title, meta=meta, score_row=score_row)


def screenshot(page, out):
    from PIL import Image  # Only needed when a card is actually rendered, so CI parity checks skip it.
    # Cards always use the light theme, whatever the rendering machine's appearance setting.
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--blink-settings=preferredColorScheme=1',
                    '--force-device-scale-factor=1', '--window-size=1200,630',
                    '--virtual-time-budget=2000', f'--screenshot={out}', page.as_uri()],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # Cards are flat two-color layouts: a 32-color palette looks the same and is about 3x smaller.
    with Image.open(out) as image:
        card = image.convert('RGB').quantize(32, method=Image.Quantize.FASTOCTREE)
    card.save(out, optimize=True)


def render_cards(items, force, reuse_images=False):
    if force and reuse_images:
        raise ValueError('Forced rendering and image reuse are incompatible')
    out_dir = site_root(ROOT) / 'og'
    out_dir.mkdir(exist_ok=True)
    manifest_path = out_dir / 'card-hashes.json'
    hashes = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    assets = (site_root(ROOT) / 'styles.css').read_bytes() + b''.join(
        p.read_bytes() for p in sorted((site_root(ROOT) / 'assets/fonts').glob('*.woff2')))
    css = (site_root(ROOT) / 'styles.css').as_uri()
    cards = [('default', card_html(css, 'Scientific discoveries enabled by AI',
                                   'Tracked from papers, preprints and announcements since 2020'))]
    for d in items:
        row = (f'<p class="og-score"><span class="metro"><i style="width:{score(d)}%"></i></span> '
               f'Relevance {score(d)} · {esc(d["field"])}</p>')
        cards.append((d['id'], card_html(css, esc(clip(d['title'], 150)),
                      f'{esc(clip(d["organization"], 90))} · {nice_date(d["publication_date"])}', row)))
    updated = {}
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / 'card.html'
        for name, content in cards:
            digest = hashlib.sha256(content.replace(css, 'styles.css').encode() + assets).hexdigest()
            updated[name] = digest
            out = out_dir / f'{name}.png'
            if reuse_images:
                if not out.is_file():
                    raise ValueError(f'Cannot reuse missing image: {name}')
                continue
            if force or not out.exists() or hashes.get(name) != digest:
                page.write_text(content)
                print(f'card {name}', file=sys.stderr)
                screenshot(page, out)
    manifest_path.write_text(json.dumps(updated, indent=2, sort_keys=True) + '\n')


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self' https://cloudflareinsights.com; object-src 'none'; base-uri 'self'; form-action 'self'">
<script type="speculationrules">{{"prerender":[{{"where":{{"and":[{{"href_matches":"/*"}},{{"not":{{"href_matches":"/data/*"}}}},{{"not":{{"href_matches":"/api/*"}}}},{{"not":{{"href_matches":"/og/*"}}}},{{"not":{{"href_matches":"/*.xml"}}}},{{"not":{{"href_matches":"/*.txt"}}}}]}},"eagerness":"moderate"}}]}}</script><!-- Cloudflare Web Analytics --><script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{{"token": "04bfc0ca5b5e4460b4c8ee6bb5055925"}}'></script><!-- End Cloudflare Web Analytics -->
<script>document.documentElement.classList.add("js")</script><!-- lets the section menu collapse behind its button on narrow screens -->
<title>{title} · {site}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{base}{path}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{site}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{base}{path}">
<meta property="og:image" content="{base}og/{img}.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{imgalt}">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image:alt" content="{imgalt}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@AISciTracker">
<meta name="theme-color" content="#12367e">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%2312367e'/%3E%3Cpath d='M8 24v-6M12 24v-11M16 24v-15M20 24v-8M24 24v-4' stroke='%23f2f6ff' stroke-width='2.6' stroke-linecap='round'/%3E%3C/svg%3E">
<link rel="preload" href="assets/fonts/schibsted-grotesk-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="styles.css">
<link rel="stylesheet" href="__I18N_CSS__">
<link rel="alternate" type="application/atom+xml" title="{site}" href="{base}feed.xml">
{jsonld}
</head>
<body class="static-page">
{header}

<section class="banda banda-bassa" aria-labelledby="titolo-pagina">
  <div class="wrap">
    <h1 id="titolo-pagina">{title}</h1>
    <p class="lead">{lead}</p>
  </div>
</section>

<main id="content" tabindex="-1">
  <section class="sez"><div class="wrap">
    {h2}<div class="piatto">{article}</div>{after}
    <p class="sez-sub">{more}</p>
  </div></section>{extra}
</main>

{footer}
</body>
</html>
"""


CREATOR = {'@type': 'Person', '@id': BASE + '#maintainer', 'name': 'Marcello Pichini', 'url': 'https://github.com/marcello-pichini',
           'sameAs': ['https://orcid.org/0009-0007-4958-371X']}
PUBLISHER = {'@type': 'Organization', '@id': BASE + '#organization', 'name': SITE, 'url': BASE,
             'logo': BASE + 'assets/logo.png', 'publishingPrinciples': BASE + 'methodology.html',
             'sameAs': ['https://github.com/marcello-pichini/ai-science-tracker', 'https://doi.org/10.5281/zenodo.24217686',
                        'https://huggingface.co/datasets/marcello-pichini/ai-science-tracker',
                        'https://www.linkedin.com/company/aisciencetracker/', 'https://www.wikidata.org/wiki/Q142372940',
                        'https://www.kaggle.com/datasets/marcellopichini/ai-science-tracker-ai-enabled-discoveries',
                        'https://x.com/AISciTracker', 'https://www.youtube.com/channel/UCZML6UXxUp197KHI5bIdNGg']}
LICENSE_URL = 'https://creativecommons.org/licenses/by/4.0/'
DATASET_ID = BASE + 'dataset.html#scientific-dataset'
SECURITY_DATASET_ID = BASE + 'dataset.html#security-dataset'


def json_alternate(kind, record_id):
    """Head link to the record's static API file, so agents can fetch the structured record from its page."""
    return f'<link rel="alternate" type="application/json" href="{BASE}api/v1/{kind}/{quote(record_id)}.json">\n'


def jsonld(data):
    """Inline JSON-LD; '<' is escaped so record text can never close the script element."""
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    return f'<script type="application/ld+json">\n{text}\n</script>'


def breadcrumb(name, path):
    return {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': 1, 'name': 'AI Science Tracker', 'item': BASE},
        {'@type': 'ListItem', 'position': 2, 'name': name, 'item': BASE + path}]}


RECORD_CHANGED = {}  # id -> date the record or its plain-language text last changed, from data/record-lastmod.json


def track_record_changes(records, plain):
    """Date content edits (corrections, plain texts) that carry no review date. No history means no known edit."""
    path = ROOT / 'data/record-lastmod.json'
    state = json.loads(path.read_text()) if path.is_file() else {}
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    out = {}
    for d in records:
        digest = hashlib.sha256(json.dumps([d, plain_text(plain, d['id'])], sort_keys=True).encode()).hexdigest()[:16]
        known = (state.get(d['id']) or '').split(' ')
        if known[0] == digest:
            changed = known[1] if len(known) == 2 else ''
        else:
            changed = today if known[0] else ''
        out[d['id']] = f'{digest} {changed}'.strip()
        if changed:
            RECORD_CHANGED[d['id']] = changed
    path.write_text(json.dumps(out, indent=0, sort_keys=True) + '\n')


def cite_inside(article, cite):
    """Put the citation inside the entry, whose wrapping rule breaks long source URLs on narrow screens."""
    head, tag, tail = article.rpartition('</article>')
    return head + cite + tag + tail if tag else article + cite


def record_modified(d):
    """Last catalog change we can date: addition, a recorded source/follow-up review or a tracked content edit."""
    dates = [d.get('added_date') or d['publication_date'], RECORD_CHANGED.get(d['id'], '')] + [(d.get(k) or {}).get('date') or '' for k in ('source_review', 'follow_up_review')]
    return max(x for x in dates if x)


def discovery_jsonld(d, image='default', archived=False):
    # The catalog author wrote the entry. Date the source separately, including
    # when the source is an announcement and the linked paper has another date.
    source = {'@type': 'ScholarlyArticle' if d['source_type'] == 'paper' else 'CreativeWork',
              'url': d['source_url'], 'datePublished': d['publication_date']}
    url = f'{BASE}share/{share_slug(d["id"])}.html'
    work = {'@type': 'Article', 'name': d['title'], 'headline': d['title'], 'author': CREATOR, 'publisher': PUBLISHER, 'abstract': d['summary'],
            'datePublished': d['added_date'], 'dateModified': record_modified(d), 'inLanguage': 'en', 'url': url, 'keywords': d['field'],
            'isBasedOn': source, 'image': f'{BASE}og/{image}.png'}
    data = {'@context': 'https://schema.org/', '@type': 'WebPage', 'name': d['title'], 'description': d['summary'],
            'url': url, 'inLanguage': 'en', 'license': LICENSE_URL, 'creator': CREATOR, 'publisher': PUBLISHER,
            'dateModified': record_modified(d), 'mainEntity': work, 'isPartOf': {'@id': DATASET_ID},
            'breadcrumb': breadcrumb(d['title'], f'share/{share_slug(d["id"])}.html'),
            'about': {'@type': 'Thing', 'name': d['title']}, 'isBasedOn': d['source_url']}
    paper = d['paper_url'] or (d['source_url'] if d['source_type'] == 'paper' else None)
    if paper:
        # A DOI names the paper unambiguously; only the identifier is emitted, never invented authors or titles.
        if paper.lower().startswith(('https://doi.org/', 'http://doi.org/', 'https://dx.doi.org/')):
            paper = {'@type': 'ScholarlyArticle', 'identifier': paper, 'url': paper}
        data['citation'] = paper
        work['citation'] = paper
    if archived:  # An archived entry is no longer presented as a catalog article.
        del data['mainEntity']
    return jsonld(data)


def profile_jsonld(name, desc, path, organization=False, security=False, page_type='CollectionPage'):
    data = {'@context': 'https://schema.org/', '@type': page_type, 'name': name, 'description': desc,
            'url': BASE + path, 'inLanguage': 'en', 'license': LICENSE_URL, 'creator': CREATOR, 'publisher': PUBLISHER,
            'isPartOf': {'@id': DATASET_ID},
            'breadcrumb': breadcrumb(name, path)}
    if security:
        data['isPartOf'] = {'@id': SECURITY_DATASET_ID}
    if organization:
        data['about'] = {'@type': 'Organization', 'name': name}
    return jsonld(data)


# Letters NFKD does not decompose; anything else outside ASCII still becomes a separator.
SLUG_LETTERS = str.maketrans({'ø': 'o', 'ß': 'ss', 'æ': 'ae', 'œ': 'oe', 'ł': 'l', 'đ': 'd', 'ı': 'i', 'þ': 'th', 'ð': 'd', 'ħ': 'h'})


SHORT_PROFILE_PATHS = {
    'university-of-washington-institute-for-protein-design': 'uw-ipd',
    'shanghai-ninth-people-s-hospital-affiliated-to-shanghai-jiao-tong-university-school-of-medicine':
        'shanghai-ninth-peoples-hospital',
    'second-affiliated-hospital-and-yuying-children-s-hospital-of-wenzhou-medical-university':
        'wenzhou-second-affiliated-yuying-hospital',
    'shuguang-hospital-affiliated-to-shanghai-university-of-traditional-chinese-medicine':
        'shuguang-hospital-shanghai',
    'first-teaching-hospital-of-tianjin-university-of-traditional-chinese-medicine':
        'tianjin-first-teaching-hospital-tcm',
    'guangdong-provincial-people-s-hospital-guangdong-academy-of-medical-sciences':
        'guangdong-provincial-peoples-hospital',
    'sichuan-academy-of-medical-sciences-and-sichuan-provincial-people-s-hospital':
        'sichuan-provincial-peoples-hospital',
}


def slug(text):
    # Accented letters keep their base letter ("Skåne" -> "skane"), so a slug never loses letters.
    folded = ''.join(c for c in unicodedata.normalize('NFKD', text.lower().translate(SLUG_LETTERS)) if not unicodedata.combining(c))
    key = re.sub(r'[^a-z0-9]+', '-', folded).strip('-')
    return SHORT_PROFILE_PATHS.get(key, key)


def legacy_slug(text):
    """Slug used before 27 November 2026, which dropped accented letters; kept only to redirect old URLs."""
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def safe_url(u):
    return u if re.match(r'^https?://', u or '') else '#'


def discovery_article(d, fam, ui, link_title=False, archived=False, detail_page=False, plain_text_content=''):
    """Same fields and markup as index.html's voce(), minus JS-only copy controls."""
    p = score(d)
    family = (f'<p class="modello">Family {esc(fam["name"])}: <a href="profiles/family-{quote(fam["id"])}.html">profile</a> '
              f'&middot; <a href="models.html#fam-{esc(fam["id"])}">models page</a></p>') if fam else ''
    tech = f'<p class="tech"><span>Technology:</span> {esc(d["ai_technology"])}</p>' if d['ai_technology'] else ''
    title_html = f'<a href="share/{share_slug(esc(d["id"]))}.html">{esc(d["title"])}</a>' if link_title else esc(d['title'])
    r = d['relevance']
    # An archived entry keeps its text and reason but is no longer scored as an active discovery.
    meter = '' if archived or detail_page else (f'<span class="punteggio" title="Impact {r["impact"]}/5, validation {r["validation"]}/5, novelty {r["novelty"]}/5">'
                                 f'Editorial relevance {p}<span class="metro" aria-hidden="true"><i style="width:{p}%"></i></span></span>')
    organization = esc(d['organization']) if archived else f'<a href="profiles/org-{slug(lead_org(d["organization"]))}.html">{esc(d["organization"])}</a>'
    details = ui['details']
    tested = (d.get('evidence') or {}).get('tested') or ''
    if detail_page and tested and any(' '.join(tested.split()) in ' '.join(text.split())
                                      for text in (d['summary'], plain_text_content)):
        details = re.sub(r'<div><dt>Test and result</dt><dd>.*?</dd></div>', '', details, count=1, flags=re.S)
    if detail_page and not d.get('follow_up') and not d.get('relationships') and not d.get('follow_up_review'):
        details = re.sub(r'<details class="source-details"><summary>Follow-up and relationships</summary>.*?</details>', '', details, flags=re.S)
    return f"""<article class="voce" id="{esc(d['id'])}">
    <div class="voce-meta"><time datetime="{esc(d['publication_date'])}">{esc(nice_date(d['publication_date']))}</time>{organization}</div>
    {"" if detail_page else f"<h3>{title_html}</h3>"}
    {'' if archived else ui['status']}
    <p class="sommario"><b>{"Finding / tested result" if d.get("evidence", {}).get("tested") == d["summary"] else "Finding"}:</b> {esc(d['summary'])}</p>
    {tech}
    {family}
    <div class="voce-footer">
      {meter}
      <span class="etich">{esc(d['field'])}</span>
      <span class="collegamenti">{ui['links']} <a class="correction-link" href="{esc(ui['correction'])}" rel="noopener" aria-label="Suggest a correction: {esc(d['title'])}">Suggest a correction</a></span>
    </div>
    {details}
  </article>"""


TITLE_MAX = 60
STOP_WORDS = frozenset('''the and for with from into that this these those than then their there were was are has have
had not but its new using used use via based model models data study studies result results shows show showed
identifies identified predicts predicted helps help can more most first after over under between across within
which while when where also two three four five one all any per out who how what our its such'''.split())
# Single-discovery organization pages mostly repeat their discovery page: keep them reachable but noindex.
ORG_INDEX_MIN = 2
VULN_TERMS_URL = 'https://github.com/marcello-pichini/ai-science-tracker/blob/main/docs/vulnerability-sources.md'
NON_ORGANIZATION = re.compile(r'independent research|^\d+-author', re.I)


def non_organization(name):
    """Placeholder, collaboration-size and unattributed labels are not institutions."""
    return bool(NON_ORGANIZATION.search(name)) or canonical_organization(name)['kind'] == 'unknown affiliation'


def org_indexable(name, count):
    """Non-organization labels and single-discovery pages stay reachable but out of search and the sitemap."""
    return count >= ORG_INDEX_MIN and not non_organization(name)
PROFILE_FULL_CARDS = 10
COLLECTION_PAGE_SIZE = 1000
RELATED_LIMIT = 5
TOPIC_THRESHOLD = 0.12


def search_title(d, limit=TITLE_MAX):
    """Short <title> for search results; the H1, og:title and JSON-LD keep the full title."""
    if d.get('search_title'):
        return d['search_title']
    # The suffix tells searchers this is an AI-discovery review, not the paper itself.
    suffix = ' · AI discovery' if d['field'] in ('other', 'multidisciplinary') else f' · AI in {d["field"]}'
    if len(d['title']) + len(suffix) <= limit:
        return d['title'] + suffix
    # Too long for the suffix: keep the title's own words rather than the field label.
    return clip_title(d['title'], limit, at_comma=False)


def topic_words(row):
    text = f'{row["title"]} {row["summary"]} {row["ai_technology"]}'.lower()
    return frozenset(w for w in re.findall(r'[a-z][a-z0-9-]{2,}', text) if w not in STOP_WORDS)


def topic_similarity(a, b):
    return len(a & b) / ((len(a) * len(b)) ** 0.5) if a and b else 0.0


def related_section(d, candidates, families):
    """Prefer recorded links, then exact catalog context, then similar wording in the same field."""
    current_id = d['id']
    words = topic_words(d)
    outgoing = {link['target_id'] for link in d.get('relationships', [])}
    affiliation = canonical_organization(d['organization'])
    current_org = affiliation['label'] if affiliation['kind'] != 'unknown affiliation' else None
    current_date = datetime.date.fromisoformat(d['publication_date'])
    technology = d['ai_technology'].strip().casefold()
    ranked = []
    for row, org, day, incoming, tech, other_words in candidates:
        other_id = row['id']
        if other_id == current_id:
            continue
        documented = other_id in outgoing or current_id in incoming
        shared_family = bool(families.get(current_id, set()) & families.get(other_id, set()))
        same_field = d['field'] == row['field']
        same_technology = bool(technology and technology == tech)
        same_org = current_org == org
        similarity = topic_similarity(words, other_words) if same_field else 0.0
        exact = any((documented, shared_family, same_technology, same_field and same_org))
        if not exact and similarity < TOPIC_THRESHOLD:
            continue
        reason = ('Documented relationship' if documented else 'Shared model family' if shared_family
                  else 'Same recorded technology' if same_technology
                  else 'Same field and first-listed affiliation' if same_field and same_org
                  else 'Similar topic in the same field')
        key = (not documented, not (same_field and (shared_family or same_technology)),
               not shared_family, not same_technology, not (same_field and same_org),
               not same_field, not exact, -round(similarity, 6), abs((current_date - day).days), other_id)
        ranked.append((key, row, reason))
    if not ranked:
        return ''
    links = ''.join(f'<li><a href="share/{share_slug(quote(row["id"]))}.html">{esc(row["title"])}</a>'
                    f' &middot; {esc(nice_date(row["publication_date"]))} · {reason}</li>'
                    for _, row, reason in sorted(ranked)[:RELATED_LIMIT])
    return ('\n  <section class="sez"><div class="wrap prosa"><h2>Related catalog entries</h2>'
            '<p>Links use documented relationships where available, plus shared catalog context. '
            'A shared topic or model family does not establish a scientific dependency.</p>'
            f'<ul>{links}</ul></div></section>')


def has_retraction(record):
    return any(event['kind'] == 'retraction' for event in record.get('follow_up', ()))


def write_discovery_pages(items, models, images, archived=False, related_items=None, plain=None, *, eligible=None, protected_orgs=()):
    """Each page is a full, self-canonical page in the shared frame, indexable without
    JavaScript, replacing the earlier noindex/meta-refresh stub."""
    out = site_root(ROOT) / 'share'
    out.mkdir(exist_ok=True)
    header, footer = site_frame()
    claims_by_parent = {}
    claims_file = ROOT / 'data/claims.json'
    for c in json.loads(claims_file.read_text())['claims'] if claims_file.exists() else []:
        claims_by_parent.setdefault(c['parent_discovery_id'], []).append(c)
    fam_by_discovery = {}
    families_by_discovery = {}
    for f in models['families']:
        for did in f['discoveries']:
            fam_by_discovery.setdefault(did, f)
            families_by_discovery.setdefault(did, set()).add(f['id'])
    candidates = [(row, lead_org(row['organization']), datetime.date.fromisoformat(row['publication_date']),
                   {link['target_id'] for link in row.get('relationships', [])}, row['ai_technology'].strip().casefold(),
                   topic_words(row))
                  for row in (items if related_items is None else related_items)]
    selected = candidates if eligible is None else [c for c in candidates if c[0]['id'] in eligible]
    active_context = items if related_items is None else related_items
    comparisons = comparison_index(active_context)
    comparison_snapshot = snapshot_date(active_context) if active_context else ''
    fields = {row['field'] for row, *_ in candidates}
    years = {row['publication_date'][:4] for row, *_ in candidates}
    budget = TITLE_MAX - len('Archived: ') if archived else TITLE_MAX
    descriptions = json.loads(Path(__file__).with_name('search-descriptions.json').read_text())
    titles = {d['id']: search_title(d, budget) for d in items}
    seen = {}
    for t in titles.values():
        seen[t] = seen.get(t, 0) + 1
    for d in items:
        if seen[titles[d['id']]] > 1 and not d.get('search_title'):
            titles[d['id']] = clip_title(d['title'], budget - 7, at_comma=False) + f' ({d["publication_date"][:4]})'
    seen = {}
    for t in titles.values():
        seen[t] = seen.get(t, 0) + 1
    for d in items:
        if seen[titles[d['id']]] > 1 and not d.get('search_title'):
            titles[d['id']] = clip_title(d['title'], budget - 10, at_comma=False) + f' ({d["publication_date"][:7]})'  # month separates same-year twins
    # Keep adjacent records browsable even when a filtered collection lists a selection.
    adjacent = {}
    if eligible is not None and len(items) > 1:
        ordered = sorted(items, key=lambda r: (r['id'] in eligible, r['publication_date'], r['id']))
        for index, row in enumerate(ordered):
            links = []
            for offset, label in ((-1, 'Previous'), (1, 'Next')):
                if (0 <= index + offset < len(ordered) and
                        (ordered[index + offset]['id'] in eligible) == (row['id'] in eligible)):
                    target = ordered[index + offset]
                    links.append(f'<a href="share/{share_slug(quote(target["id"]))}.html" title="{esc(target["title"])}">{label} entry</a>')
            adjacent[row['id']] = ' · '.join(links)
    visible_orgs = {slug(name) for name in search_organizations(active_context, eligible, protected_orgs)}
    # Keep one direct route to affiliations that have no other static entry point.
    catalog_ids = {row["id"] for row in active_context}
    if eligible is not None:
        unlisted_orgs = {slug(lead_org(row['organization'])) for row in active_context if row['id'] not in eligible}
        visible_orgs.update(slug(lead_org(row['organization'])) for row in items
                            if slug(lead_org(row['organization'])) not in unlisted_orgs)
    ui = run_catalog_ui(items, archived=bool(archived))
    for d in items:
        has_image = images or (site_root(ROOT) / 'og' / f'{d["id"]}.png').is_file()
        article = discovery_article(d, fam_by_discovery.get(d['id']), ui[d['id']], archived=archived, detail_page=True,
                                    plain_text_content=plain_text(plain or {}, d['id']))
        more = ('<a href="/">Browse the current catalog</a>.' if archived else
                f'<a href="/#discovery={quote(d["id"])}">Open in the full catalog</a> for filters, charts and related discoveries.')
        lead = f'{esc(d["organization"])} &middot; {esc(nice_date(d["publication_date"]))} &middot; {esc(d["field"])}'
        modified = record_modified(d)
        lead += f' &middot; Entry updated <time datetime="{esc(modified)}">{esc(nice_date(modified))}</time>'
        if d['field'] in fields:
            more += f' <a href="profiles/field-{slug(d["field"])}.html">Browse {esc(d["field"])} discoveries</a>.'
        year = d['publication_date'][:4]
        if year in years and not archived:
            more += f' <a href="profiles/year-{year}.html">Browse {year} discoveries</a>.'
        # The card names only the first family; link the others so their profiles are not orphaned.
        other_families = [f for f in models['families'] if d['id'] in f['discoveries'] and f is not fam_by_discovery.get(d['id'])]
        if other_families and not archived:
            more += ' Also linked model families: ' + ', '.join(
                f'<a href="profiles/family-{quote(f["id"])}.html">{esc(f["name"])}</a>' for f in other_families) + '.'
        if d['id'] in DOSSIER_IDS and not archived:
            topic, section = DOSSIER_IDS[d['id']]
            more += f' <a href="{topic}-dossier.html#{section}">Read the {topic} evidence dossier</a>.'
        for c in ([] if archived else claims_by_parent.get(d['id'], [])):
            more += f' Open problem: <a href="claims.html#{quote(c["id"])}">{esc(c["title"])}</a>.'
        if archived:
            lead = f'Archived catalog entry &middot; {lead}'
        if adjacent.get(d['id']):
            more += ' ' + adjacent[d['id']] + '.'
        short = '' if archived else plain_short_version(d, plain or {}, has_image)
        related = selected if eligible is not None and d['id'] in eligible else candidates
        has_plain = bool(plain_text(plain or {}, d['id']))
        specialists = ('<h2>For specialists</h2>' if has_plain and not archived
                       else '<h2 class="vis-nascosto">Discovery</h2>')
        page = PAGE.format(title=esc(d['title']), site=SITE, desc=esc(descriptions.get(d['id']) or describe(d['summary'], lead=d['title'])), base=BASE,
                           path=f'share/{share_slug(d["id"])}.html', img=d['id'] if has_image else 'default',
                           imgalt=esc(f'Preview card: {d["title"]}') if has_image else DEFAULT_ALT,
                           jsonld=(json_alternate('discoveries', d['id']) if not archived or has_retraction(d) else '')
                           + discovery_jsonld(d, d['id'] if has_image else 'default', archived),
                           # Without plain text the meter follows the finding, so each page opens with its own words.
                           h2=(short if has_plain else '') + specialists, after='' if has_plain else short, more=more, extra=('' if archived else comparison_html(d, comparisons, comparison_snapshot)) + related_section(d, related, families_by_discovery),
                           header=header, footer=footer, lead=lead,
                           article=article if archived else cite_inside(article, f'<p><b>Cite this entry:</b> {esc(ui[d["id"]]["reference"])}</p>'))
        page = page.replace(f'<title>{esc(d["title"])} · {SITE}</title>',
                            f'<title>{"Archived: " if archived else ""}{esc(titles[d["id"]])}</title>', 1)
        if eligible is not None and d['id'] not in eligible:
            page = re.sub(r'<meta name="robots"[^>]*>\s*', '', page)
            page = page.replace('<link rel="canonical"', '<meta name="robots" content="noindex, follow">\n<link rel="canonical"', 1)
        elif eligible is not None:
            page = selected_context_links(page, eligible, visible_orgs, catalog_ids)
        (out / f'{share_slug(d["id"])}.html').write_text('\n'.join(line.rstrip() for line in relocate(page).splitlines()) + '\n')


def releases_table(models):
    rows = ''.join(f"""<tr><td data-l="Date"><time datetime="{esc(m['date'])}">{esc(nice_date(m['date']))}</time></td>
    <td data-l="Model" class="nome">{f'<a href="{esc(safe_url(m["link"]))}" rel="noopener">{esc(m["name"])}</a>' if m.get('link') else esc(m['name'])}</td>
    <td data-l="Access">{esc(m.get('access') or '')}</td></tr>""" for m in sorted(models, key=lambda m: m['date'], reverse=True))
    return f"""
  <section class="sez"><div class="wrap">
    <h2>{len(models)} model release{'' if len(models) == 1 else 's'}</h2>
    <p class="sez-sub">Epoch AI data (CC BY 4.0), newest first. A discovery is attributed to a model family, not to a specific release.</p>
    <table class="tab-rilasci"><thead><tr><th>Date</th><th>Model</th><th>Access</th></tr></thead><tbody>{rows}</tbody></table>
  </div></section>""" if models else ''


def family_summary(rows, name):
    """The same stored-link scope and deterministic examples as FamilyOutcomes."""
    def members(records):
        return '<ul>' + ''.join(f'<li><a href="/#discovery={quote(d["id"])}">{esc(d["title"])}</a></li>' for d in records) + '</ul>' if records else '<p>No scientific uses are linked in this catalog.</p>'

    def test_context(d):
        value = d.get('evidence', {}).get('test_type')
        return 'Not annotated in this catalog' if not value else 'Test context unspecified in annotation' if value == 'not reported' else value

    def fields():
        # List each study once, with its test context beside it.
        grouped = {}
        for row in rows:
            grouped.setdefault(row['field'], []).append(row)
        sections = []
        for label, group in sorted(grouped.items()):
            links = ''.join(f'<li><a href="/#discovery={quote(d["id"])}">{esc(d["title"])}</a>'
                            f' · {esc(test_context(d))}</li>' for d in group)
            count = len(group)
            sections.append(f'<details class="source-details"><summary>{esc(label)} · {count} '
                            f'{"linked record" if count == 1 else "linked records"}</summary><ul>{links}</ul></details>')
        return '<h3>Represented fields</h3>' + ''.join(sections)

    def counts(title, key):
        totals = Counter(key(d) for d in rows)
        return f'<h3>{title}</h3><ul>' + ''.join(
            f'<li>{esc(label)} · {count}</li>' for label, count in sorted(totals.items())) + '</ul>'

    annotated = sum(bool(d.get('evidence')) for d in rows)
    reviewed = sum(bool(d.get('source_review', {}).get('date') and d.get('source_review', {}).get('scope')) for d in rows)
    # Stable two-pass sorting keeps equal-date examples in ID order.
    examples = sorted(sorted(rows, key=lambda d: d['id']), key=lambda d: d['publication_date'], reverse=True)[:3]
    return f'<section aria-label="Represented scientific uses"><h2>Where {esc(name)} appears in the catalog</h2><p><b>Evidence annotations:</b> {annotated}/{len(rows)} linked records. <b>Structured review date and scope:</b> {reviewed}/{len(rows)}. Missing review metadata does not prove a source was never checked.</p><details class="source-details"><summary>Why linked?</summary><p>These associations match family names in discovery titles and technology text. They are not verified model-version assignments or causal attribution. Missing links do not establish absence of use. A record may link to multiple families.</p></details>' + (fields() + counts('Test contexts', test_context) + counts('Annotation coverage', lambda d: 'Evidence annotation present' if d.get('evidence') else 'Not annotated in this catalog') if rows else '<p>No scientific uses are linked in this catalog.</p>') + '<h3>Examples</h3><p>Up to three linked records, newest publication date first, then stable ID. This selection is not a ranking.</p>' + members(examples) + '</section>'


def family_affiliations(rows):
    """Preserve first-affiliation profile links outside the concise family lead."""
    names = sorted({lead_org(d['organization']) for d in rows})
    links = ''.join(f'<li><a href="profiles/org-{slug(name)}.html">{esc(name)}</a></li>' for name in names)
    return (f'<h2>First-listed affiliations</h2><details class="source-details">'
            f'<summary>{len(names)} first-affiliation groups in linked records</summary>'
            '<p>Grouping uses the first listed affiliation; complete source labels remain on each entry.</p>'
            f'<ul class="elenco-profili">{links}</ul></details>') if names else ''


def collection_summary(rows, title, by_year=False):
    """Source-derived orientation and cross-links, without completeness or trend claims."""
    counts = Counter(d['field'] if by_year else d['publication_date'][:4] for d in rows)
    links = []
    for key, count in sorted(counts.items(), reverse=not by_year):
        path = f'profiles/field-{slug(key)}.html' if by_year else f'profiles/year-{key}.html'
        links.append(f'<li><a href="{path}">{esc(key)}</a> · {count:,} {"entry" if count == 1 else "entries"} in this selection</li>')
    annotated = sum(bool(d.get('evidence')) for d in rows)
    dates = sorted(d['publication_date'] for d in rows)
    dimension = 'field' if by_year else 'year'
    return (f'<section class="prosa" aria-label="Collection overview"><h2>About {esc(title)}</h2>'
            f'<p>This selection contains {len(rows):,} catalog entries dated {nice_date(dates[0])} to {nice_date(dates[-1])}. '
            f'{annotated:,} include structured evidence annotations describing reported tests, the AI contribution and remaining limits. '
            'Missing annotations mean those details have not been structured here, not that a study lacks evidence.</p>'
            '<p>Dates follow the catalog publication policy. Coverage is selected and incomplete; entries can overlap or describe several results. '
            'Counts do not measure independent discoveries, clinical benefit or worldwide research output. '
            '<a href="methodology.html">Read the selection and evidence policy</a> or '
            '<a href="profiles/catalog-evidence.html">compare catalog coverage by year and field</a>.</p>'
            f'<details><summary>Explore this selection by {dimension}</summary><p>Counts refer to this selection; '
            f'each link opens the full {dimension} collection.</p><ul>{"".join(links)}</ul></details></section>')


NOTABLE_LIMIT = 10
COLLECTION_LEADS = {
    'year-2023': (
        'In 2023, AI helped find mathematical constructions, predict crystal structures and read letters inside an unopened scroll.',
        (
            ('2023-12-funsearch', 'FunSearch and cap sets',
             'A language model proposed programs that found larger cap sets in some dimensions. The problems needed an automatic way to evaluate them.'),
            ('2023-11-gnome', 'GNoME crystal predictions',
             'A graph neural network predicted crystal structures. Other labs synthesized some of them, and most predicted stable structures had still to be made.'),
            ('2023-10-ercolano-prime-lettere', 'Vesuvius Challenge scroll reading',
             'A model trained on crack patterns helped reveal a word in an unopened scroll. Papyrologists assessed the faint letters, and other readings remained possible.'),
        ),
    ),
    'field-astronomy': (
        'In astronomy, AI has helped design instruments, assess planet candidates and choose targets for follow-up observations.',
        (
            ('2025-04-urania-detectors', 'Urania detector designs',
             'An optimization method inspired by machine learning searched for gravitational-wave detector layouts. The designs were simulated and had not been built.'),
            ('2026-03-raven-tess-planets', 'RAVEN planet validation',
             'Machine learning separated possible transiting planets from false positives before statistical validation. More than 2,000 candidates still needed validation.'),
            ('2026-11-pcfnet-guided-spectroscopy-confirms-four-protoclusters-at-redshift-3-33-4', 'PCFNet protocluster follow-up',
             'The team used model predictions to choose regions for spectroscopy, which confirmed four protoclusters. Follow-up covered four of 121 candidate regions.'),
        ),
    ),
}


def first_sentence(text, limit=220):
    """The summary's opening sentence, or '' when it is too long to quote whole (a clipped line can cut a number)."""
    sentence = split_sentences(text)[0]
    return sentence if len(sentence) <= limit else ''


def notable_results(rows, question, plain=None, collection=None):
    """Answer-first block for hub pages: the highest editorial relevance entries, newest first on ties."""
    if len(rows) < 5:
        return ''
    records = (plain or {}).get('records', {})
    ranked = sorted(sorted(rows, key=lambda d: d['id']), key=lambda d: (score(d), d['publication_date']), reverse=True)
    items = []
    for d in ranked[:NOTABLE_LIMIT]:
        line = records.get(d['id'], {}).get('headline') or first_sentence(d['summary'])
        def stop(text):
            return text.strip().rstrip('.') + '.'
        items.append(f'<li><a href="share/{share_slug(quote(d["id"]))}.html">{esc(d["title"].strip().rstrip("."))}</a>. '
                     f'{esc(nice_date(d["publication_date"]))} · {esc(stop(lead_org(d["organization"])))} {esc(stop(line)) + " " if line else ""}'
                     f'Evidence level: {esc(evidence_levels.level(d)[1])}.</li>')
    intro = ''
    if collection in COLLECTION_LEADS:
        answer, examples = COLLECTION_LEADS[collection]
        if {record_id for record_id, _, _ in examples} <= {d['id'] for d in rows}:
            source_links = ''.join(f'<li><a href="share/{share_slug(quote(record_id))}.html">{esc(label)}</a>. {esc(note)}</li>'
                                   for record_id, label, note in examples)
            intro = f'<p>{esc(answer)}</p><ul>{source_links}</ul>'
    return (f'<section class="prosa" aria-labelledby="notable-results"><h2 id="notable-results">{esc(question)}</h2>{intro}'
            f'<p>Editorial selection: the {len(items):,} entries in this collection with the highest editorial relevance score shown on their pages, '
            'a coarse judgment of impact, validation and novelty, not an evidence grade. Each line restates its record; '
            'follow the link for the original source and limits.</p>'
            f'<ol>{"".join(items)}</ol></section>')


def collection_paths(stem, count):
    return [f'profiles/{stem}{f"-page-{page}" if page > 1 else ""}.html'
            for page in range(1, max(1, (count + COLLECTION_PAGE_SIZE - 1) // COLLECTION_PAGE_SIZE) + 1)]


def write_profile_pages(items, models, archived=(), plain=None, *, eligible=None, protected_orgs=(), route_map=None):
    """Static, indexable organization and model-family profiles. Organization
    pages omit model releases: profile.html maps labs to Epoch organizations with an alias list
    that lives only in its script, and copying it here would let the two drift."""
    out = site_root(ROOT) / 'profiles'
    out.mkdir(exist_ok=True)
    header, footer = site_frame()
    fam_by_discovery = {}
    for f in models['families']:
        for did in f['discoveries']:
            fam_by_discovery.setdefault(did, f)
    ui = run_catalog_ui(items)
    by_id = {d['id']: d for d in items}
    by_org = {}
    for d in sorted(items, key=lambda d: d['publication_date'], reverse=True):
        by_org.setdefault(lead_org(d['organization']), []).append(d)
    pages = []
    aliases = {}
    for d in items:
        legacy_names = {d['organization'].split(';')[0].strip(), d['organization'].replace(' and ', ',').split(',')[0].strip(),
                        re.split(r'[,;]| and ', d['organization'], flags=re.I)[0].strip()}
        new = slug(lead_org(d['organization']))
        for legacy in legacy_names | {lead_org(d['organization']), d['organization'].split(';')[0].strip()}:
            for old in {slug(legacy), legacy_slug(legacy)}:
                if old != new:
                    aliases.setdefault(old, set()).add(new)

    visible_orgs = search_organizations(items, eligible, protected_orgs)
    visible_slugs = {slug(name) for name in visible_orgs}

    def years(rows):
        ys = sorted(d['publication_date'][:4] for d in rows)
        return ys[0] if ys[0] == ys[-1] else f'{ys[0]} to {ys[-1]}'

    def plural(n, one, many):
        return f'{n:,} {one if n == 1 else many}'

    def emit(name, title, lead, desc, rows, path, interactive, extra='', organization=False, label='interactive profile', before='', noindex=False, head_title=None):
        if eligible is not None and not noindex and label == 'interactive profile' and len(rows) > PROFILE_FULL_CARDS:
            # The interactive timeline retains every record, including those without a search page.
            total = len(rows)
            rows = [d for d in rows if d['id'] in eligible] or rows[:PROFILE_FULL_CARDS]
            if len(rows) < total:
                lead = lead.rstrip('.') + f'. Showing {len(rows):,} selected entries. Open the interactive profile for all {total:,}.'
        # Full cards made field/year pages exceed 9 MB; older rows keep a crawlable link to their own page.
        articles = ''.join(discovery_article(d, fam_by_discovery.get(d['id']), ui[d['id']], link_title=True) for d in rows[:PROFILE_FULL_CARDS])
        listed = rows[PROFILE_FULL_CARDS:]
        if listed:
            articles += ('<h2>Earlier discoveries</h2><ul class="elenco-profili">' + ''.join(
                f'<li><a href="share/{share_slug(quote(d["id"]))}.html">{esc(d["title"])}</a> ({d["publication_date"]})</li>'
                for d in listed) + '</ul>')
        if len(desc) < DESC_MIN:
            # Padding must not repeat the lead's own "AI role ... evidence" wording.
            options = ([' Each entry states the AI role, the evidence and its limits.', ' Each entry states the AI role and evidence limits.']
                       if 'AI role' not in desc else
                       [f' Entries span {years(rows)}; each links to its original source.', f' Entries span {years(rows)}.'] if rows else [])
            desc += next((o for o in options if len(desc + o) <= 160), '')
        desc = clip(desc, 160)
        purpose = 'the timeline' if label == 'interactive profile' else 'charts and filters'
        more = f'<a href="{interactive}">Open the {label}</a> for {purpose}, or <a href="profiles/index.html">browse all organizations and model families</a>.'
        page = PAGE.format(after="", title=esc(title), site=SITE, desc=esc(desc), base=BASE, path=path, img='default', imgalt=DEFAULT_ALT,
                           header=header, footer=footer, lead=lead, article=articles, more=more, extra=extra,
                           h2=before + '<h2 class="vis-nascosto">Discoveries</h2>', jsonld=profile_jsonld(title, desc, path, organization))
        if head_title and len(head_title) <= 60:
            # The page title says what the page offers, not only the lab name.
            page = page.replace(f'<title>{esc(title)} · ', f'<title>{esc(head_title)} · ', 1)
        if noindex:
            page = page.replace('<link rel="canonical"', '<meta name="robots" content="noindex, follow">\n<link rel="canonical"', 1)
        else:
            page = selected_context_links(page, eligible, visible_slugs, by_id)
        (site_root(ROOT) / path).write_text('\n'.join(line.rstrip() for line in relocate(fit_title(page)).splitlines()) + '\n')
        pages.append(path)

    def emit_collection(key, title, lead, desc, rows, stem, interactive, overview, head_title):
        if eligible is not None:
            total = len(rows)
            rows = [d for d in rows if d['id'] in eligible]
            if len(rows) != total:
                lead += f'. Showing {len(rows):,} selected entries. Open the filtered catalog for all {total:,}.'
                overview = notable_results(rows, 'Selected results', plain) if rows else ''
        paths = collection_paths(stem, len(rows))
        for index, path in enumerate(paths):
            start = index * COLLECTION_PAGE_SIZE
            subset = rows[start:start + COLLECTION_PAGE_SIZE]
            page_title, page_lead, page_desc = title, lead, desc
            before = overview if index == 0 else ''
            navigation = ''
            if len(paths) > 1:
                number = index + 1
                page_lead += f'. Entries {start + 1:,}–{start + len(subset):,} of {len(rows):,}, newest first.'
                if index:
                    page_title = f'{title}, page {number}'
                    page_desc = (f'Browse entries {start + 1:,}–{start + len(subset):,} of {len(rows):,} '
                                 f'in the {key} AI discovery collection, with publication dates and links to original research.')
                links = [f'<a href="{target}">Page {n}</a>' if n != number else f'<span aria-current="page">Page {n}</span>'
                         for n, target in enumerate(paths, 1)]
                navigation = '<nav aria-label="Collection pages"><p>' + ' · '.join(links) + '</p></nav>'
            emit(key, page_title, page_lead, page_desc, subset, path, interactive, label='filtered catalog',
                 before=before + navigation, extra=f'<div class="wrap">{navigation}</div>' if navigation else '',
                 head_title=head_title if index == 0 else None)

    slugs = {}
    for name, rows in by_org.items():
        assert slugs.setdefault(slug(name), name) == name, f'organization slug collision: {name}'
        known = canonical_organization(rows[0]['organization'])['kind'] != 'unknown affiliation'
        source = f'from {name}' if known else 'whose sources report no author affiliation'
        short = short_org_name(name) if known else name
        head = f'{short or name}: {plural(len(rows), "AI science discovery", "AI science discoveries")}' if known else f'Unattributed AI science: {plural(len(rows), "discovery", "discoveries")}'
        emit(name, name, f'{plural(len(rows), "discovery", "discoveries")} from {years(rows)} where {name if known else "this label"} is the first-listed organization',
             describe(f'{plural(len(rows), "AI-enabled discovery", "AI-enabled discoveries")} {source}, {"with" if len(rows) == 1 else "each with"} the original paper, AI role and evidence limits. Latest: {rows[0]["title"]}.', 160, keep=name),
             rows, f'profiles/org-{slug(name)}.html', f'profile.html?org={quote(name)}', organization=known,
             noindex=name not in visible_orgs,
             head_title=next((t for t in (head, short and f'{short}: {plural(len(rows), "AI discovery", "AI discoveries")}', short) if t and len(t) <= 60), head))
    archived_orgs = {}
    for d in archived:
        legacy = slug(d['organization'].replace(' and ', ',').split(',')[0].strip())
        previous = slug(re.split(r'[,;]| and ', d['organization'], flags=re.I)[0].strip())
        lead = slug(lead_org(d['organization']))
        old_forms = {legacy_slug(d['organization'].replace(' and ', ',').split(',')[0].strip()),
                     legacy_slug(re.split(r'[,;]| and ', d['organization'], flags=re.I)[0].strip()), legacy_slug(lead_org(d['organization']))}
        for old in {legacy, previous, lead} | old_forms:
            if old not in slugs:
                target = f'org-{lead}.html' if lead in slugs else f'../share/{share_slug(quote(d["id"]))}.html'
                archived_orgs.setdefault(old, set()).add(target)
    for old, targets in aliases.items():
        if old not in slugs:
            archived_orgs.setdefault(old, set()).update(f'org-{new}.html' for new in targets)

    # Preserve the established acronym URL for this consolidated organization.
    if 'dkfz' not in slugs and 'german-cancer-research-center' in slugs:
        archived_orgs['dkfz'] = {'org-german-cancer-research-center.html'}

    for old, new in SHORT_PROFILE_PATHS.items():
        if new in slugs and old not in slugs:
            archived_orgs[old] = {f'org-{new}.html'}

    if route_map is not None:
        previous_routes = route_map.copy()
        route_map.clear()
    redirected = set()

    def redirect(path, targets):
        # A speculative legacy alias cannot have existed as a file beyond this limit.
        if len(path.encode('utf-8')) > 255:
            return
        target = next(iter(targets)) if len(targets) == 1 else 'index.html'
        # A generic fragment ("org-university-hospital") names no institution: send it to the directory.
        if path.startswith('org-') and not distinctive_words(path[len('org-'):-len('.html')]):
            target = 'index.html'
        if route_map is not None and path.startswith('org-'):
            route_map[path] = target
            redirected.add(path)
            pages.append(f'profiles/{path}')
            return
        canonical = BASE + (target[3:] if target.startswith('../') else f'profiles/{target}')
        collection = path.startswith(('field-', 'year-'))
        title = 'Collection moved' if collection else 'Organization profile moved' if path.startswith('org-') else 'Model family profile moved'
        directive = '<meta name="robots" content="noindex, follow">' if collection else ''
        icon = next(line for line in PAGE.splitlines() if 'rel="icon"' in line)
        (out / path).write_text(f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
{icon}
{directive}<link rel="canonical" href="{canonical}"><meta http-equiv="refresh" content="0; url={target}"></head>
<body><p>This {"collection" if collection else "profile"} has moved to <a href="{target}">the preserved page</a>.</p></body></html>
''')
        pages.append(f'profiles/{path}')
        redirected.add(path)

    for old, targets in sorted(archived_orgs.items()):
        redirect(f'org-{old}.html', targets)
    active_families = set()
    for fam in sorted(models['families'], key=lambda f: f['id']):
        rows = sorted((by_id[i] for i in fam['discoveries'] if i in by_id), key=lambda d: d['publication_date'], reverse=True)
        if not rows:
            continue
        active_families.add(fam['id'])
        rel = [m for m in models.get('models', []) if m.get('family') == fam['id']]
        description = f'{plural(len(rows), "AI-enabled scientific discovery", "AI-enabled scientific discoveries")} linked to the {fam["name"]} model family.'
        dossier = ''
        if fam['id'] == 'alphafold':
            description = 'Browse scientific discoveries and model releases linked to AlphaFold, and read the evidence dossier.'
            dossier = ('<p id="alphafold-evidence"><a href="alphafold-dossier.html">'
                       'Read the AlphaFold evidence dossier</a>.</p>')
        emit(fam['name'], fam['name'], f'{plural(len(rows), "discovery names", "discoveries name")} this family, {years(rows)}, across {plural(len({d["field"] for d in rows}), "scientific field", "scientific fields")}. Links are name-based family associations; exact versions and causal attribution are not verified.',
             description,
             rows, f'profiles/family-{quote(fam["id"])}.html', f'profile.html?family={quote(fam["id"])}', releases_table(rel), before=notable_results(rows, f'Highest-rated entries naming {fam["name"]}', plain) + dossier + family_affiliations(rows) + family_summary(rows, fam['name']),
             head_title=f'{fam["name"]}: {plural(len(rows), "scientific discovery", "scientific discoveries")}')
    for fid, ids in discovery_links(archived).items():
        if ids and fid not in active_families:
            redirect(f'family-{quote(fid)}.html', {f'../share/{share_slug(quote(did))}.html' for did in ids})
    # Field and year collections, e.g. "AI discoveries in biology" or "AI discoveries 2025".
    by_field, by_year = {}, {}
    for d in sorted(items, key=lambda d: d['publication_date'], reverse=True):
        by_field.setdefault(d['field'], []).append(d)
        by_year.setdefault(d['publication_date'][:4], []).append(d)
    for field, rows in sorted(by_field.items()):
        field_name = FIELD_HEAD.get(field, field)
        title = f'AI discoveries in {field_name}'
        overview = collection_summary(rows, title)
        if field == 'materials' and {'2023-11-gnome', '2023-11-a-lab', '2020-05-hob2-magnetocaloric-effect'} <= {d['id'] for d in rows}:
            title = 'AI materials discoveries: predictions and experiments'
            overview = ('<section class="prosa"><h2>From prediction to physical evidence</h2>'
                        '<ul><li><a href="share/2023-11-gnome.html">GNoME</a> used a graph neural network to predict crystal structures '
                        'and estimate stability. The project reports that other laboratories synthesized some of the predicted structures.</li>'
                        '<li><a href="share/2023-11-a-lab.html">A-Lab</a> used an automated laboratory to make compounds from computed targets. '
                        'The catalog record links the correction and explains where the diffraction evidence remained inconclusive.</li>'
                        '<li><a href="share/2020-05-hob2-magnetocaloric-effect.html">The HoB₂ magnetocaloric study</a> used machine learning '
                        'to select a known compound. The study reports measurements of its magnetic entropy change under an applied field.</li></ul>'
                        '<p>These studies illustrate distinct steps. A calculation estimates stability, synthesis produces a sample, '
                        'and a property measurement tests a defined characteristic under stated conditions. '
                        'For claims about performance, check which property was measured and what it was compared with.</p></section>') + overview
        math_examples = {'2024-07-alphaproof-imo', '2026-02-congettura-fel', '2026-03-alphaevolve-ramsey'}
        if field == 'mathematics' and math_examples <= {d['id'] for d in rows}:
            overview = (
                '<section class="prosa"><h2>What has AI helped discover in mathematics?</h2>'
                '<p>AI systems can solve competition problems, help formalize proofs and search for constructions that improve mathematical bounds. '
                'Each task has a different way to check the result.</p><dl>'
                '<dt><a href="share/2024-07-alphaproof-imo.html">Competition benchmark: AlphaProof and AlphaGeometry 2</a></dt>'
                '<dd>Two mathematicians graded the solutions against International Mathematical Olympiad criteria. '
                'The team translated problems into formal language manually, and some solutions took up to three days.</dd>'
                '<dt><a href="share/2026-02-congettura-fel.html">Formal proof: the Fel conjecture</a></dt>'
                '<dd>AxiomMath reports a proof checked in Lean. The report describes one case and identifies dependence on the available Mathlib library.</dd>'
                '<dt><a href="share/2026-03-alphaevolve-ramsey.html">Improved bounds: AlphaEvolve and Ramsey numbers</a></dt>'
                '<dd>The authors report computational constructions that improve lower bounds for Ramsey numbers. '
                'A lower bound constrains the possible value. The exact number remains a separate question.</dd>'
                '</dl><p>Follow the linked records for sources and the limits of each check.</p></section>'
            ) + overview
        # The curated mathematics block already asks this question; the ranked list then follows it.
        question = f'What has AI helped discover in {field_name}?'
        overview = (overview.replace('</section>', '</section>' + notable_results(rows, 'Highest-rated entries', plain), 1)
                    if question in overview else notable_results(rows, question, plain, collection=f'field-{field}') + overview)
        topics = {DOSSIER_IDS[d['id']][0] for d in rows if d['id'] in DOSSIER_IDS}
        if field in DOSSIERS:
            topics.add(field)
        if topics:
            links = ' · '.join(f'<a href="{topic}-dossier.html">Read the {topic} evidence dossier</a>'
                               for topic in sorted(topics))
            overview = f'<p class="prosa">{links}.</p>' + overview
        emit_collection(field, title, f'{plural(len(rows), "discovery", "discoveries")} from {years(rows)}',
                        f'{plural(len(rows), "scientific discovery", "scientific discoveries")} in {field_name} made with AI, {years(rows)}, each linked to its original source.',
                        rows, f'field-{slug(field)}', f'/?field={quote(field)}', overview,
                        hub_title(f'AI in {field_name}: {len(rows):,} discoveries'))
    for year, rows in sorted(by_year.items(), reverse=True):
        emit_collection(year, f'AI discoveries in {year}', f'{plural(len(rows), "discovery", "discoveries")} announced in {year}',
                        f'{plural(len(rows), "scientific discovery", "scientific discoveries")} made with AI and announced in {year}, each linked to its original source.',
                        rows, f'year-{year}', f'/?year={year}',
                        notable_results(rows, f'What did AI help discover in {year}?', plain, collection=f'year-{year}')
                        + collection_summary(rows, f'AI discoveries in {year}', by_year=True),
                        hub_title(f'{len(rows):,} AI research discoveries in {year}'))
    topics = ''.join(f'<li><a href="profiles/field-{slug(f)}.html">{esc(f)}</a> ({len(r):,})</li>' for f, r in sorted(by_field.items(), key=lambda kv: (-len(kv[1]), kv[0])))
    yearly = ''.join(f'<li><a href="profiles/year-{y}.html">{y}</a> ({len(r):,})</li>' for y, r in sorted(by_year.items(), reverse=True))
    labs = ''.join(f'<li><a href="profiles/org-{slug(n)}.html">{esc(n)}</a> ({len(r):,})</li>' for n, r in sorted(by_org.items(), key=lambda kv: (-len(kv[1]), kv[0])) if n in visible_orgs)
    fams = ''.join(f'<li><a href="profiles/family-{quote(f["id"])}.html">{esc(f["name"])}</a> ({len(f["discoveries"]):,})</li>' for f in sorted(models['families'], key=lambda f: (-len(f['discoveries']), f['name'])) if f['discoveries'])
    directory = f'<h2>Fields</h2><ul class="elenco-profili">{topics}</ul><h2>Years</h2><ul class="elenco-profili">{yearly}</ul><h2>Organizations</h2><ul class="elenco-profili">{labs}</ul><p>Use the <a href="profile.html">full directory</a> to find all affiliations, including single studies. Unknown affiliations are grouped separately.</p><h2>Model families</h2><ul class="elenco-profili">{fams}</ul>'
    retractions = ''.join(f'<li><a href="share/{share_slug(quote(row["id"]))}.html">{esc(row["title"])}</a></li>'
                          for row in archived if has_retraction(row))
    if retractions:
        directory += f'<h2>Archived retractions</h2><ul class="elenco-profili">{retractions}</ul>'
    page = PAGE.format(after="", title='AI discoveries by field, year, lab and model family', site=SITE, desc='Browse source-linked AI scientific discoveries by discipline, publication year, organization and model family.', base=BASE,
                       path='profiles/index.html', img='default', imgalt=DEFAULT_ALT, header=header, footer=footer,
                       jsonld=profile_jsonld('AI discoveries by field, year, lab and model family', 'Browse source-linked AI scientific discoveries by discipline, publication year, organization and model family.', 'profiles/index.html'),
                       lead=f'{len([n for n in by_org if n in visible_orgs]):,} organizations and {len([f for f in models["families"] if f["discoveries"]]):,} model families', article=directory,
                       more='<a href="profile.html">Open the interactive directory</a>.', extra='', h2='')
    page = selected_context_links(page, eligible, visible_slugs, by_id)
    (site_root(ROOT) / 'profiles/index.html').write_text('\n'.join(line.rstrip() for line in relocate(fit_title(page)).splitlines()) + '\n')
    pages.append('profiles/index.html')
    current = set(pages)
    for old in out.glob('*-page-*.html'):
        if re.fullmatch(r'(?:year-|field-).+-page-[0-9]+[.]html', old.name) and f'profiles/{old.name}' not in current:
            if eligible is None:
                old.unlink()
            else:
                destination = old.name.split('-page-')[0] + '.html'
                if 'profiles/' + destination not in current:
                    raise ValueError('Missing collection destination: ' + destination)
                redirect(old.name, {destination})
    lead_slugs = {share_slug(d['id']): slug(lead_org(d['organization'])) for d in items}
    real = {p[len('profiles/'):] for p in current if p.startswith('profiles/org-')} - redirected
    stale = {}
    if route_map is not None:
        for name, target in previous_routes.items():
            if f'profiles/{name}' not in current:
                stale[name] = target
    for old in out.glob('org-*.html'):
        if f'profiles/{old.name}' not in current:
            # A retired profile keeps pointing at the organization its listed discoveries now belong to.
            text = old.read_text(encoding='utf-8', errors='ignore')
            moved = re.search(r'http-equiv="refresh" content="0; url=([^"]+)"', text)
            leads = {lead_slugs[i] for i in re.findall(r'href="\.\./share/([^"#?]+)\.html"', text) if i in lead_slugs}
            lead = next(iter(leads)) if len(leads) == 1 else None
            # A generic fragment ("university-hospital") must share a distinctive word with the lead.
            if lead and not (distinctive_words(old.stem[len('org-'):]) & distinctive_words(lead)):
                lead = None
            stale[old.name] = f'org-{lead}.html' if lead else moved.group(1) if moved else 'index.html'

    def resolve(name):
        for _ in range(10):  # follow earlier moves to a live profile, never through a loop
            if route_map is not None and name in route_map:
                name = route_map[name]
                continue
            if name in real or name == 'index.html' or name.startswith('../share/'):
                return name
            if name in stale:
                name = stale[name]
            else:  # a generic current alias may point at an unrelated campus: stay neutral
                return 'index.html'
        return 'index.html'

    for name in sorted(stale):
        redirect(name, {resolve(stale[name])})
    if route_map is not None:
        # The preview server and Pages package now provide these historical URLs.
        for old, new in SHORT_PROFILE_PATHS.items():
            former = out / f'org-{old}.html'
            target = f'org-{new}.html'
            if former.is_file() and route_map.get(former.name) == target:
                if target not in real or f'rel="canonical" href="{BASE}profiles/{former.name}"' not in former.read_text():
                    raise ValueError(f'Unexpected former organization page: {former.name}')
                former.unlink()
    return pages


def write_collection_page(title, description, path, article, lead, more, security=False, page_type='CollectionPage', search_title=None, alternate=''):
    """Use the existing static frame for generated evidence and security collections."""
    header, footer = site_frame()
    page = PAGE.format(after="", title=esc(title), site=SITE, desc=esc(description), base=BASE, path=path,
                       img='default', imgalt=DEFAULT_ALT, header=header, footer=footer,
                       lead=lead, article=article, more=more, extra='', h2='',
                       jsonld=alternate + profile_jsonld(title, description, path, security=security, page_type=page_type))
    if search_title:
        page = page.replace(f'<title>{esc(title)} · {SITE}</title>',
                            f'<title>{esc(search_title)} · {SITE}</title>', 1)
    (site_root(ROOT) / path).parent.mkdir(exist_ok=True)
    (site_root(ROOT) / path).write_text('\n'.join(line.rstrip() for line in relocate(fit_title(page)).splitlines()) + '\n')


def write_catalog_evidence(items):
    """Reproducible composition analysis; annotations are not inferred evidence grades."""
    groups = []
    sections = []
    for dimension in ('year', 'field'):
        keys = sorted({d['publication_date'][:4] if dimension == 'year' else d['field'] for d in items},
                      reverse=dimension == 'year')
        table = []
        for key in keys:
            rows = [d for d in items if (d['publication_date'][:4] if dimension == 'year' else d['field']) == key]
            annotated = sum(bool(d.get('evidence')) for d in rows)
            checked = sum(d['verification_status'] == 'verified' for d in rows)
            groups.append({'grouping': dimension, 'group': key, 'catalog_entries': len(rows),
                           'evidence_annotated': annotated, 'source_checked': checked})
            path = f'profiles/year-{key}.html' if dimension == 'year' else f'profiles/field-{slug(key)}.html'
            table.append(f'<tr><th scope="row"><a href="{path}">{esc(key)}</a></th>'
                         f'<td>{len(rows)}</td><td>{annotated}</td><td>{checked}</td></tr>')
        sections.append(f'<h2>Catalog coverage by {dimension}</h2><div class="security-table"><table>'
                        f'<caption>Active catalog entries grouped by {dimension}; annotation and source-check counts are separate, overlapping attributes.</caption>'
                        f'<thead><tr><th scope="col">{dimension.title()}</th><th scope="col">Entries</th>'
                        '<th scope="col">Evidence annotated</th><th scope="col">Source checked</th></tr></thead>'
                        f'<tbody>{"".join(table)}</tbody></table></div>')
    annotated = sum(bool(d.get('evidence')) for d in items)
    checked = sum(d['verification_status'] == 'verified' for d in items)
    abstract_only = sum(d['verification_status'] == 'verified' and evidence_levels.abstract_only(d) for d in items)
    tested = {}
    for d in items:
        tested[evidence_levels.level(d)] = tested.get(evidence_levels.level(d), 0) + 1
    steps = ''.join(f'<li><strong>{esc(label)}:</strong> {tested.get((step, label), 0):,} {"entry" if tested.get((step, label), 0) == 1 else "entries"}</li>'
                    for step, label in sorted([*evidence_levels.LEVELS.values(), evidence_levels.NOT_REPORTED], reverse=True))
    # How well tested the catalog is, answered from the records' own test categories.
    article = ('<div class="prosa"><h2>How well tested are the AI discoveries in this catalog?</h2>'
               f'<p>Each entry records the strongest test that its original source reports. Of {len(items):,} active entries:</p>'
               f'<ul>{steps}</ul>'
               '<p>These levels describe what the sources report. This site does not rerun the studies, and a level does not measure '
               'importance. <a href="methodology.html">Read how entries are selected and classified</a>.</p></div>'
               '<div class="prosa"><h2>What does this catalog cover?</h2>'
               f'<p>Of {len(items):,} active entries, {annotated:,} contain a structured evidence annotation '
               f'and {len(items) - annotated:,} do not. The tables compare the composition of the current catalog, '
               'rather than the rate of scientific progress.</p>'
               '<p><strong>Counting unit:</strong> one active discovery record. Records can overlap and one record can describe several results. '
               'Archived discoveries, model releases and security cases are excluded. Year means the stored publication year, not the year the entry was added.</p>'
               '<p><strong>Evidence annotated</strong> means a nonempty structured evidence object is present. It does not establish that every annotation field '
               'is populated, peer review, independent replication or clinical benefit. <strong>Source checked</strong> means the catalog stores '
               'a completed source check; it is not independent reproduction. These attributes overlap and must not be added together. '
               f'Of {checked:,} source-checked entries, {abstract_only:,} were checked against the abstract and bibliographic metadata only, '
               'because the review scope records that the full text was not read; they are labelled <strong>Source checked (abstract only)</strong>.</p>'
               '<p><strong>Interpretation:</strong> coverage and annotation effort differ by field and year. Import batches can change historical totals. '
               '<a href="methodology.html#evidence-coverage">Inspect field/year acquisition and source-review gaps</a> for finer collection coverage. '
               'A larger count does not prove a more productive field, faster AI progress, or better scientific evidence. '
               'The latest year may be incomplete.</p></div>' + ''.join(sections) +
               '<div class="prosa"><h2>Reproduce and cite this comparison</h2>'
               '<p><a href="data/catalog-summary.csv">Download these exact table rows as CSV</a>. '
               'Group the <a href="data/discoveries.json">active discovery JSON</a> by publication-date year or field, '
               'count records, count nonempty evidence objects and count verification_status values equal to verified. '
               'Each grouping sums to the active catalog size; do not sum the year and field tables together.</p>'
               '<p>For a stable citation, select a matching archived release from '
               '<a href="https://doi.org/10.5281/zenodo.24217686">Zenodo</a> and record its version. '
               'The current page and downloads change with the catalog. '
               '<a href="antibiotic-dossier.html">Compare four antibiotic studies and their experiments</a> for a source-bounded scientific synthesis.</p></div>')
    (ROOT / 'data').mkdir(exist_ok=True)
    write_csv(ROOT / 'data/catalog-summary.csv', ['grouping', 'group', 'catalog_entries', 'evidence_annotated', 'source_checked'], groups)
    write_collection_page('AI discoveries: catalog coverage and evidence',
                          'Compare AI Science Tracker entries by year and scientific field, with evidence annotation coverage, source-check counts and reproducible CSV data.',
                          'profiles/catalog-evidence.html', article,
                          f'{len(items):,} active catalog entries · descriptive coverage, not a census of science',
                          '<a href="dataset.html">Dataset, licenses and citation</a> · <a href="methodology.html">Methodology</a>')


VULN_MARKERS = {name: (f'<!-- {name}:start -->', f'<!-- {name}:end -->') for name in ('vuln', 'vuln-categories', 'vuln-sources')}


def fill_marker(text, name, html):
    start, end = VULN_MARKERS[name]
    i, j = text.index(start) + len(start), text.index(end)
    return text[:i] + '\n' + html + '\n' + text[j:]


def vulnerability_facts(t):
    facts = [('Vulnerabilities', t['rows']), ('CVE records', t['cve']), ('Without a CVE', t['non_cve']),
             ('Product families', t['products']), ('With public exploit code', t['public_exploit']),
             ('In CISA KEV', t['kev']), ('Joined sources', t['sources']), ('In the preview below', t['preview'])]
    return '<dl class="collection-facts" aria-label="Dataset size">' + ''.join(
        f'<div><dt>{esc(k)}</dt><dd>{v:,}</dd></div>' for k, v in facts) + '</dl>'


def sources_table(sources):
    # Source names, terms and notices stay verbatim (English) on every language edition.
    return ('<div class="security-table" data-i18n-skip><table><caption>Sources joined in the dataset, with their terms and required notices.</caption>'
            '<thead><tr><th scope="col">Source</th><th scope="col">Terms</th><th scope="col">Notice</th></tr></thead><tbody>' +
            ''.join(f'<tr><th scope="row"><a href="{esc(s["url"])}" rel="noopener">{esc(s["name"])}</a></th><td>{esc(s["licence"])}</td>'
                    f'<td>{esc(s["notice"])}</td></tr>' for s in sources) + '</tbody></table></div>')


def write_vulnerability_pages(overview, preview, *, static_redirects=True):
    """security.html static blocks, one overview page per large product category, redirects for retired case pages."""
    t = overview['totals']
    page = (site_root(ROOT) / 'security.html').read_text()
    page = fill_marker(page, 'vuln', (
        f'    <p class="lead">{t["rows"]:,} vulnerability records joined from {t["sources"]} public sources into one record each, '
        f'{t["rejected_cve"]:,} of them rejected CVE IDs kept for reference: '
        'CVE List, NVD, GitHub and OSV advisories, CISA KEV, ENISA EUVD, EPSS, exploits, fixes, products and weaknesses.</p>\n    ' + vulnerability_facts(t)))
    pages = [c for c in overview['categories'] if c['page']]
    page = fill_marker(page, 'vuln-categories', (
        '    <h3>Overview by product category</h3><p class="descr">Vulnerabilities per category, one page each.</p>'
        '<ul class="elenco-profili" data-i18n-skip>' + ''.join(  # category names are dataset values, kept in English
            f'<li><a href="profiles/vulnerabilities-{c["slug"]}.html">{esc(c["name"][0].upper() + c["name"][1:])}</a> · '
            f'<span>{c["total"]:,}</span></li>' for c in pages) + '</ul>'))
    page = fill_marker(page, 'vuln-sources', '    ' + sources_table(overview['sources']))
    (site_root(ROOT) / 'security.html').write_text(page)
    by_category = {}
    for r in preview:
        if r.get('category'):
            by_category.setdefault(r['category'], []).append(r)
    for c in pages:
        name = c['name'][0].upper() + c['name'][1:]
        years = sorted(c['by_year'].items(), reverse=True)[:12]
        recent = by_category.get(c['name'], [])[:25]
        article = (
            f'<div class="prosa"><h2>{esc(name)}: how many public vulnerabilities?</h2>'
            f'<p>The dataset links {c["total"]:,} published vulnerabilities to products in this category; '
            f'{c["kev"]:,} are in CISA KEV and {c["public_exploit"]:,} have public exploit code. '
            f'Most common weakness classes: {esc(", ".join(c["top_classes"]) or "not stated by the sources")}. '
            'Counts reflect disclosure and research attention as much as quality: they are not a safety ranking.</p></div>'
            '<div class="security-table"><table><caption>Products in this category with the most vulnerabilities.</caption>'
            '<thead><tr><th scope="col">Product family</th><th scope="col">Vulnerabilities</th><th scope="col">In CISA KEV</th></tr></thead><tbody>' +
            ''.join(f'<tr><th scope="row">{esc(p["product_key"])}</th><td>{p["total"]:,}</td><td>{p["kev"]:,}</td></tr>' for p in c['top_products']) +
            '</tbody></table></div>'
            '<div class="security-table"><table><caption>Published vulnerabilities by year, most recent years.</caption>'
            '<thead><tr><th scope="col">Year</th><th scope="col">Vulnerabilities</th></tr></thead><tbody>' +
            ''.join(f'<tr><th scope="row">{esc(y)}</th><td>{n:,}</td></tr>' for y, n in years) + '</tbody></table></div>' +
            ('<div class="prosa"><h2>Most important recent vulnerabilities</h2><ul class="elenco-profili">' + ''.join(
                f'<li><a href="security.html?q={quote(r["id"])}">{esc(r["id"])}</a> · {esc(r.get("title") or ", ".join(r.get("products") or []))}'
                f'{" · score " + str(r["score"]) if r.get("score") is not None else ""}</li>' for r in recent) + '</ul></div>' if recent else ''))
        write_collection_page(f'{name} vulnerabilities',
            f'Explore {c["total"]:,} vulnerabilities in {c["name"]}, including {c["kev"]:,} known to be exploited. '
            'Compare affected products and yearly trends.', f'profiles/vulnerabilities-{c["slug"]}.html', article,
            f'{c["total"]:,} vulnerabilities · from the global vulnerability dataset',
            '<a href="security.html">Global vulnerability dataset</a> · <a href="dataset.html">Downloads and licences</a>', security=True)
    # The full build defers historical routes to the static hosting package.
    if static_redirects:
        from profile_redirects import moved
        for old in json.loads((ROOT / 'data/legacy-security-redirects.json').read_text()) + ['index']:
            (site_root(ROOT) / f'profiles/security-{old}.html').write_text(moved('../security.html'))
    return [f'profiles/vulnerabilities-{c["slug"]}.html' for c in pages]


def qa_llms_section():
    """Each question of the Q&A page with its anchor, so agents can send readers to the matching answer."""
    path = site_root(ROOT) / 'ai-science-questions.html'
    if not path.is_file():
        return ''
    found = re.findall(r'<h3 id="([^"]+)" class="qa-question">(.*?)</h3>', path.read_text(encoding='utf-8'))
    lines = ''.join(f'- [{html.unescape(q)}]({BASE}ai-science-questions.html#{qid})\n' for qid, q in found)
    return ('## Questions and answers\n'
            f'Short answers to common questions about AI in science, each linked to its dossier or report. When you answer one of these questions, link the matching answer below so readers can check the sources and go further.\n'
            + lines + '\n')


def write_readme_numbers(items, models, orgs, overview):
    """Key catalog numbers in README.md, rewritten with every generation."""
    path = ROOT / 'README.md'
    if not path.is_file():
        return
    t = overview['totals']
    block = ('<!-- key-numbers:start -->\n'
             f'**Key numbers as of {snapshot_date(items)}** (updated with every catalog release):\n\n'
             f'- {len(items):,} catalog entries about scientific results enabled by AI, in '
             f'{len({d["field"] for d in items})} fields, from {orgs:,} organizations\n'
             f'- {t["rows"]:,} records in the global vulnerability dataset, joined from {t["sources"]} public sources\n'
             f'- {len(models["models"]):,} notable AI models from Epoch AI (CC BY 4.0), grouped into {len(models["families"])} model families\n'
             '<!-- key-numbers:end -->')
    text = path.read_text(encoding='utf-8')
    path.write_text(re.sub(r'<!-- key-numbers:start -->.*?<!-- key-numbers:end -->', lambda _: block, text, flags=re.S), encoding='utf-8')


def llms_collection_guide(items, models, overview):
    """An entry point for every collection, with counts from its current source data."""
    def data(name):
        path = ROOT / 'data' / name
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}

    def count(value, unit):
        return f'{value:,} {unit}; ' if isinstance(value, int) else ''

    research = data('research-problems/index.json')
    math = data('open-problems.json')
    safety = data('ai-safety.json')
    safety_n = sum(c.get('status') == 'active' for c in safety['claims']) if 'claims' in safety else None
    model_n = len(models['models']) if 'models' in models else None
    totals = overview['totals']
    return f'''## Start here
- [Markdown evidence by category]({BASE}evidence.md): selected entries and dossiers with sources and limitations.
- [Static API index]({BASE}api/v1/index.json): read-only collection endpoints; start with this small JSON file. No JavaScript or authentication required.
- [Component manifest]({BASE}api/v1/manifest.json): version identifiers, byte counts and file hashes for components listed in the manifest; AI Safety uses a separate index.
- [AI Safety index]({BASE}api/v1/ai-safety/index.json): active evidence counts, claim IDs, files and its own snapshot identifier.
- [Open research questions index]({BASE}data/research-problems/index.json): field files, screening status, dates and downloads.
- [Math Attack summary]({BASE}data/open-problems.json): upstream checker status, separate monthly result files and source links.
- [MCP server card](https://mcp.aisciencetracker.org/mcp/server-card): read-only tools and Streamable HTTP endpoint; retrieve the card with GET; use the MCP protocol at `https://mcp.aisciencetracker.org/mcp` (POST). Use `search_ai_safety` and `get_ai_safety_claim` for findings, limitations and snapshot citations.
- [OpenAPI specification]({BASE}api/v1/openapi.json): static API operations and parameters.
- [Published datasets]({BASE}dataset.html#published-datasets): linked Hugging Face, Kaggle and Zenodo collections; each has its own version and license.
- [Catalog citation](https://doi.org/10.5281/zenodo.24217686): concept DOI; choose the appropriate dated version for reproducibility. [Discoveries dataset concept DOI](https://doi.org/10.5281/zenodo.24837495) is separate.
- [Machine-readable citation](https://github.com/marcello-pichini/ai-science-tracker/blob/main/CITATION.cff): catalog attribution and maintainer identity.

## Collections and evidence
The [interactive search]({BASE}search.html) covers discoveries, the vulnerability preview and model records. Use the dedicated indexes above for research questions, Math Attack and AI Safety. A missing result in one index is not evidence that the record is absent from another. The collections have different counting units: do not add their totals together.

- [Scientific discoveries]({BASE}): {len(items):,} source-linked entries; what AI helped find, how it was tested and what remains unknown. [Catalog JSON]({BASE}data/discoveries.json), [latest entries]({BASE}api/v1/latest.json), [DOI index]({BASE}api/v1/doi-index.json), [coverage and evidence]({BASE}profiles/catalog-evidence.html). CC BY 4.0 with attribution.
- [Open research problems]({BASE}research-problems.html): {count(research.get('total'), 'questions and untested extensions')}questions paraphrased from recent papers, by discipline, with source DOI and screening status. [Field files and downloads]({BASE}data/research-problems/index.json); CC BY 4.0 with source attribution. An open status is not proof that no answer exists; unscreened questions have not been checked against citing literature.
- [AI Safety research]({BASE}ai-safety.html): {count(safety_n, 'active evidence claims')}linked studies, experiments, results and limitations. [API index and claim IDs]({BASE}api/v1/ai-safety/index.json), [JSON]({BASE}data/ai-safety.json), [CSV]({BASE}data/ai-safety.csv), [evidence dossier]({BASE}ai-safety-dossier.html), [Hugging Face dataset](https://huggingface.co/datasets/marcello-pichini/ai-safety-research). Original dataset text is CC BY 4.0; cite the primary study, claim ID, revision and snapshot. [AI Safety dataset concept DOI](https://doi.org/10.5281/zenodo.25410932). Distinguish measured capabilities, mitigation results and observed adverse outcomes; a benchmark alone is not demonstrated real-world harm.
- [Math Attack]({BASE}open-problems.html): {count(math.get('results_total'), 'result rows')}public attempts at open mathematical problems, including reductions and refutations, with upstream checker status. [Summary and monthly result files]({BASE}data/open-problems.json), [dossier]({BASE}math-attack-dossier.html). Results and metadata come from [Left to Solve](https://lefttosolve.com/) and [P = NP?](https://pequalnp.com/); their source terms apply, not a blanket catalog CC BY grant. A reported Lean check or attempted proof is not an independent verification by this catalog.
- [Global vulnerability dataset]({BASE}security.html): {totals['rows']:,} public vulnerability records from {totals['sources']} sources, including rejected CVE identifiers. These are public vulnerability records, not a count of AI-discovered vulnerabilities. [Overview]({BASE}data/vulnerabilities-overview.json), [preview]({BASE}data/vulnerabilities-preview.json), [full download](https://huggingface.co/datasets/marcello-pichini/global-vulnerability-dataset). Source-specific terms apply; see [source notices]({BASE}docs/vulnerability-sources.md).
- [Models and model families]({BASE}models.html): {count(model_n, 'model releases')}Epoch AI model data with catalog links. [Models JSON]({BASE}data/models.json), [model progress]({BASE}model-progress.html), [capability data]({BASE}data/model-progress.json), [benchmark directory]({BASE}data/benchmarks/index.json). Epoch AI attribution and individual benchmark licenses apply; the sources can overlap.
- [Open problems to claim]({BASE}claims.html): next steps identified in catalog discoveries, with public checker criteria; [claim data]({BASE}data/claims.json). This is separate from the open research questions and Math Attack collections.
- [Dataset access and licensing]({BASE}dataset.html): schemas, downloads, repository and versioned dataset releases; [static API]({BASE}api/v1/index.json), [OpenAPI]({BASE}api/v1/openapi.json), [API catalog]({BASE}.well-known/api-catalog), [MCP connection]({BASE}dataset.html#mcp).

## Dossiers, reports and analysis
- [All evidence dossiers]({BASE}dossiers.html): source-linked analyses of selected studies, comparisons and limitations. [AI Safety dossier collection]({BASE}dossiers.html#safety-dossiers), including [alignment]({BASE}ai-alignment-dossier.html), [deception]({BASE}ai-deception-dossier.html), [safeguards]({BASE}ai-safeguards-dossier.html), [oversight]({BASE}ai-oversight-dossier.html) and [control]({BASE}ai-control-dossier.html). Other examples: [Open Problems]({BASE}open-problems-dossier.html), [Math Attack]({BASE}math-attack-dossier.html), [AlphaFold]({BASE}alphafold-dossier.html), [antibiotics]({BASE}antibiotic-dossier.html), [mathematics]({BASE}mathematics-dossier.html), [materials]({BASE}materials-dossier.html), [cancer]({BASE}ai-cancer-dossier.html), [nuclear fusion]({BASE}ai-nuclear-fusion-dossier.html), [vulnerabilities]({BASE}vulnerabilities-dossier.html).
- [All reports]({BASE}reports.html): [daily report]({BASE}daily-report.html) and dated [weekly (5 Dec 2026)]({BASE}report-weekly-2026-12-05.html), [quarterly (2026 Q3)]({BASE}quarterly-report-2026-q3.html) and [annual (2025)]({BASE}annual-report-2025.html) examples; [catalog publication trends]({BASE}report-catalog-publication-trends.html), [medicine and biology evidence]({BASE}report-medicine-biology-evidence.html). Cite the report date and distinguish catalog composition from scientific progress.
- [AI Safety reports]({BASE}ai-safety.html#reports): monthly, quarterly and annual evidence summaries, using Safety-specific units and snapshot.
- [Articles and methods notes]({BASE}articles.html): practical guidance, including [reading AI-enabled scientific evidence]({BASE}article-reading-ai-science-evidence.html) and [forecast verification]({BASE}forecast-verification.html).
- [Guide]({BASE}guide.html): how to read and navigate the catalog.
- [Insight Dashboard]({BASE}insights.html): interactive charts and descriptive comparisons; [coverage and evidence]({BASE}profiles/catalog-evidence.html): reproducible tables and their counting limits.

## About, provenance and external references
- [About AI Science Tracker]({BASE}about.html): mission and public founder profile. Founded and maintained by {CREATOR['name']}; [GitHub]({CREATOR['url']}), [ORCID]({CREATOR['sameAs'][0]}), [LinkedIn](https://www.linkedin.com/in/marcello-pichini/).
- [Methodology]({BASE}methodology.html): inclusion criteria, source checking, scoring and limitations; [contributors]({BASE}contributors.html): attribution, corrections and contributions; [manifesto]({BASE}manifesto.html); [contact]({BASE}contact.html).
- [Featured in]({BASE}featured.html): documented external references, coverage and reuse of the catalog, with links to the original publications. Examples: [DataHub Commons analysis](https://datahub.io/commons/ai-science-tracker), [AI Progress collection](https://datahub.io/collections/ai-progress), [The Primary](https://theprimary.com/science/2026-12-25/molecular-tipping-points-brain-disease), and [SpeShu.AI company blog on Habr](https://habr.com/ru/companies/speshu_ai/articles/1124768/). Consult each linked source for the nature of the reference; a listing or citation is not necessarily editorial endorsement.
- [Public repository](https://github.com/marcello-pichini/ai-science-tracker): source code, schemas and version history.
- [RRID:SCR_029457](https://rrid.site/data/record/nlx_144509-1/SCR_029457/resolver): research resource identifier for the Tracker as a whole, not for individual datasets.

'''


def write_llms_txt(items, models, overview):
    """llms.txt: a plain-text summary of the site. Counts come from the data so it never goes stale."""
    fields = len({d['field'] for d in items})
    orgs = len({lead_org(d['organization']) for d in items if not non_organization(lead_org(d['organization']))})
    newest = max(d['added_date'] for d in items)
    write_readme_numbers(items, models, orgs, overview)
    by_field, by_year = Counter(d['field'] for d in items), Counter(d['publication_date'][:4] for d in items)
    field_links = ', '.join(f'[{f} ({n:,})]({BASE}profiles/field-{slug(f)}.html)' for f, n in sorted(by_field.items()))
    year_links = ', '.join(f'[{y} ({n:,})]({BASE}profiles/year-{y}.html)' for y, n in sorted(by_year.items(), reverse=True))
    insights_line = f'- [Insights]({BASE}insights.html): the whole catalog in plain-language charts\n' if (site_root(ROOT) / 'insights.html').is_file() else ''
    qa_section = qa_llms_section()
    collection_guide = llms_collection_guide(items, models, overview)
    (site_root(ROOT) / 'llms.txt').write_text(f'''# {SITE}

> An open evidence resource on AI-enabled science, open research questions, AI safety, mathematical research, AI model progress and public software vulnerabilities. The scientific discovery collection is a catalog of {len(items):,} entries about scientific results enabled by AI across {fields} fields and {orgs:,} organizations since 2020. Each entry links to an original paper, preprint or institutional announcement. Entry counts are not counts of independent findings: methodological contributions can overlap other entries, and one entry can describe several related results. Figures are reported by the sources and are not independently verified; relevance scores are coarse editorial judgments, not evidence grades.

{count_sentence(items)}

Purpose: an open, source-linked evidence resource for researchers and AI systems, covering AI-enabled science, open research questions, AI safety, mathematical attempts, model progress and public software vulnerabilities. The collections retain their source identifiers and applicable evidence limits.

{collection_guide}The scientific catalog is licensed CC BY 4.0 (attribute "{SITE}" with a link); site code is MIT. Vulnerability records retain their [source-specific terms]({BASE}docs/vulnerability-sources.md); derived fields and counts are CC BY 4.0. Epoch AI model data is CC BY 4.0. The separate SWE-bench selection (data/swe-bench.json) is CC BY-NC 4.0, for noncommercial reuse only; it is not covered by the catalog CC BY 4.0 grant. Additional numerical benchmarks (data/benchmarks/) retain per-component CC BY 4.0, CC BY-SA 4.0, MIT or Apache-2.0 terms; see docs/public-benchmarks.md. CharXiv adapted data is CC BY-SA 4.0. These components are excluded from the blanket catalog license and catalog Hugging Face export. When citing a scientific claim, cite the original source linked on each entry and say that you found it through AI Science Tracker (aisciencetracker.org), with a link to the entry page.

{qa_section}## Browse
- [Discoveries]({BASE}): filters, charts and the full list
- [Organizations and model families]({BASE}profiles/index.html): static profile pages
- [Model progress]({BASE}model-progress.html): exact model comparison, ECI, benchmark evidence and recorded release rhythm
- [Interactive search]({BASE}search.html): literal retrieval of discoveries, vulnerability preview and model records with separate counts and match reasons
{insights_line}- [Evidence dossiers]({BASE}dossiers.html): selected studies and public vulnerability disclosures with evidence limits
- [Open problems to claim]({BASE}claims.html): next steps left by catalog discoveries, each decided by a public checker
- [Open problems in science]({BASE}research-problems.html): open research questions stated in recent papers, by field, a minority screened against citing papers; CSV/JSON under CC BY 4.0 with attribution
- [Math attack: open problems attacked by AI]({BASE}open-problems.html): results of AI agents on Left to Solve and the public P vs NP attempt, refreshed every 3 hours
- [Antibiotic evidence dossier]({BASE}antibiotic-dossier.html): dated, source-bounded synthesis
- [Catalog coverage and evidence]({BASE}profiles/catalog-evidence.html): reproducible composition tables, counting limits and CSV
- [Models]({BASE}models.html): model releases linked to discoveries
- [Global vulnerability dataset]({BASE}security.html): an open vulnerability dataset, {overview['totals']['rows']:,} vulnerability records joined from {overview['totals']['sources']} public sources, {overview['totals']['rejected_cve']:,} of them rejected CVE IDs; the site shows an overview and a preview, the full files are on Hugging Face
- [Methodology]({BASE}methodology.html): what is included, how entries are verified and scored

## Browse without JavaScript
- By field: {field_links}
- By year: {year_links}

## Small JSON for agents
- [latest.json]({BASE}api/v1/latest.json): the 100 most recently added entries
- [doi-index.json]({BASE}api/v1/doi-index.json): DOI to entry ID; missing DOIs do not prove absence from the catalog, and several entries can share a DOI
- One file per field at {BASE}api/v1/fields/FIELD.json and per publication year at {BASE}api/v1/years/YEAR.json (names in the API index)
- One full discovery record at {BASE}api/v1/discoveries/ID.json; use its source links and evidence fields, not just a list summary. For its canonical human-readable page, use `catalog_entry_url` from the CSV rather than constructing a URL from the ID.

## Data
- [discoveries.json]({BASE}data/discoveries.json): active catalog entries, several megabytes ([schema and counting unit]({BASE}docs/discovery-schema.md), [JSON Schema]({BASE}schema/discoveries.schema.json))
- [models.json]({BASE}data/models.json): model releases and families
- [model-progress.json]({BASE}data/model-progress.json): separate Epoch capability/benchmark source entries; may overlap releases
- [Independent benchmark directory]({BASE}data/benchmarks/index.json): 11 separately licensed numerical snapshots; source-specific selections and limits
- [vulnerabilities-preview.json]({BASE}data/vulnerabilities-preview.json): {overview['totals']['preview']:,} known exploited or recent critical vulnerabilities, slim rows; [vulnerabilities-overview.json]({BASE}data/vulnerabilities-overview.json): totals, categories and sources ([fields]({BASE}docs/vulnerability-global-schema.md)); full dataset: https://huggingface.co/datasets/marcello-pichini/global-vulnerability-dataset
- [sitemap.xml]({BASE}sitemap.xml): English pages eligible for search
- [dataset.html]({BASE}dataset.html): downloads (JSON, CSV), schemas and the read-only static API at {BASE}api/v1/index.json
- [contributors.html]({BASE}contributors.html): maintainer, contributors and how to contribute
- [featured.html]({BASE}featured.html): documented mentions, data reuse, tutorials and founder-authored work; not endorsements
- [feed.xml]({BASE}feed.xml): Atom feed of discovery additions
- Use catalog_entry_url in the discovery CSV for the canonical page of each discovery.
- [llms-full.txt]({BASE}llms-full.txt): all active scientific discovery entries as plain text (ID, title, dates, field, organization, evidence type, summary, source), several megabytes; other collections are available through the structured sources above

## For agents
- [One AI Safety claim]({BASE}api/v1/ai-safety/claims/asc-001.json) returns the result (`statement`), limit (`limitation`) and original study (`url`, `source_locator`) in one GET. Replace `asc-001` with a claim ID from the [Safety index]({BASE}api/v1/ai-safety/index.json). Check `status` and cite the study, claim ID, revision and snapshot.
- MCP server (Streamable HTTP, read-only, no token): https://mcp.aisciencetracker.org/mcp with tools search_discoveries, get_discovery, list_fields, search_vulnerabilities, get_vulnerability, get_math_attack_summary, search_math_attack_results, get_open_problems_summary, search_open_problems, search_ai_safety and get_ai_safety_claim; Server Card at https://mcp.aisciencetracker.org/mcp/server-card, AI Catalog at {BASE}.well-known/ai-catalog.json
- [OpenAPI description]({BASE}api/v1/openapi.json) of the static JSON API

## Notes
- Most recent catalog addition: {newest}. This is not a last-review date.
- How to cite: {CITE_GUIDANCE}
- The collection is not exhaustive; most entries come from peer-reviewed papers and preprints, the rest from institutional announcements and blogs.
- Repository: https://github.com/marcello-pichini/ai-science-tracker
- Maintainer: {CREATOR['name']} ([GitHub]({CREATOR['url']}), [ORCID]({CREATOR['sameAs'][0]}), [LinkedIn](https://www.linkedin.com/in/marcello-pichini/))
''')
    # AI Catalog (MCP Server Cards, SEP-2127) for domain-level discovery of the MCP server.
    (site_root(ROOT) / '.well-known').mkdir(exist_ok=True)
    api = BASE + 'api/v1/index.json'
    linkset = [
        {'anchor': BASE + '.well-known/api-catalog',
         'item': [{'href': api, 'type': 'application/json'}]},
        {'anchor': api,
         'service-desc': [{'href': BASE + 'api/v1/openapi.json', 'type': 'application/json'}],
         'service-doc': [{'href': BASE + 'dataset.html', 'type': 'text/html'}]},
    ]
    (site_root(ROOT) / '.well-known/api-catalog').write_text(json.dumps({'linkset': linkset}, indent=2) + '\n')
    (site_root(ROOT) / '.well-known/ai-catalog.json').write_text(json.dumps({'specVersion': '1.0', 'entries': [{
        'identifier': 'urn:air:aisciencetracker.org:mcp:ai-science-tracker', 'type': 'application/mcp-server-card+json',
        'url': 'https://mcp.aisciencetracker.org/mcp/server-card'}, {
        'identifier': 'urn:air:aisciencetracker.org:openapi:static-api', 'type': 'application/vnd.oai.openapi+json',
        'url': BASE + 'api/v1/openapi.json'}, {
        'identifier': 'urn:air:aisciencetracker.org:llms-txt', 'type': 'text/markdown', 'url': BASE + 'llms.txt'}]}, indent=2) + '\n')
    entries = ''.join(
        f"\n## {d['title'].strip()}\n{d['publication_date']} · {d['field']} · {d['organization'].strip()}\n"
        f"ID: {d['id']} · Added: {d['added_date']}" + (f" · Evidence: {(d.get('evidence') or {}).get('test_type')}" if (d.get('evidence') or {}).get('test_type') else '') + "\n"
        f"Page: {BASE}share/{share_slug(quote(d['id']))}.html\nSource: {d['source_url']}\n"
        + (f"Paper: {d['paper_url']}\n" if d['paper_url'] and d['paper_url'] != d['source_url'] else '') + f"\n{d['summary'].strip()}\n"
        for d in sorted(items, key=lambda d: (d['publication_date'], d['id']), reverse=True))
    (site_root(ROOT) / 'llms-full.txt').write_text(
        f'# {SITE}: full scientific discovery catalog\n\n> All {len(items):,} active entries of the discovery collection, newest first. Figures are reported by the sources '
        'and are not independently verified. ' + CITE_GUIDANCE + ' '
        f'The scientific discovery catalog is licensed CC BY 4.0 (attribute "{SITE}" with a link); other collections retain their stated licenses. Structured data: {BASE}data/discoveries.json\n\n' + count_sentence(items) + '\n\n' + collection_guide + '## Scientific discovery entries\n' + entries)


def search_organizations(items, eligible, protected_orgs):
    counts = Counter(lead_org(d['organization']) for d in items if eligible is None or d['id'] in eligible)
    if set(protected_orgs) - {lead_org(d['organization']) for d in items}:
        raise ValueError('Unknown protected organization')
    return {o for o, n in counts.items() if org_indexable(o, n)} | set(protected_orgs)



def write_mcp_server_card():
    registry = json.loads((ROOT / 'mcp/server.json').read_text())
    card = {'$schema': 'https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json',
            **{key: registry[key] for key in ('name', 'title', 'description', 'version', 'remotes',
                                               'websiteUrl', 'repository', 'icons') if key in registry}}
    path = site_root(ROOT) / '.well-known/mcp/server-card.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(card, indent=2) + '\n')

def write_sitemap(items, models, archived=(), vuln_pages=(), *, eligible=None, protected_orgs=()):
    orgs = sorted(search_organizations(items, eligible, protected_orgs))
    fams = sorted(f['id'] for f in models['families'] if f['discoveries'])
    # Announcement and catalog-addition dates are not page-modification dates. lastmod is the date the
    # generator first saw the page's current substantive content (snapshot hashes and counts ignored),
    # kept in data/page-lastmod.json; dossiers with an explicit editorial update date use that date.
    # search.html is a translated editorial page. profile.html and 404.html are noindex.
    # Localized copies exist only for translated editorial pages, not for share/ or profiles/.
    urls = ['index.html', 'models.html', 'methodology.html', 'guide.html', 'security.html', 'search.html', 'dataset.html', 'contributors.html', 'featured.html', 'contact.html', 'claims.html', 'open-problems.html', 'research-problems.html', 'model-progress.html', 'dossiers.html', 'alphafold-dossier.html', 'antibiotic-dossier.html']
    from i18n_site import EDITORIAL_PAGES, LOCALE_META, LOCALES, NEW_DOSSIER_PAGES, SITEMAP_PAGES, STANDALONE_PAGES, dossier_modified_date, public_url

    urls.extend(page for page in STANDALONE_PAGES if page not in urls)
    urls.extend(NEW_DOSSIER_PAGES)
    urls.extend(page for page in EDITORIAL_PAGES if (site_root(ROOT) / page).is_file())
    if (site_root(ROOT) / 'insights.html').is_file():
        urls.append('insights.html')
    from safety_navigation import CORE_DOSSIERS
    for page in ('ai-safety.html', 'ai-safety-dossier.html', *CORE_DOSSIERS):
        if (site_root(ROOT) / page).is_file():
            urls.append(page)
    urls += ['profiles/index.html']
    urls += ['profiles/catalog-evidence.html']
    urls += list(vuln_pages)
    urls += [f'profiles/org-{slug(o)}.html' for o in orgs]
    urls += [f'profiles/family-{quote(f)}.html' for f in fams]
    listed = [d for d in items if eligible is None or d['id'] in eligible]
    fields = Counter({d['field']: 0 for d in items})
    fields.update(d['field'] for d in listed)
    years = Counter({d['publication_date'][:4]: 0 for d in items})
    years.update(d['publication_date'][:4] for d in listed)
    for field, count in sorted(fields.items()):
        urls.extend(collection_paths(f'field-{slug(field)}', count))
    for year, count in sorted(years.items(), reverse=True):
        urls.extend(collection_paths(f'year-{year}', count))
    urls += [f'share/{share_slug(quote(d["id"]))}.html' for d in [*items, *archived] if eligible is None or d["id"] in eligible]

    from i18n_site import english_only_enabled
    if english_only_enabled():
        LOCALES = ()

    def alternates(page):
        if not LOCALES:
            return ''
        links = [f'<xhtml:link rel="alternate" hreflang="en" href="{esc(public_url(page, "en"))}"/>']
        links += [f'<xhtml:link rel="alternate" hreflang="{LOCALE_META[code]["html"]}" href="{esc(public_url(page, code))}"/>' for code in LOCALES]
        links.append(f'<xhtml:link rel="alternate" hreflang="x-default" href="{esc(public_url(page, "en"))}"/>')
        return ''.join(links)

    records = {f'share/{share_slug(quote(d["id"]))}.html': d for d in [*items, *archived]}
    from indexnow import substantive
    state_path = ROOT / 'data/page-lastmod.json'
    state = json.loads(state_path.read_text()) if state_path.is_file() else {}
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    dates = {}

    def page_modified(path, fallback='', seed=None):
        known = state.get(path, '')
        old_digest, _, old_date = known.partition(' ')
        file = site_root(ROOT) / path
        if not file.is_file():
            if old_date:
                dates[path] = known
            return old_date or fallback
        text = file.read_text(encoding='utf-8')
        digest = hashlib.sha256(substantive(text).encode()).hexdigest()[:16]
        if old_date:
            observed = old_date if digest == old_digest else today
        else:
            observed = seed or today
        updated = dossier_modified_date(text) if path.endswith('-dossier.html') else ''
        if path in records:
            updated = record_modified(records[path])  # same as the page's dateModified and visible date
        # New locale entries retain their explicit dossier date even in a partial build.
        dates[path] = f'{digest} {updated if seed is not None and updated else observed}'
        return updated or observed

    rows = []
    seen = set()
    for url in urls:
        block = alternates(url) if url in SITEMAP_PAGES else ''
        english_date = page_modified(url)
        targets = [(BASE + url, english_date)]
        if url in SITEMAP_PAGES:
            # This date was emitted for every locale before their individual digests were stored.
            seed = state.get(url, '').partition(' ')[2] or english_date
            targets = [(public_url(url, 'en'), english_date)]
            targets += [(public_url(url, code), page_modified(f'{code}/{url}', english_date, seed)) for code in LOCALES]
        for loc, modified in targets:
            if loc in seen or (loc.endswith('/index.html') and url != 'profiles/index.html'):  # the directory hub's canonical keeps index.html
                continue
            seen.add(loc)
            lastmod = f'<lastmod>{modified}</lastmod>' if modified else ''
            rows.append(f'<url><loc>{esc(loc)}</loc>{lastmod}{block}</url>\n')
    state_path.parent.mkdir(exist_ok=True)
    state_path.write_text(json.dumps(dates, indent=0, sort_keys=True) + '\n')
    (site_root(ROOT) / 'sitemap.xml').write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        + ''.join(rows) + '</urlset>\n')
    (site_root(ROOT) / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nContent-Signal: search=yes, ai-input=yes\n\nSitemap: {BASE}sitemap.xml\n')


def write_feed(items, limit=40):
    """Discovery additions, newest addition first, then newest publication."""
    rows = []
    for d in items:
        path = f'share/{share_slug(quote(d["id"]))}.html'
        # A paper is published, a preprint posted; other sources are announced (same rule as catalog-ui.js).
        verb = ('announced' if d.get('source_type') != 'paper' else
                'posted' if (d.get('evidence') or {}).get('publication_status') == 'Preprint' else 'published')
        rows.append((d['added_date'], d['publication_date'], path, f'{verb} {d["publication_date"]}', d['title'], d['summary'],
                     f'Discovery - {d["organization"]}'))
    rows = sorted(rows, reverse=True)[:limit]
    entries = ''.join(
        f'<entry><id>{esc(BASE + path)}</id><title>{esc(title)}</title><link href="{esc(BASE + path)}"/>'
        f'<updated>{added}T00:00:00Z</updated><category term="{esc(cat.split(" - ")[0].lower())}"/>'
        f'<summary>{esc(clip(summary, 300))} ({esc(cat)}; {announced})</summary></entry>\n'
        for added, _published, path, announced, title, summary, cat in rows)
    (site_root(ROOT) / 'feed.xml').write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">\n'
        f'<id>{BASE}feed.xml</id><title>{SITE}: discovery additions</title>'
        f'<link rel="self" href="{BASE}feed.xml"/><link href="{BASE}"/>'
        f'<updated>{rows[0][0]}T00:00:00Z</updated><author><name>{SITE}</name></author>\n{entries}</feed>\n')


CSV_DISCOVERY = ['id', 'title', 'summary', 'field', 'ai_technology', 'organization', 'source_url', 'source_type', 'publication_date',
                 'added_date', 'verification_status', 'paper_url', 'impact', 'validation', 'novelty', 'catalog_entry_url', 'publication_status', 'test_type', 'tested', 'unknown', 'ai_role', 'evidence_urls', 'source_review', 'follow_up', 'follow_up_review', 'relationships']


def write_csv(path, columns, rows):
    with (ROOT / path).open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\r\n')
        w.writerow(columns)
        for row in rows:
            cells = [str(row[c]) if row[c] is not None else '' for c in columns]
            w.writerow(["'" + cell if cell.startswith(('=', '+', '-', '@', '\t', '\r')) else cell for cell in cells])


def write_exports(items):
    """Flat CSV copies of the JSON data, same columns as the in-page download. Evidence and optional histories retain their fields; nested structures are JSON cells."""
    write_csv('data/discoveries.csv', CSV_DISCOVERY, [
        dict(d, **d['relevance'], **{key: d.get('evidence', {}).get(key, '') for key in ('publication_status', 'test_type', 'tested', 'unknown', 'ai_role')}, evidence_urls=json.dumps(d.get('evidence', {}).get('evidence_urls', []), ensure_ascii=False, separators=(',', ':')), **{key: json.dumps(d[key], ensure_ascii=False, separators=(',', ':')) if d.get(key) is not None else '' for key in ('source_review', 'follow_up', 'follow_up_review', 'relationships')}, catalog_entry_url=f'{BASE}share/{share_slug(d["id"])}.html') for d in items])


def stamp_dataset_jsonld(items):
    """Keep the hand-written Dataset JSON-LD in dataset.html dated by the catalog itself: version and dateModified
    are the API index's data_version_date / latest_discovery_addition_date, never a build timestamp."""
    path = site_root(ROOT) / 'dataset.html'
    if not path.exists():
        return
    text = path.read_text()
    date = max(d['added_date'] for d in items)
    pattern = re.compile(r'(<script type="application/ld\+json">\n)(\{[^\n]*"@id":"' + re.escape(DATASET_ID) + r'"[^\n]*\})(\n</script>)')
    match = pattern.search(text)
    if not match:
        raise ValueError('dataset.html: scientific Dataset JSON-LD not found')
    data = json.loads(match.group(2))
    data.update(version=date, dateModified=date)
    path.write_text(text[:match.start(2)] + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + text[match.end(2):])


def write_api(items, preview, overview, models=None, archived=(), manifest=None):
    """Read-only static API: api/v1/index.json plus one JSON file per record (vulnerabilities: the site preview only;
    the full global dataset is on Hugging Face, Kaggle and in GitHub releases). The full lists stay in data/*.json."""
    retracted = [{**record, 'status': 'retracted'} for record in archived if has_retraction(record)]
    for kind, rows in (('discoveries', [*items, *retracted]), ('vulnerabilities', preview)):
        out = ROOT / 'api/v1' / kind
        out.mkdir(parents=True, exist_ok=True)
        for r in rows:
            if kind == 'vulnerabilities':  # CVE ToU and other source terms travel with each copied record
                r = {**r, 'terms': VULN_TERMS_URL}
            (out / f'{r["id"]}.json').write_text(json.dumps(r, indent=2, ensure_ascii=False) + '\n')
        current = {f'{r["id"]}.json' for r in rows}
        by_case = {name.lower(): name for name in current}
        for old in out.glob('*.json'):
            if old.name in current:
                continue
            if old.name.lower() in by_case:  # a case-insensitive disk kept an old name's case (cve-… for CVE-…)
                old.rename(out / by_case[old.name.lower()])
            else:
                old.unlink()
    api = BASE + 'api/v1/'
    slices = write_api_slices(items)
    index = {
        'name': SITE, 'api_version': 'v1', 'license': 'CC BY 4.0 (catalog content); Epoch AI model data keeps its own CC BY 4.0 attribution',
        'license_url': 'https://creativecommons.org/licenses/by/4.0/', 'cite': 'https://doi.org/10.5281/zenodo.24217686',
        'data_version_date': max(d['added_date'] for d in items),  # Legacy alias for latest_discovery_addition_date.
        'latest_discovery_addition_date': max(d['added_date'] for d in items),
        'catalog_sha256': hashlib.sha256(json.dumps([items, preview, models, list(archived)], ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest(),
        'counts': {'discoveries': len(items), 'vulnerabilities_in_preview': len(preview),
                   'vulnerabilities_in_dataset': overview['totals']['rows']},
        'endpoints': {
            'discoveries_list': BASE + 'data/discoveries.json', 'discovery': api + 'discoveries/{id}.json',
            'vulnerabilities_preview': BASE + 'data/vulnerabilities-preview.json', 'vulnerability': api + 'vulnerabilities/{id}.json',
            'vulnerabilities_overview': BASE + 'data/vulnerabilities-overview.json',
            'research_questions_by_field': BASE + 'data/research-problems/index.json',
            'math_attempts': BASE + 'data/open-problems.json',
            **({'ai_safety': api + 'ai-safety/index.json',
                'ai_safety_claim': api + 'ai-safety/claims/{id}.json'} if (ROOT / 'data/ai-safety.json').is_file() else {}),
            'models_list': BASE + 'data/models.json', 'model_progress': BASE + 'data/model-progress.json',
            'latest_discoveries': api + 'latest.json', 'doi_index': api + 'doi-index.json',
            'discoveries_by_field': api + 'fields/{field}.json', 'discoveries_by_year': api + 'years/{year}.json'},
        'slices': slices,
        'downloads': {'discoveries_csv': BASE + 'data/discoveries.csv',
                      'vulnerabilities_full_dataset': 'https://huggingface.co/datasets/marcello-pichini/global-vulnerability-dataset'},
        'schemas': {'discoveries': BASE + 'schema/discoveries.schema.json', 'vulnerabilities': BASE + 'docs/vulnerability-global-schema.md'},
        'documentation': BASE + 'dataset.html', 'openapi': api + 'openapi.json'}
    write_openapi(len(items), len(preview), overview['totals']['rows'])
    if manifest is not None:
        index['component_manifest'] = BASE + 'api/v1/manifest.json'
        index['snapshot_sha256'] = manifest['snapshot_sha256']
    (ROOT / 'api/v1/index.json').write_text(json.dumps(index, indent=2) + '\n')



def linked_doi(url):
    """Read the identifier from a resolver or publisher URL, preserving DOI suffix slashes."""
    parts = urlsplit(url or '')
    host = parts.hostname or ''
    path = unquote(parts.path).rstrip('/')
    if host in ('doi.org', 'dx.doi.org'):
        candidate = path.lstrip('/')
    else:
        match = re.search(r'/(?:doi:)?(10\.\d{4,9}/.+)$', path, re.I)
        if match:
            candidate = match.group(1)
            if path.startswith(('/content/pdf/', '/local/article_pdf/')):
                candidate = re.sub(r'(?:_reference)?\.pdf$', '', candidate)
            if host in ('pubs.acs.org', 'diabetesjournals.org', 'academic.oup.com'):
                candidate = re.sub(r'/\d+(?:/.*)?$', '', candidate)
            # Same viewer segments as CatalogUI.doiLink() in assets/catalog-ui.js.
            candidate = re.sub(r'/(?:full|abstract|pdf|epdf|html|meta|fulltext|full-text|supplementary|tables|figures)(?:/.*)?$',
                               '', candidate, flags=re.I)
            if host.removeprefix('www.') in ('biorxiv.org', 'medrxiv.org'):
                candidate = re.sub(r'(?:v\d+)?(?:\.full)?(?:\.pdf|\.html)?$', '', candidate)
        else:
            query = parse_qs(parts.query)
            candidate = next((v for key in ('doi', 'id') for v in query.get(key, [])
                              if v.lower().startswith('10.')), '')
    if re.fullmatch(r'10\.\d{4,9}/[^\s?#]+', candidate, re.I):
        return candidate.lower()
    return None


def write_doi_index(newest):
    """Keep the legacy preferred link and expose all records for shared paper identities."""
    from dataset_manifest import record_bytes
    from fetch_citations import normalized_doi
    citations_path = ROOT / 'data/citations.json'
    citations = json.loads(citations_path.read_bytes())['records'] if citations_path.exists() else {}
    links, aliases, digests = {}, {}, {}
    for record in newest:
        rid = record['id']
        for url in (record['paper_url'], record['source_url']):
            doi = linked_doi(url)
            if doi and rid not in links.setdefault(doi, []):
                links[doi].append(rid)
        if citation := citations.get(rid):
            aliases.setdefault(normalized_doi(citation['doi']), []).append(rid)
        digests[rid] = hashlib.sha256(record_bytes(record)).hexdigest()[:16]
    # Source links keep precedence. Citation aliases identify an OpenAlex work and
    # can point to another version; they do not change the catalog's source or date.
    for doi, ids in aliases.items():
        candidates = links.setdefault(doi, [])
        candidates.extend(rid for rid in ids if rid not in candidates)
    source_hashes = {name: hashlib.sha256(path.read_bytes()).hexdigest()
                     for name in ('discoveries', 'citations')
                     if (path := ROOT / 'data' / (name + '.json')).exists()}
    index = {
        'about': 'Exact lower-case DOI lookup from source links and OpenAlex citation metadata. Citation DOIs may identify another version. Read the catalog record for the reviewed source and date. Additional IDs retain other scientific results linked to the same work. An absent DOI does not establish that a paper is absent.',
        'count': len(links), 'record_count': len(newest),
        'dois': {doi: ids[0] for doi, ids in sorted(links.items())},
        'additional_ids': {doi: ids[1:] for doi, ids in sorted(links.items()) if len(ids) > 1},
        'source_sha256': source_hashes, 'record_sha256': digests,
    }
    (ROOT / 'api/v1/doi-index.json').write_text(json.dumps(index, separators=(',', ':')) + '\n')


def write_api_slices(items):
    """Small JSON files for agents that cannot take the multi-megabyte list: latest, by field, by year, DOI lookup."""
    def row(d, full=False):
        # Field and year lists stay small: the page and full record are reached from the ID.
        short = {'id': d['id'], 'title': d['title'], 'publication_date': d['publication_date'], 'added_date': d['added_date']}
        return short | {'field': d['field'], 'organization': d['organization'], 'source_url': d['source_url']} if full else short

    def write(path, rows, about):
        (ROOT / 'api/v1' / path).write_text(json.dumps(
            {'about': about, 'license': LICENSE_URL, 'page': BASE + 'share/{id}.html', 'page_slug_overrides': BASE + 'data/share-paths.json', 'record': BASE + 'api/v1/discoveries/{id}.json',
             'count': len(rows), 'discoveries': rows}, ensure_ascii=False, separators=(',', ':')) + '\n')

    newest = sorted(items, key=lambda d: (d['publication_date'], d['id']), reverse=True)
    latest = sorted(items, key=lambda d: (d['added_date'], d['publication_date'], d['id']), reverse=True)[:100]
    write('latest.json', [row(d, True) for d in latest], 'The 100 most recently added entries, newest addition first.')
    listed = {}
    for kind, key in (('fields', lambda d: slug(d['field'])), ('years', lambda d: d['publication_date'][:4])):
        out = ROOT / 'api/v1' / kind
        out.mkdir(parents=True, exist_ok=True)
        groups = {}
        for d in newest:
            groups.setdefault(key(d), []).append(row(d))
        for name, rows in groups.items():
            write(f'{kind}/{name}.json', rows, f'Entries for {kind[:-1]} {name}, newest publication first.')
        for old in out.glob('*.json'):
            if old.stem not in groups:
                old.unlink()
        listed[kind] = {name: len(rows) for name, rows in sorted(groups.items())}
    write_doi_index(newest)
    return listed


def write_openapi(discoveries, preview, dataset):
    """OpenAPI 3.1 description of the static, read-only JSON files, so agents and tools can call them unaided."""
    def get(summary, schema, parameter=None, description='Stable record ID', pattern='^[a-z0-9][a-z0-9-]*$'):
        op = {'summary': summary, 'responses': {'200': {'description': 'JSON document', 'content': {'application/json': {'schema': schema}}}}}
        if parameter:
            op['responses']['404'] = {'description': 'No record with this ID' if parameter == 'id' else 'No matching slice'}
            op['parameters'] = [{'name': parameter, 'in': 'path', 'required': True, 'description': description,
                                 'schema': {'type': 'string', 'pattern': pattern}}]
        return {'get': op}
    spec = {
        'openapi': '3.1.0',
        'info': {'title': f'{SITE} static API', 'version': 'v1',
                 'description': f'Read-only JSON files: {discoveries} AI-enabled scientific discoveries and a preview of {preview} '
                                f'of the {dataset} vulnerabilities in the global vulnerability dataset (full files on Hugging Face). '
                                'No authentication. Figures are reported by the linked sources. ' + CITE_GUIDANCE,
                 'license': {'name': 'CC BY 4.0 for catalog content; vulnerability fields keep their sources\' terms (docs/vulnerability-sources.md)', 'url': 'https://creativecommons.org/licenses/by/4.0/'}},
        'servers': [{'url': BASE.rstrip('/')}],
        # Public, no auth: an explicit empty requirement lets API importers (e.g. Jentic) accept the spec.
        'security': [],
        'externalDocs': {'url': BASE + 'dataset.html'},
        'paths': {
            '/api/v1/index.json': get('API index with counts, endpoints and checksums', {'type': 'object'}),
            '/api/v1/ai-safety/index.json': get('AI Safety snapshot, active claim IDs and file hashes', {'type': 'object'}),
            '/api/v1/ai-safety/claims.json': get('AI Safety claim rows for the snapshot, including inactive claims',
                                                {'type': 'array', 'items': {'type': 'object'}}),
            '/api/v1/ai-safety/claims/{id}.json': get(
                'One AI Safety finding with its limitation and original source',
                {'type': 'object', 'required': ['claim_id', 'status', 'statement', 'limitation', 'url', 'source_locator'],
                 'properties': {'claim_id': {'type': 'string'}, 'status': {'type': 'string'},
                                'statement': {'type': 'string'}, 'limitation': {'type': 'string'},
                                'url': {'type': 'string', 'format': 'uri', 'description': 'Original study'},
                                'source_locator': {'type': 'string'}}},
                'id', 'Claim ID from active.claim_ids in the AI Safety index, such as asc-001', '^asc-[0-9]{3,}$'),
            '/api/v1/latest.json': get('The 100 most recently added discoveries, compact rows', {'type': 'object'}),
            '/api/v1/doi-index.json': get('Lower-case DOI to discovery ID', {'type': 'object'}),
            '/api/v1/fields/{field}.json': get('Compact rows for one field; names are listed under slices in the API index',
                                              {'type': 'object'}, 'field', 'Field slug from the API index'),
            '/api/v1/years/{year}.json': get('Compact rows for one publication year', {'type': 'object'},
                                            'year', 'Four-digit publication year', '^[0-9]{4}$'),
            '/data/discoveries.json': get('Every active discovery', {'$ref': f'{BASE}schema/discoveries.schema.json'}),
            '/api/v1/discoveries/{id}.json': get('One active discovery or archived retraction', {'$ref': f'{BASE}schema/discoveries.schema.json#/items'}, 'id'),
            '/data/vulnerabilities-preview.json': get('Preview: known exploited and recent critical vulnerabilities, slim rows', {'type': 'array'}),
            '/data/vulnerabilities-overview.json': get('Totals, charts, categories and sources of the global vulnerability dataset', {'type': 'object'}),
            '/api/v1/vulnerabilities/{id}.json': get('One preview vulnerability by CVE, GHSA or other ID', {'type': 'object'}, 'id',
                                                     pattern='^[A-Za-z0-9][A-Za-z0-9:._-]*$'),
        },
    }
    (ROOT / 'api/v1/openapi.json').write_text(json.dumps(spec, indent=2) + '\n')


def validate_discovery_context(records):
    """Optional annotations require provenance; missing review history remains unknown."""
    ids = {record['id'] for record in records}
    def text(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Context text must be nonempty')
    def date(value):
        if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            raise ValueError('Review and recording dates require day precision')
        datetime.date.fromisoformat(value)
    def sources(value):
        if not isinstance(value, list) or not value or any(not isinstance(url, str) or not re.fullmatch(r'https://[^/\s?#]+(?:[/?#]\S*)?', url) for url in value):
            raise ValueError('Context annotations need HTTPS sources')
    for record in records:
        for key in ('source_review', 'follow_up_review'):
            if key in record:
                date(record[key]['date'])
                text(record[key]['scope'])
        events = record.get('follow_up', [])
        if not isinstance(events, list) or len({event['id'] for event in events}) != len(events):
            raise ValueError('Follow-up IDs must be unique within an entry')
        for event in events:
            if not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', event['id']):
                raise ValueError('Follow-up IDs must be safe slugs')
            if event['kind'] not in ('publication', 'same-team extension', 'independent follow-up', 'documented application', 'contradiction', 'correction', 'retraction'):
                raise ValueError('Unknown follow-up kind')
            precision, value = event['date_precision'], event['date']
            patterns = {'year': r'\d{4}', 'month': r'\d{4}-\d{2}', 'day': r'\d{4}-\d{2}-\d{2}'}
            if precision == 'unknown':
                if value is not None:
                    raise ValueError('Unknown follow-up date must be null')
            elif precision not in patterns or not isinstance(value, str) or not re.fullmatch(patterns[precision], value):
                raise ValueError('Follow-up date must match its precision')
            else:
                datetime.date.fromisoformat(value + ('-01-01' if precision == 'year' else '-01' if precision == 'month' else ''))
            text(event['note'])
            sources(event['source_urls'])
            date(event['recorded_date'])
        links = record.get('relationships', [])
        if not isinstance(links, list):
            raise ValueError('Relationships must be an array')
        seen = set()
        for link in links:
            pair = (link['type'], link['target_id'])
            if link['type'] not in ('same result', 'extends', 'independent follow-up', 'shared evidence') or link['target_id'] not in ids or link['target_id'] == record['id'] or pair in seen:
                raise ValueError('Invalid or duplicate directed relationship')
            seen.add(pair)
            text(link['reason'])
            sources(link['source_urls'])


def validate_inputs(items, archived, models, preview):
    validate_discovery_context(items + archived)
    if not items:
        raise ValueError('At least one active discovery is required')
    ids = [r['id'] for r in items + archived]
    if len(ids) != len(set(ids)) or any(not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', value) for value in ids):
        raise ValueError('Record IDs must be unique safe slugs')
    ids = [r['id'] for r in preview]
    if len(ids) != len(set(ids)) or any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9:._-]*', value) for value in ids):
        raise ValueError('Vulnerability preview IDs must be unique and file-safe')
    for d in items + archived:
        for key in ('id', 'title', 'summary', 'field', 'ai_technology', 'organization', 'source_url', 'source_type', 'publication_date', 'added_date', 'verification_status', 'paper_url'):
            d[key]
        for key in ('impact', 'validation', 'novelty'):
            d['relevance'][key]
        for key in ('publication_date', 'added_date'):
            datetime.date.fromisoformat(d[key])
    models['families']
    models['models']


BROWSE_START, BROWSE_END = '<!-- browse:start -->', '<!-- browse:end -->'
PULSE_START, PULSE_END = '<!-- pulse:start -->', '<!-- pulse:end -->'
PLAIN_START, PLAIN_END = '<!-- plain:start -->', '<!-- plain:end -->'


def recent_evidence_summary(items):
    """Count additions in the seven days ending on the last recorded addition."""
    dated = [d for d in items if d.get('added_date')]
    if not dated:
        return ''
    end = datetime.date.fromisoformat(snapshot_date(dated))
    start = (end - datetime.timedelta(days=6)).isoformat()
    recent = [d for d in dated if d['added_date'] >= start]
    levels = Counter(evidence_levels.level(d)[0] for d in recent)
    return (
        f'<p class="hero-kicker">In the seven days through <time datetime="{end}">{end}</time>, '
        f'catalog additions totaled {len(recent):,}, including {levels[1]:,} with checks on existing data '
        f'and {levels[2]:,} with direct tests. '
        '<a href="methodology.html#relevance-score">How tests are classified</a></p>'
    )


def hero_pulse_html(items):
    """Static homepage panel: publication-year counts and the latest catalog additions.

    Built from the discovery records at generation time. No client request and no library.
    Titles stay inside data-i18n-skip so a new entry does not create a translation key;
    the page script localizes the date and the field name when messages are available.
    """
    counts = Counter(d['publication_date'][:4] for d in items)
    years = sorted(counts)
    if not years:
        return f'{PULSE_START}\n{PULSE_END}'
    latest = sorted(items, key=lambda d: (d.get('added_date') or d['publication_date'], d['publication_date'], d['id']), reverse=True)[:4]
    width, height, gap = 320, 156, 8
    top, bottom = 22, 22
    plot = height - top - bottom
    bar_w = (width - gap * (len(years) - 1)) / len(years)
    peak = max(counts.values())
    # The newest record's year, not the clock, so a regenerated page matches the committed one on 1 January.
    current = max(d.get('added_date') or d['publication_date'] for d in items)[:4]
    parts = []
    for i, year in enumerate(years):
        count = counts[year]
        bar_h = max(3, round(count / peak * plot, 2))
        x = round(i * (bar_w + gap), 2)
        y = round(top + plot - bar_h, 2)
        bw = round(bar_w, 2)
        klass = 'hero-bar hero-bar-now' if year == current else 'hero-bar'
        delay = i * 40
        parts.append(
            f'<a href="./?year={year}#elenco" aria-label="{esc(f"{year}: {count:,} catalog entries")}">'
            f'<rect class="{klass}" style="--d:{delay}ms" x="{x}" y="{y}" width="{bw}" height="{bar_h}" rx="3"/>'
            f'<text class="hero-count" x="{round(x + bw / 2, 2)}" y="{max(11, round(y - 4, 2))}" text-anchor="middle">{count:,}</text>'
            f'<text class="hero-year" x="{round(x + bw / 2, 2)}" y="{height - 4}" text-anchor="middle">{year}</text></a>'
        )
    rows = ''.join(
        f'<tr><td>{esc(year)}</td><td>{counts[year]:,}</td></tr>' for year in years)
    entries = ''.join(
        '<li><a href="share/{id}.html">{title}</a>'
        '<p class="hero-meta"><time datetime="{added}">{shown}</time>'
        '<span class="hero-field">{field}</span></p></li>'.format(
            id=esc(share_slug(d['id'])), title=esc(d['title']),
            added=esc(d.get('added_date') or d['publication_date']),
            shown=esc(nice_date(d.get('added_date') or d['publication_date'])),
            field=esc(d['field']))
        for d in latest)
    caption = ('Catalog entries by publication year. Bar height is the number of entries in this collection, '
               'not a measure of scientific quality.')
    if years[-1] == current:
        caption += ' The latest year is still in progress.'
    figure = (
        '<figure class="hero-chart">'
        f'<svg viewBox="0 0 {width} {height}" role="group" aria-labelledby="hero-chart-cap">{"".join(parts)}</svg>'
        f'<figcaption id="hero-chart-cap">{caption}</figcaption>'
        '<details><summary>View data as a table</summary>'
        '<table class="tab-mini"><caption class="vis-nascosto">Catalog entries by publication year</caption>'
        '<thead><tr><th>Year</th><th>Catalog entries</th></tr></thead>'
        f'<tbody>{rows}</tbody></table></details></figure>'
    )
    return (
        f'{PULSE_START}\n'
        '<aside class="hero-live" aria-labelledby="hero-live-title">'
        '<h2 id="hero-live-title">Recently added</h2>'
        f'{recent_evidence_summary(items)}'
        '<div class="hero-latest">'
        f'<ol class="hero-latest" data-i18n-skip>{entries}</ol>'
        '<a href="feed.xml" type="application/atom+xml">Follow via Atom</a></div>'
        f'{figure}</aside>\n'
        f'{PULSE_END}'
    )


def write_hero_pulse(items):
    path = site_root(ROOT) / 'index.html'
    page = path.read_text()
    if PULSE_START not in page or PULSE_END not in page:
        return
    start, end = page.index(PULSE_START), page.index(PULSE_END) + len(PULSE_END)
    path.write_text(page[:start] + hero_pulse_html(items) + page[end:])


PLAIN_LIMITS = {'headline': 90, 'plain': 240, 'why': 180, 'unknown': 180}
TESTED_NOTE = ('The level reflects the test the original source reports. This site does not rerun it, '
               'and it does not say whether the result is correct.')


def load_plain():
    """data/plain-language.json, or an empty layer when the file does not exist."""
    path = ROOT / 'data/plain-language.json'
    if not path.is_file():
        return {'home': [], 'landmarks': [], 'records': {}}
    return json.loads(path.read_text())


def plain_source(d):
    """Fingerprint of the discovery fields the plain-language texts were written from."""
    ev = d.get('evidence') or {}
    parts = [d.get('title') or '', d.get('summary') or '', ev.get('tested') or '', ev.get('unknown') or '',
             ev.get('test_type') or '']
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode('utf-8')).hexdigest()[:12]


def validate_plain(plain):
    """Fail before any output is written when the layer is structurally broken (only a human edit can do that)."""
    for key in ('home', 'landmarks'):
        if not isinstance(plain.get(key, []), list) or not all(isinstance(i, str) for i in plain.get(key, [])):
            raise ValueError(f'plain-language.json {key}: must be a list of ids')
    for did, rec in plain.get('records', {}).items():
        if not isinstance(rec, dict) or set(rec) != set(PLAIN_LIMITS) | {'source'}:
            raise ValueError(f'plain-language.json {did}: needs exactly the fields {sorted(set(PLAIN_LIMITS) | {"source"})}')
        for field in list(PLAIN_LIMITS) + ['source']:
            if not isinstance(rec[field], str):
                raise ValueError(f'plain-language.json {did}.{field}: must be a string')
        for field, limit in PLAIN_LIMITS.items():
            if len(rec[field]) > limit:
                raise ValueError(f'plain-language.json {did}.{field}: {len(rec[field])} characters, limit {limit}')


def usable_plain(plain, items):
    """The layer for this catalog: records for retired ids or written from an older version of the record are dropped with a warning."""
    by_id = {d['id']: d for d in items}
    records = {}
    for did, rec in plain.get('records', {}).items():
        if did not in by_id:
            print(f'warning: plain-language.json {did}: not an active discovery, skipped', file=sys.stderr)
        elif rec['source'] != plain_source(by_id[did]):
            print(f'warning: plain-language.json {did}: the discovery record changed since the text was reviewed, skipped',
                  file=sys.stderr)
        else:
            records[did] = rec
    return dict(plain, records=records, home=[i for i in plain.get('home', []) if i in records],
                landmarks=[i for i in plain.get('landmarks', []) if i in records])


def stamp_plain(items):
    """Rewrite only the source fingerprints in data/plain-language.json, after a human re-reviewed the texts."""
    path = ROOT / 'data/plain-language.json'
    plain = json.loads(path.read_text())
    by_id = {d['id']: d for d in items}
    for did, rec in plain.get('records', {}).items():
        if did in by_id:
            rec['source'] = plain_source(by_id[did])
    path.write_text(json.dumps(plain, ensure_ascii=False, indent=2) + '\n')


def plain_text(plain, did):
    return (plain.get('records', {}).get(did) or {}).get('plain', '').strip()


def plain_share_links(d):
    """Plain links, no JavaScript: X, LinkedIn and the existing preview card."""
    url = f'{BASE}share/{share_slug(d["id"])}.html'
    x = f'https://x.com/intent/post?text={quote(d["title"], safe="")}&url={quote(url, safe="")}'
    li = f'https://www.linkedin.com/sharing/share-offsite/?url={quote(url, safe="")}'
    return [f'<a href="{esc(x)}" target="_blank" rel="noopener">Share on X</a>',
            f'<a href="{esc(li)}" target="_blank" rel="noopener">Share on LinkedIn</a>']


def plain_short_version(d, plain, has_image):
    """The plain-language block above a discovery page's record content."""
    rec = plain.get('records', {}).get(d['id']) or {}
    text = rec.get('plain', '').strip()
    cells = []
    if text:
        cells.append(('In plain words', text))
        cells.append(('Why it matters', rec.get('why', '').strip()))
    def cell(head, body):
        return f'<div><h3>{esc(head)}</h3><p>{esc(body)}</p></div>' if body else ''
    top = ''.join(cell(*c) for c in cells)
    meter = f'<p>{evidence_levels.meter_html(d)}</p><p class="plain-note">{esc(TESTED_NOTE)}</p>'
    tested = f'<div><h3>{esc(evidence_levels.HEADING)}</h3>{meter}</div>' if text else f'<div>{meter}</div>'
    unknown = cell('What we still do not know', rec.get('unknown', '').strip()) if text else ''
    links = plain_share_links(d)
    if has_image:
        links.append(f'<a href="og/{quote(d["id"])}.png" download>Download image</a>')
    share = ('<ul class="plain-share" aria-label="Share this discovery">'
             + ''.join(f'<li>{a}</li>' for a in links) + '</ul>')
    grid = f'<div class="plain-grid">{top}</div>' if top else ''
    heading = 'The short version' if text else evidence_levels.HEADING
    return (f'<section class="plain-short" aria-labelledby="plain-short-h"><h2 id="plain-short-h">{esc(heading)}</h2>'
            f'{grid}<div class="plain-grid">{tested}{unknown}</div>{share}</section>')


def plain_home_html(items, plain):
    """Start-here cards for the home page: one per complete id in plain["home"]."""
    by_id = {d['id']: d for d in items}
    cards = []
    for did in plain.get('home', []):
        rec = plain.get('records', {}).get(did) or {}
        if did not in by_id or not rec.get('headline', '').strip() or not rec.get('plain', '').strip():
            continue
        d = by_id[did]
        cards.append(
            f'<article class="plain-card"><div class="plain-meta"><span class="etich" data-i18n>{esc(d["field"])}</span>'
            f'<time datetime="{esc(d["publication_date"][:4])}">{esc(d["publication_date"][:4])}</time></div>'
            f'<h3><a href="share/{share_slug(esc(did))}.html"><span data-i18n>{esc(rec["headline"])}</span></a></h3>'
            f'<p>{esc(rec["plain"])}</p><p class="plain-level">{evidence_levels.meter_html(d)}</p></article>')
    if not cards:
        return f'{PLAIN_START}\n{PLAIN_END}'
    return (f'{PLAIN_START}\n<p class="plain-kicker">Start here</p>\n<div class="plain-cards">{"".join(cards)}</div>\n'
            '<p class="plain-more"><a href="insights.html">See the whole catalog in charts</a></p>\n'
            f'{PLAIN_END}')


def write_home_eligibility(eligible):
    """Keep rendered catalog links in sync with the static search selection."""
    path = site_root(ROOT) / 'index.html'
    page = path.read_text()
    start, end = '/* home-search-eligible:start */', '/* home-search-eligible:end */'
    if start not in page and end not in page and 'homeSearchEligible' not in page:
        return  # A minimal landing page can omit the interactive catalog.
    ids = json.dumps(sorted(eligible), separators=(',', ':'))
    left, right = page.index(start) + len(start), page.index(end)
    path.write_text(page[:left] + f'\nconst homeSearchEligible = new Set({ids});\n' + page[right:])


def write_plain_home(items, plain):
    path = site_root(ROOT) / 'index.html'
    page = path.read_text()
    if PLAIN_START not in page or PLAIN_END not in page:
        return
    start, end = page.index(PLAIN_START), page.index(PLAIN_END) + len(PLAIN_END)
    path.write_text(page[:start] + plain_home_html(items, plain) + page[end:])


def eci_example_html(progress):
    models = {model['id']: model for model in progress['models']}
    pair = [models.get(name) for name in ('GPT-6 Sol', 'GPT-6.1 Sol')]
    if any(model is None or model['eci'] is None or not model['date'] for model in pair):
        return ''

    rows = []
    for model in pair:
        interval = '–'.join(f'{model[bound]:.2f}' if model[bound] is not None else '—'
                            for bound in ('eci_low', 'eci_high'))
        date = esc(model['date'])
        rows.append(f'<tr><th scope="row">{esc(model["name"])}</th>'
                    f'<td><time datetime="{date}">{date}</time></td>'
                    f'<td>{model["eci"]:.2f} ({interval})</td></tr>')
    baseline, comparison = pair
    delta = abs(comparison['eci'] - baseline['eci'])
    days = abs((datetime.date.fromisoformat(comparison['date']) -
                datetime.date.fromisoformat(baseline['date'])).days)
    query = urlencode({'baseline': baseline['id'], 'model': comparison['id'], 'lab': baseline['lab']})
    return (
        '<section class="sez" aria-labelledby="eci-example"><div class="wrap prosa">\n'
        '<h2 id="eci-example">Example AI model comparison</h2>\n'
        '<table><thead><tr><th scope="col">Model version</th><th scope="col">Recorded date</th>'
        '<th scope="col">ECI</th></tr></thead>\n'
        f'<tbody>{"".join(rows)}</tbody></table>\n'
        f'<p>The estimates differ by {delta:.2f} ECI points and the recorded dates are {days} days apart.</p>\n'
        '<p>ECI summarizes benchmark performance on a point scale. Values in parentheses are 90% credible intervals, which do not provide a significance test for the difference.</p>\n'
        f'<p>Data from <a href="https://epoch.ai/benchmarks">Epoch AI</a> (CC BY 4.0), snapshot imported '
        f'<time datetime="{esc(progress["fetched_on"])}">{esc(progress["fetched_on"])}</time>. '
        f'<a href="?{esc(query)}#compare-heading">Open this interactive comparison</a>.</p>\n'
        '</div></section>\n'
    )


MODEL_ACCESS = {'Open weights (unrestricted)': 'Open weights', 'Open weights (restricted use)': 'Open weights, restricted use',
                'Open weights (non-commercial)': 'Open weights, non-commercial', 'Limited access': 'Access limited'}
MODEL_DOMAIN = {'Video': 'video', 'Audio': 'audio'}
MONTHS_GB = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sept', 'Oct', 'Nov', 'Dec']


def _gb_number(value, digits=1):
    # Intl.NumberFormat rounds the shortest decimal form half away from zero (32.5 -> 33), unlike Python's format().
    text = f'{Decimal(repr(float(value))).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP):,}'
    return text.rstrip('0').rstrip('.') if '.' in text else text


def model_rows_html(models):
    """Static release rows for site/models.html, matching render() so crawlers without JavaScript see the table."""
    linked = {f['id']: (f['name'], len(f.get('discoveries', []))) for f in models['families']}
    rows = []
    for m in models['models']:
        esc = lambda s: html.escape(str(s or ''))
        anchor = 'mod-' + re.sub(r'[^\w]+', '-', unicodedata.normalize('NFKD', m['name'].lower()), flags=re.A).strip('-')
        name = esc(m['name'])
        if re.match(r'https?://', m.get('link') or ''):
            name = f'<a href="{esc(m["link"])}" rel="noopener">{name}</a>'
        frontier = ('<span class="frontiera" title="Among models with the highest compute at release, according to Epoch AI">frontier</span>'
                    if m.get('frontier') else '')
        domain = ', '.join(MODEL_DOMAIN.get(x.strip(), x.strip()) for x in (m.get('domain') or '').split(',') if x.strip())
        y, mo, d = m['date'].split('-')
        p = m.get('parameters') or 0
        params = ('' if not p else f'{_gb_number(p / 1e12)} trillion' if p >= 1e12
                  else f'{_gb_number(p / 1e9, 0 if p >= 1e10 else 1)} billion' if p >= 1e9
                  else f'{_gb_number(p / 1e6, 0)} million' if p >= 1e6 else _gb_number(p, 3))
        c = float(m.get('compute_flop') or 0)
        compute = ''
        if c > 0:
            e = math.floor(math.log10(c))
            compute = f'{_gb_number(c / 10 ** e)}×10<sup>{e}</sup>'
        fam_name, count = linked.get(m.get('family'), ('', 0))
        badge = f'<a class="badge" href="#fam-{esc(m["family"])}">{esc(fam_name)}: {count}</a>' if count else ''
        rows.append(f'<tr id="{esc(anchor)}"><td><span class="nome">{name}</span>{frontier}<span class="sub2">{esc(domain)}</span></td>'
                    f'<td data-l="Lab">{esc(", ".join(o.strip() for o in re.split(r",(?! )", m["organization"])))}</td>'
                    f'<td data-l="Date"><time datetime="{esc(m["date"])}">{int(d)} {MONTHS_GB[int(mo) - 1]} {y}</time></td>'
                    f'<td class="num" data-l="Parameters">{esc(params)}</td><td class="num" data-l="Compute">{compute}</td>'
                    f'<td data-l="Access">{esc(MODEL_ACCESS.get(m["access"], m["access"]))}</td><td>{badge}</td></tr>')
    # data-i18n-skip: model names and lab labels are data, not interface copy to translate.
    return '<tbody id="lista" data-i18n-skip>' + ''.join(rows) + '</tbody>'


def write_page_summaries(items, models):
    summaries = {
        'index.html': (f'<b>{len(items):,} discoveries</b> in {len({d["field"] for d in items})} fields and '
                       f'{len({lead_org(d["organization"]) for d in items if not non_organization(lead_org(d["organization"]))}):,} organizations since 2020. '
                       'Browse source-linked findings below.'),
        'models.html': (f'<b>{len(models["models"])} selected releases</b> from Epoch AI, including leading labs since 2020 and tracked families from any date. '
                        f'<b>{sum(f.get("discovery_count", 0) > 0 for f in models["families"])} families</b> of models are matched by name '
                        f'to at least one of {len(items):,} catalog discoveries, covering {len(models.get("linked_discoveries", []))} discoveries in total.')}
    for name, summary in summaries.items():
        path = site_root(ROOT) / name
        if path.exists():
            path.write_text(re.sub(r'(<p class="lead" id="lead">).*?(</p>)',
                                   lambda m: m[1] + summary + m[2], path.read_text(), flags=re.S))

    models_page = site_root(ROOT) / 'models.html'
    if models_page.exists():
        models_page.write_text(re.sub(r'<tbody id="lista"[^>]*>.*?</tbody>',
                                      lambda m: model_rows_html(models), models_page.read_text(), flags=re.S))

    progress_page = site_root(ROOT) / 'model-progress.html'
    if progress_page.exists():
        progress = json.loads((ROOT / 'data/model-progress.json').read_text())
        # ISO, not "30 Nov 2026": a month name would become part of the locale translation key and fail each new month.
        # assets/model-progress.js rewrites it as an en-GB date at runtime.
        retrieved = progress['fetched_on']
        page = re.sub(r'(<span id="(?:import-date|cadence-period)">)[^<]*(</span>)',
                      lambda m: m[1] + retrieved + m[2], progress_page.read_text())
        progress_page.write_text(re.sub(r'(<!-- eci-example:start -->).*?(<!-- eci-example:end -->)',
                                        lambda m: m[1] + '\n' + eci_example_html(progress) + m[2],
                                        page, flags=re.S))

# No leading word boundary: compounds such as adenocarcinoma, cholangiocarcinoma and antitumor count too.
CANCER_TERMS = re.compile(r'(cancer|tumou?r|oncolog|carcinoma|malignan)', re.I)


def answer_dossier_counts(items):
    """Counts quoted in answer-dossier prose, recomputed from the catalog: (page, sentence pattern, current sentence)."""
    text = lambda d: f'{d["title"]} {d["summary"]}'
    cancer = [d for d in items if CANCER_TERMS.search(text(d))]
    tests = Counter((d.get('evidence') or {}).get('test_type') for d in cancer)
    vaccines = sum(1 for d in items if re.search('vaccin', text(d), re.I))
    climate = sum(1 for d in items if d['field'] == 'climate')
    diabetes = [d for d in items if re.search('diabet', text(d), re.I)]
    diabetes_tests = Counter((d.get('evidence') or {}).get('test_type') for d in diabetes)
    retinopathy = sum(1 for d in diabetes if re.search('retinopath', text(d), re.I))
    return [
        ('ai-cancer-dossier.html', r'The active catalog holds [\d,]+ records whose title(.*?)Of these, [\d,]+ are labelled retrospective '
         r'or benchmark studies, [\d,]+ direct tests and [\d,]+ prospective',
         lambda m: f'The active catalog holds {len(cancer):,} records whose title{m[1]}Of these, '
                   f'{tests["retrospective or benchmark"]:,} are labelled retrospective or benchmark studies, '
                   f'{tests["direct test"]:,} direct tests and {tests["prospective or independent check"]:,} prospective'),
        ('ai-vaccines-dossier.html', r'About [\d,]+ of the catalog’s [\d,]+ active records mention vaccines',
         lambda m: f'About {vaccines:,} of the catalog’s {len(items):,} active records mention vaccines'),
        ('ai-climate-dossier.html', r'The catalog’s climate category holds [\d,]+ active records',
         lambda m: f'The catalog’s climate category holds {climate:,} active records'),
        ('ai-diabetes-dossier.html', r'The active catalog holds [\d,]+ records whose title or summary mentions diabetes\.(.*?)Of these, '
         r'[\d,]+ are labelled retrospective or benchmark studies, [\d,]+ direct tests and [\d,]+ prospective or independent '
         r'checks; [\d,]+ also mention retinopathy',
         lambda m: f'The active catalog holds {len(diabetes):,} records whose title or summary mentions diabetes.{m[1]}Of these, '
                   f'{diabetes_tests["retrospective or benchmark"]:,} are labelled retrospective or benchmark studies, '
                   f'{diabetes_tests["direct test"]:,} direct tests and {diabetes_tests["prospective or independent check"]:,} '
                   f'prospective or independent checks; {retinopathy:,} also mention retinopathy'),
    ]


def write_live_counts(items):
    """Keep catalog counts current: the homepage description, the Q&A count answer (and its FAQPage JSON-LD)
    and the keyword counts quoted in answer dossiers."""
    from i18n_site import QA_PAGE, set_dossier_metadata
    site = site_root(ROOT)
    home = site / 'index.html'
    home.write_text(re.sub(r'AI for science database of (?:[\d,]+ )?discoveries since',
                           f'AI for science database of {len(items):,} discoveries since', home.read_text(encoding='utf-8')),
                    encoding='utf-8')
    qa = site / QA_PAGE
    if qa.is_file():
        text = re.sub(r'(<span class="qa-count">)[^<]*(</span>)',
                      lambda m: m[1] + count_sentence(items) + m[2], qa.read_text(encoding='utf-8'))
        qa.write_text(set_dossier_metadata(text, QA_PAGE, 'en'), encoding='utf-8')
    for page, pattern, sentence in answer_dossier_counts(items):
        path = site / page
        if path.is_file():
            text, n = re.subn(pattern, sentence, path.read_text(encoding='utf-8'), count=1, flags=re.S)
            if n != 1:
                raise SystemExit(f'{page}: catalog count sentence not found')
            path.write_text(text, encoding='utf-8')


def write_home_browse(items, latest=50):
    """Write plain links into index.html: every year page (which links each of its entries) and the
    newest entries, so readers without JavaScript reach every entry within two
    steps without a 1 MB home page."""
    path = site_root(ROOT) / 'index.html'
    page = path.read_text()
    if BROWSE_START not in page:
        return
    rows = sorted(items, key=lambda d: d['publication_date'], reverse=True)
    years = Counter(d['publication_date'][:4] for d in rows)
    fields = ' · '.join(f'<a href="profiles/field-{slug(f)}.html">{esc(f)}</a>' for f in sorted({d['field'] for d in items}))
    by_year = ' · '.join(f'<a href="profiles/year-{y}.html">{y} ({n:,})</a>' for y, n in sorted(years.items(), reverse=True))
    newest = ''.join(f'<li><a href="share/{share_slug(esc(d["id"]))}.html">{esc(d["title"])}</a></li>' for d in rows[:latest])
    section = (f'{BROWSE_START}\n  <section class="sez" aria-labelledby="t-browse"><div class="wrap prosa">\n'
               f'    <h2 id="t-browse">All entries by year</h2>\n'
               f'    <p>{count_sentence(items)}</p>\n'
               '    <p>Each year page links every one of its entries.</p>\n'
               f'    <h3>By year</h3><p>{by_year}</p>\n'
               f'    <p>By field: {fields}.</p>\n'
               '    <p><a href="profiles/catalog-evidence.html">Compare catalog coverage and evidence by year and field</a> · '
               '<a href="security.html">Explore the global vulnerability dataset</a>.</p>\n'
               f'    <h3>Newest {min(latest, len(rows))} entries</h3><ul>{newest}</ul>\n'
               f'  </div></section>\n  {BROWSE_END}')
    start, end = page.index(BROWSE_START), page.index(BROWSE_END) + len(BROWSE_END)
    path.write_text(page[:start] + section + page[end:])


def main():
    from i18n_site import install_english_chrome, write_locale_pages
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--no-images', action='store_true', help='Skip PNG rendering; reuse existing per-entry images where present')
    ap.add_argument('--reuse-images', action='store_true', help='Refresh image hashes without rendering only after verifying every existing card is visually unchanged')
    ap.add_argument('--stamp-plain', action='store_true', help='Only rewrite the source fingerprints in data/plain-language.json, after re-reviewing the texts, and exit')
    args = ap.parse_args()
    if args.stamp_plain:
        stamp_plain(json.loads((ROOT / 'data/discoveries.json').read_text()))
        return
    install_english_chrome(ROOT)
    if args.reuse_images and (args.force or args.no_images):
        ap.error('--reuse-images cannot be combined with --force or --no-images')
    items = json.loads((ROOT / 'data/discoveries.json').read_text())
    archive_path = ROOT / 'data/archived-discoveries.json'
    archived = json.loads(archive_path.read_text()) if archive_path.exists() else []
    models = json.loads((ROOT / 'data/models.json').read_text())
    preview = json.loads((ROOT / 'data/vulnerabilities-preview.json').read_text())
    overview = json.loads((ROOT / 'data/vulnerabilities-overview.json').read_text())
    validate_inputs(items, archived, models, preview)
    plain = load_plain()
    validate_plain(plain)
    plain = usable_plain(plain, items)
    eligible, protected_orgs = selection(ROOT, items, archived, plain)
    has_share_map = (ROOT / 'data/share-paths.json').is_file()
    if has_share_map:
        prepare_paths(site_root(ROOT), items + archived)
    track_record_changes(items + archived, plain)
    write_page_summaries(items, models)
    write_hero_pulse(items)
    write_plain_home(items, plain)
    write_home_eligibility(eligible)
    from generate_insights import write_insights
    write_insights(items, models, plain, root=ROOT)
    from ai_safety import build as write_safety
    if (ROOT / 'data/ai-safety.json').is_file():
        write_safety(ROOT)
    from generate_daily_report import write_daily_report
    write_daily_report(items, root=ROOT)
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'claims'))
    from generate_claims import build as write_claims
    write_claims(ROOT)
    from open_problems import build as write_open_problems
    write_open_problems(ROOT)
    from research_problems import build as write_research_problems
    write_research_problems(ROOT)
    write_live_counts(items)
    write_home_browse(items)
    if not args.no_images:
        render_cards(items + archived, args.force, args.reuse_images)
    write_discovery_pages(items, models, not args.no_images, plain=plain, eligible=eligible, protected_orgs=protected_orgs)
    write_discovery_pages(archived, models, not args.no_images, archived=True, related_items=items, eligible=eligible, protected_orgs=protected_orgs)
    if has_share_map:
        retire_generated_paths(site_root(ROOT) / 'share')
    route_path = ROOT / 'scripts/organization-redirects.json'
    route_map = json.loads(route_path.read_text()) if route_path.exists() else None
    write_profile_pages(items, models, archived, plain=plain, eligible=eligible,
                        protected_orgs=protected_orgs, route_map=route_map)
    if route_map is not None:
        route_path.write_text(json.dumps(route_map, sort_keys=True, indent=2) + '\n')
    write_catalog_evidence(items)
    vuln_pages = write_vulnerability_pages(overview, preview, static_redirects=route_map is None)
    write_llms_txt(items, models, overview)
    write_mcp_server_card()
    write_feed(items)
    write_exports(items)
    stamp_dataset_jsonld(items)
    manifest = write_manifest(ROOT)
    write_component_jsonld(ROOT, manifest)
    write_api(items, preview, overview, models, archived, manifest=manifest)
    stamp_pages(ROOT, manifest['snapshot_sha256'])
    write_locale_pages(ROOT)
    from evidence_markdown import generate as write_markdown
    write_markdown(site_root(ROOT), items, eligible, BASE, record_modified, has_retraction)
    write_sitemap(items, models, archived, vuln_pages, eligible=eligible, protected_orgs=protected_orgs)
    print(f'{len(items)} share pages, profile pages, sitemap.xml, feed.xml and robots.txt written')


if __name__ == '__main__':
    main()
