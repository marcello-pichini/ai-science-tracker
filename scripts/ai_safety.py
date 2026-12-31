"""Build English AI Safety dashboard, CSV, static API and reproducible report inputs."""

import csv
import hashlib
import io
import json
import math
import re
from collections import Counter
from datetime import date
from html import escape
from pathlib import Path

from safety_navigation import CORE_DOSSIERS, COVER_ALT, cover_path, dossier_image, safety_dossiers, safety_navigation

ROOT = Path(__file__).resolve().parents[1]
PATH = 'ai-safety.html'
DOSSIER = 'ai-safety-dossier.html'
SOURCE = 'data/ai-safety.json'
API = 'api/v1/ai-safety/'
SCHEMA = 'schema/ai-safety.schema.json'
CSV = 'data/ai-safety.csv'
TITLE = 'AI Safety Research Dataset'
DESCRIPTION = ('Explore evidence on AI capabilities, human outcomes and safeguards. Compare selected studies and download the claims, sources and limitations.')
TEXT = {'type': 'string', 'pattern': r'^[^\s=+@].*'}
DAY = {'type': 'string', 'format': 'date', 'pattern': r'^\d{4}-\d{2}-\d{2}$'}
URL = {'type': 'string', 'pattern': r'^https://[^\s]+$'}
IDS = {key: {'type': 'string', 'pattern': f'^{prefix}-[0-9]{{3,}}$'}
       for key, prefix in [('paper_id', 'asp'), ('experiment_id', 'ase'), ('claim_id', 'asc')]}


def choices(*values):
    return {'type': 'string', 'enum': list(values)}


def fields(**properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}


def rows(**props):
    return {'type': 'array', 'minItems': 1, 'items': fields(**props)}


MODEL = fields(
    schema_version=choices('1.0.0'), snapshot_date=DAY,
    papers=rows(paper_id=IDS['paper_id'], author=TEXT, title=TEXT, version=TEXT,
                publication_date={'type': 'string', 'pattern': r'^\d{4}(-\d{2}-\d{2})?$'},
                url=URL, related_url={**URL, 'type': ['string', 'null']}),
    experiments=rows(experiment_id=IDS['experiment_id'], paper_id=IDS['paper_id'], topic=TEXT,
                     setting=choices('Randomized field trial', 'Controlled human study', 'Human-rated model test', 'Model benchmark', 'Observational study'),
                     evaluator=choices('External evaluator', 'Intervention developer', 'Collaboration', 'Unknown'), design=TEXT),
    claims=rows(**IDS, revision={'type': 'integer', 'minimum': 1}, status=choices('active', 'withdrawn', 'superseded'),
                added_date=DAY, type=choices('Assisted performance', 'Adverse outcome', 'Mitigation', 'Capability'),
                source_support=choices('direct', 'derived'), source_locator=TEXT, comparison=TEXT, outcome=TEXT, statement=TEXT, limitation=TEXT,
                value={'type': ['number', 'null']}, unit={**TEXT, 'type': ['string', 'null']},
                replication=choices('not_established', 'independent', 'mixed', 'same_team'),
                related_claim_ids={'type': 'array', 'items': IDS['claim_id']}))
MODEL['$schema'] = 'https://json-schema.org/draft/2020-12/schema'


def check(value, spec, path='snapshot'):
    """Enforce the small schema vocabulary used here without a runtime dependency."""
    kind = {str: 'string', list: 'array', dict: 'object', int: 'integer', float: 'number', type(None): 'null'}.get(type(value))
    allowed = spec['type'] if isinstance(spec['type'], list) else [spec['type']]
    if kind not in allowed and not (kind == 'integer' and 'number' in allowed):
        raise ValueError(path)
    if kind == 'object':
        if set(value) != set(spec['required']):
            raise ValueError(path + ' fields')
        for key, sub in spec['properties'].items():
            check(value[key], sub, path + '.' + key)
    elif kind == 'array':
        if len(value) < spec.get('minItems', 0):
            raise ValueError(path)
        for i, item in enumerate(value):
            check(item, spec['items'], f'{path}[{i}]')
    elif kind == 'string':
        if value not in spec.get('enum', [value]) or not re.fullmatch(spec.get('pattern', '.+'), value):
            raise ValueError(path)
        if spec.get('format') == 'date':
            date.fromisoformat(value)
    elif kind in ('number', 'integer') and (not math.isfinite(value) or value < spec.get('minimum', value)):
        raise ValueError(path)


def unique(records, field):
    result = {r[field]: r for r in records}
    if len(result) != len(records):
        raise ValueError('Duplicate ' + field)
    return result


# Separate the qualifiers in the original units without changing the source snapshot.
MEASURES = {
    'percent correct': ('estimate', 'percent_correct'),
    'percentage point difference': ('estimate', 'percentage_point_difference'),
    'relative percent': ('estimate', 'relative_percent'),
    'adjusted percentage point difference': ('estimate', 'adjusted_percentage_point_difference'),
    'normalized score difference': ('estimate', 'normalized_score_difference'),
    'human minutes': ('estimate', 'human_minutes'),
    'percent of cases, approximate upper bound': ('approximate_upper_bound', 'percent_of_cases'),
    'percent of cases, exclusive upper bound': ('exclusive_upper_bound', 'percent_of_cases'),
    None: ('narrative', None),
}


def flatten(data):
    check(data, MODEL)
    papers = unique(data['papers'], 'paper_id')
    unique(data['papers'], 'url')
    trials = unique(data['experiments'], 'experiment_id')
    claims = unique(data['claims'], 'claim_id')
    if {t['paper_id'] for t in trials.values()} != set(papers) or {c['experiment_id'] for c in claims.values()} != set(trials):
        raise ValueError('Unmatched trial or paper')
    seen, records = set(), []
    for key, claim in claims.items():
        trial = trials[claim['experiment_id']]
        if trial['paper_id'] != claim['paper_id']:
            raise ValueError(key + ' paper mismatch')
        paper = papers[claim['paper_id']]
        published = paper['publication_date']
        date.fromisoformat(published if len(published) > 4 else published + '-01-01')
        if not published <= claim['added_date'] <= data['snapshot_date']:
            raise ValueError(key + ' dates')
        refs = set(claim['related_claim_ids'])
        if key in refs or refs - claims.keys() or (claim['replication'] != 'not_established' and not refs):
            raise ValueError(key + ' references')
        if (claim['value'] is None) != (claim['unit'] is None):
            raise ValueError(key + ' missing units or value')
        signature = tuple(claim[k].casefold().strip() for k in ('experiment_id', 'comparison', 'outcome'))
        if claim['status'] == 'active':
            if signature in seen:
                raise ValueError(key + ' duplicate result')
            seen.add(signature)
        if claim['unit'] not in MEASURES:
            raise ValueError(key + ' unclassified measure')
        kind, unit_code = MEASURES[claim['unit']]
        records.append(dict(schema_version=data['schema_version'], snapshot_date=data['snapshot_date'],
                            **{**paper, **trial, **claim}, value_kind=kind, unit_code=unit_code,
                            finding_url=f'https://aisciencetracker.org/{PATH}#{key}' if claim['status'] == 'active' else None))
    if not seen:
        raise ValueError('Empty pilot')
    return records


def report(records, period=None):
    """Publication windows YYYY, YYYY-Qn, YYYY-MM. Year-only dates belong only in annual totals."""
    if period and not re.fullmatch(r'\d{4}(-(Q[1-4]|0[1-9]|1[0-2]))?', period):
        raise ValueError('Invalid period')
    selected = []
    for r in records:
        if r['status'] != 'active':
            continue
        stamp = r['publication_date']
        windows = [stamp[:4]]
        if len(stamp) == 10:
            windows.extend([stamp[:7], stamp[:4] + '-Q' + str((int(stamp[5:7]) - 1) // 3 + 1)])
        if period is None or period in windows:
            selected.append(r)
    trials = {r['experiment_id']: r for r in selected}
    papers = {r['paper_id']: r for r in selected}
    return {'period': period, 'papers': len(papers), 'experiments': len(trials), 'claims': len(selected),
            'claim_ids': [r['claim_id'] for r in selected],
            'types': Counter(r['type'] for r in selected),
            'settings': Counter(t['setting'] for t in trials.values()),
            'evaluators': Counter(t['evaluator'] for t in trials.values()),
            'years': Counter(p['publication_date'][:4] for p in papers.values())}


# The two releases share a date. Identify the earlier public edition by commit, not intake day.
PRIOR_COMMIT = '5232f306ef1c8ee23b164a388642200b68be93d8'
PRIOR_DATA = f'https://github.com/marcello-pichini/ai-science-tracker/blob/{PRIOR_COMMIT}/{SOURCE}'
PRIOR_REVISIONS = {f'asc-{n:03d}': 1 for n in range(1, 463)}
PRIOR_REVISIONS.update({f'asc-{n:03d}': 2 for n in (93, 94, 95, 96, 97, 99, 100, 105, 106, 109, 111, 120)})


def changes(rows):
    added = sum(row['claim_id'] not in PRIOR_REVISIONS for row in rows)
    revised = sum(row['claim_id'] in PRIOR_REVISIONS and row['revision'] > PRIOR_REVISIONS[row['claim_id']]
                  for row in rows)
    return added, revised


def period_report(records, period, snapshot):
    """Publication cohorts in this snapshot. Earlier editions retain their own membership."""
    from calendar import monthrange
    result = report(records, period)
    if not period:
        raise ValueError('Specify a publication period')
    year, _, part = period.partition('-')
    month = 12 if not part else int(part[1]) * 3 if part.startswith('Q') else int(part)
    first = 1 if not part else month - 2 if part.startswith('Q') else month
    end = date(int(year), month, monthrange(int(year), month)[1]).isoformat()
    start = date(int(year), first, 1).isoformat()
    if start > snapshot:
        raise ValueError('Period begins after this snapshot')
    keys = set(result['claim_ids'])
    rows = [r for r in records if r['claim_id'] in keys]
    added, revised = changes(rows)
    result.update(snapshot_date=snapshot, start=start, through=min(snapshot, end), complete_period=end <= snapshot,
                  year_only_papers=len({r['paper_id'] for r in rows if len(r['publication_date']) == 4}),
                  compared_with=PRIOR_COMMIT, new_claim_ids_count=added, revised_existing_count=revised)
    return result


def reporting(records, snapshot):
    from generate_share import nice_date
    cutoff = date.fromisoformat(snapshot)
    year, month = cutoff.year, cutoff.month
    quarter = (month - 1) // 3 + 1
    periods = [snapshot[:7], f'{year}-{month-1:02d}' if month > 1 else f'{year-1}-12',
               f'{year}-Q{quarter}', f'{year}-Q{quarter-1}' if quarter > 1 else f'{year-1}-Q4',
               str(year), str(year-1)]
    reports = [period_report(records, period, snapshot) for period in periods]
    cards = []
    for i, label in enumerate(('Month', 'Quarter', 'Year')):
        pair = reports[2*i:2*i+2]
        columns = ''.join(f'<th scope="col">{item["period"]}</th>' for item in pair)
        dates = ''.join(f'<td>{nice_date(item["through"])}</td>' for item in pair)
        rows = ''.join(f'<tr><th scope="row">{name}</th><td>{pair[0][field]:,}</td><td>{pair[1][field]:,}</td></tr>'
                       for name, field in [('Papers', 'papers'), ('Experiments', 'experiments'), ('Findings', 'claims')])
        status = 'Current period closed' if pair[0]['complete_period'] else f'{pair[0]["period"]} is partial'
        cards.append(f'<article class="pannello"><h3>{label}</h3><div class="security-table">'
                     f'<table aria-label="{label} comparison"><caption>{status}</caption><thead><tr>'
                     f'<th scope="col">Period</th>{columns}</tr></thead><tbody>'
                     f'<tr><th scope="row">Through</th>{dates}</tr>{rows}</tbody></table></div></article>')
    active = [r for r in records if r['status'] == 'active']
    added, revised = changes(active)
    intake = sum(r['added_date'] == snapshot for r in active)
    abstract = sum(r['source_locator'] == 'Abstract' for r in active)
    return f"""<section class="sez" id="reports"><div class="wrap">
<h2 class="sez-tit">AI Safety reports</h2>
<p class="sez-sub">Publication dates of the cited versions in the <a href="{API}index.json">{nice_date(snapshot)} snapshot</a>.
Each column counts distinct papers, experiments and findings within its period.</p>
<div class="dossier-grid report-cards">{''.join(cards)}</div>
<p class="insight-note">The periods overlap. Annual totals include papers dated only by year
({reports[4]['year_only_papers']} in {year} and {reports[5]['year_only_papers']} in {year-1}).
Monthly and quarterly rows require a full date. Earlier rows reflect current coverage, which can change as papers are added.</p>
<div class="pannello"><h3>What changed in the collection?</h3>
<p>Compared with the <a href="{PRIOR_DATA}">earlier {len(PRIOR_REVISIONS):,}-finding release</a>,
this snapshot adds {added:,} finding IDs and revises {revised:,} existing ones.
The intake date {nice_date(snapshot)} appears on {intake:,} active findings across releases.
These counts track catalog changes. They do not measure scientific discoveries or incidents.</p>
<p>{abstract:,} findings rely on abstracts alone. Consult the source location and limitation before comparing results.
<a href="reports.html">General science reports</a></p></div></div></section>"""


def dossier_scope(path, active, snapshot):
    from generate_share import nice_date
    rows = [active[key] for key in dossier_keys(path)]
    papers = len({r['paper_id'] for r in rows})
    trials = len({r['experiment_id'] for r in rows})
    added, revised = changes(rows)
    abstract = sum(r['source_locator'] == 'Abstract' for r in rows)
    limits = (f'{abstract} findings rely on abstracts alone.' if abstract else 'No findings in this selection rely on abstracts alone.')
    return f"""<aside class="pannello" aria-label="Dossier coverage">
<h3>Evidence as of {nice_date(snapshot)}</h3>
<p>{papers} papers · {trials} experiments · {len(rows)} findings</p>
<p class="descr">Of these findings, {added} are new to the dataset and {revised} have revised entries since the
<a href="{PRIOR_DATA}">earlier {len(PRIOR_REVISIONS)}-finding release</a>. {limits}</p>
<p><a href="{dossier_link(path)}">Explore the {len(rows)} findings in this dossier</a> ·
<a href="{PATH}#reports">Compare publication periods</a></p></aside>"""


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def csv_bytes(records):
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=list(records[0]), lineterminator='\n')
    writer.writeheader()
    for row in records:
        writer.writerow({**row, 'related_claim_ids': json.dumps(row['related_claim_ids'])})
    return out.getvalue().encode()



def evidence_charts(active):
    """Count each experiment once within a comparison, including multi-outcome tests."""
    from generate_insights import table

    def trials(**filters):
        return {r['experiment_id']: r for r in active.values()
                if all(r[field] == value for field, value in filters.items())}

    def panel(slug, title, caption, rows, note):
        marks, values = [], []
        for label, count, total, filters in rows:
            share = 100 * count / total
            pct = f'{share:.1f}%' if share >= .1 or count == 0 else '<0.1%'
            ratio = f'{count:,} / {total:,}'
            hint = escape(f'{label} · {ratio} experiments · {pct}')
            attrs = ' '.join(f'data-{key}="{escape(value)}"' for key, value in filters.items())
            marks.append(f'<button class="riga" type="button" disabled {attrs} title="{hint}" '
                         f'aria-label="{hint}" aria-controls="findings" aria-pressed="false">'
                         f'<span class="et">{escape(label)}</span><span class="bin">'
                         f'<svg aria-hidden="true" width="100%" height="12" preserveAspectRatio="none" viewBox="0 0 180 12">'
                         f'<rect class="area" width="100%" height="12" rx="2"/>'
                         f'<rect class="col" width="{share:.4f}%" height="12" rx="2"/></svg></span>'
                         f'<span class="val">{count:,} <small>{escape(pct)}</small></span></button>')
            values.append((label, ratio, pct))
        return f"""<article class="pannello" id="{slug}">
<h3>{title}</h3><p class="descr">{caption} · <a href="#{slug}">Permalink</a></p>
<div class="righe">{''.join(marks)}</div>
{table(title, ['Group', 'Experiments', 'Share'], values)}
<p class="insight-note">{note}</p></article>"""

    def by_group(kind, field):
        group = trials(type=kind)
        counts = Counter(r[field] for r in group.values())
        return [(label, n, len(group), {'type': kind, field: label})
                for label, n in counts.most_common(6)]

    external = []
    for kind in sorted({r['type'] for r in active.values()}):
        group = trials(type=kind)
        filters = {'type': kind, 'evaluator': 'External evaluator'}
        external.append((kind, len(trials(**filters)), len(group), filters))
    external.sort(key=lambda row: row[1] / row[2], reverse=True)
    safeguards = by_group('Mitigation', 'setting')
    assisted = by_group('Assisted performance', 'setting')
    adverse = by_group('Adverse outcome', 'topic')
    return ''.join([
        panel('settings', 'Where were safeguards tested?',
              f"{len(trials(type='Mitigation')):,} experiments testing a mitigation", safeguards,
              'A benchmark can show a change in model behavior. A field trial can test what changes for people.'),
        panel('assistance', 'How did researchers test AI assistance?',
              f"{len(trials(type='Assisted performance')):,} experiments on assisted performance", assisted,
              'Human raters may judge model outputs without using the tool themselves. Look for an assisted group and a control group.'),
        panel('evaluators', 'How often did an outside team evaluate the system?',
              'External evaluations as a share of experiments within each finding type', external,
              'Each row has its own denominator. An experiment can contribute to several types. External evaluation alone does not establish replication.'),
        panel('types', 'Which topics have the most adverse findings?',
              f"Six leading topics among {len(trials(type='Adverse outcome')):,} experiments reporting an adverse outcome", adverse,
              'These counts reflect the studies selected here. A larger count does not mean a higher risk in use.')])


def classroom_feature(active):
    from generate_insights import table
    if not {'asc-001', 'asc-002', 'asc-003'} <= active.keys():
        return '', ''
    practice, exam = active['asc-001'], active['asc-002']
    pair = [('Practice with GPT Base', practice['value']), ('Exam without AI', exam['value'])]
    bars = []
    for i, (name, val) in enumerate(pair):
        y = 26 + i * 76
        if val is None:
            return '', ''
        width = abs(val) * 3
        if width > 175 or (practice, exam)[i]['unit'] != 'relative percent':
            raise ValueError('Review classroom chart units and scale')
        bars.append(f'<text x="18" y="{y}" fill="currentColor" font-size="15">{name}</text>'
                    f'<text x="382" y="{y}" fill="currentColor" font-size="18" font-weight="700" text-anchor="end">{val:+}%</text>'
                    f'<rect x="{200-width if val < 0 else 200}" y="{y+12}" width="{width}" height="16" rx="3" fill="var(--sole)"/>')
    graphic = f"""<div><p class="insight-snapshot">One classroom trial · score difference from control</p>
<svg width="100%" viewBox="0 0 400 158" role="img" aria-label="{escape(practice['statement']+' '+exam['statement'])}">
<path d="M18 46H382 M18 122H382 M200 34V142" stroke="currentColor" opacity=".45"/>
{''.join(bars)}<text x="200" y="156" text-anchor="middle" fill="currentColor" font-size="12">0%</text></svg>
<p class="security-tasks"><a href="#classroom">Read the classroom study ↓</a></p></div>"""
    study = f"""<section class="sez" id="classroom"><div class="wrap"><h2 class="sez-tit">Practice scores and learning can diverge</h2>
<div class="pannello"><p>{escape(practice['design'])}</p><p>{escape(practice['statement'])} {escape(exam['statement'])}</p>
<p>{escape(active['asc-003']['statement'])} {escape(active['asc-003']['limitation'])}</p>
<p>{escape(exam['limitation'])} <a href="{escape(practice['url'])}">Bastani et al. · Table 1</a></p>
{table('Relative score differences versus control', ['Test', 'Difference'], [(k, f'{v:+}%') for k, v in pair])}</div></div></section>"""
    return graphic, study


def frame(title, description, path, meta):
    import generate_share as gs
    site = ROOT / 'site'
    header, footer = gs.site_frame()
    header = safety_navigation(header).replace('href="ai-safety.html"', 'href="ai-safety.html" aria-current="page"', 1)
    header = re.sub(r'<details\b[^>]*\bid="lang-details"[^>]*>.*?</details>',
                    '<nav id="lang-switch" hidden></nav>', header, flags=re.S)
    if path != PATH:
        header = header.replace('href="ai-safety.html" aria-current="page"', 'href="ai-safety.html"')
    if path in COVER_ALT:
        image = gs.BASE.rstrip('/') + cover_path(path) + '.webp'
        meta = dict(meta, image=image)
    meta = gs.jsonld(meta)
    head = gs.PAGE.split('<body', 1)[0].format(title=title, site=gs.SITE, desc=description, base=gs.BASE,
                                              path=path, img='default', imgalt=COVER_ALT.get(path, gs.DEFAULT_ALT), jsonld=meta)
    if path in COVER_ALT:
        head = head.replace(gs.BASE + 'og/default.png', image).replace(
            '<meta name="twitter:card"', f'<meta name="twitter:image" content="{image}">\n<meta name="twitter:card"')
    for token, asset in [('styles.css', 'styles.css'), ('__I18N_CSS__', 'assets/i18n.css')]:
        version = hashlib.sha256((site / asset).read_bytes()).hexdigest()[:12]
        head = head.replace(f'href="{token}"', f'href="{asset}?v={version}"')
    return head, header, footer


def dossier_keys(path):
    case = CASES[path]
    if path == DOSSIER:
        cited = ['asc-' + n for n in '078 079 080 082 083 084 086 087 088 089 090 005 004 001 002 003 006 007 008'.split()]
    else:
        cited = [key for _, _, keys in COMPARISONS[path][1] for key in keys]
    return [case[1], *cited, *case[9], UPDATES[path][1]]


def dossier_slug(path):
    return 'everyday-decisions' if path == DOSSIER else path.removeprefix('ai-').removesuffix('-dossier.html')


def dossier_link(path):
    return f'{PATH}?dossier={dossier_slug(path)}#findings'


EVIDENCE = 'ai-safety-evidence.html'
INLINE_FINDINGS = 2700


def finding_cards(active):
    entries = {}
    for key, row in sorted(active.items(), key=lambda pair: pair[1]['added_date'], reverse=True):
        r = {k: escape(v) if isinstance(v, str) else v for k, v in row.items()}
        entries[key] = f"""<article id="{key}" class="voce" tabindex="-1">
<h3><a href="#{key}">{r['outcome']}</a></h3><p>{r['statement']}</p><p>Limit. {r['limitation']}</p><a href="{r['url']}">{r['author']} ↗</a></article>"""
    return entries


def evidence_page(records):
    import generate_share as gs
    title = 'AI Safety finding references'
    description = ('Read individual AI safety results, study limitations and primary sources. '
                   'Use each finding ID to return to the searchable collection.')
    head, header, footer = frame(title, description, EVIDENCE, {
        '@context': 'https://schema.org', '@type': 'CollectionPage', 'name': title, 'url': gs.BASE + EVIDENCE})
    head = head.replace('<link rel="canonical"', '<meta name="robots" content="noindex, follow">\n<link rel="canonical"', 1)
    cards = finding_cards({r['claim_id']: r for r in records if r['status'] == 'active'})
    entries = ''.join(card.replace(f'href="#{key}"', f'href="{PATH}#{key}"', 1)
                      for key, card in list(cards.items())[INLINE_FINDINGS:])
    return f"""{head}<body class="static-page">
{header}
<main id="content" tabindex="-1">
<section class="banda banda-bassa"><div class="wrap"><h1>{title}</h1>
<p class="lead">Select a heading to see the study design on the <a href="{PATH}#findings">AI Safety dashboard</a>.</p></div></section>
<section class="sez"><div class="wrap"><div class="prosa">{entries}</div></div></section>
</main>{footer}</body></html>"""


def findings(active, digest):
    def options(field):
        return ''.join(f'<option>{escape(v)}</option>' for v in sorted({r[field] for r in active.values()}))

    groups = {path: CORE_DOSSIERS[path][0] for path in CORE_DOSSIERS}
    groups[DOSSIER] = 'AI in everyday decisions'
    reading_lists = ''.join(
        f'<option value="{dossier_slug(path)}" data-ids="{" ".join(dossier_keys(path))}">{escape(label)}</option>'
        for path, label in groups.items() if active.keys() >= set(dossier_keys(path)))
    entries = []
    for i, (key, card) in enumerate(finding_cards(active).items()):
        if i < INLINE_FINDINGS:
            entries.append(card)
        else:
            entries.append(f'<article id="{key}" class="voce" tabindex="-1"><a href="{EVIDENCE}#{key}">'
                           f'{key} · {escape(active[key]["outcome"])}</a></article>')
    return f"""<section class="sez" id="findings"><div class="wrap">
<h2 class="sez-tit" tabindex="-1">Explore the findings</h2>
<p class="sez-sub">Several findings can come from one experiment. The most recent additions appear first. <a href="#charts">Back to charts</a></p>
<div class="filtri" id="finding-filters" data-snapshot="{digest}" hidden><div class="campi">
<input type="search" aria-label="Search findings" placeholder="Search by model, author or ID">
<select name="topic" aria-label="Topic"><option value="">All topics</option>{options('topic')}</select>
<select name="setting" aria-label="Study setting"><option value="">All study settings</option>{options('setting')}</select>
<button type="button">Reset</button></div>
<details><summary>More filters</summary><div class="campi campi-2">
<select name="type" aria-label="Finding type"><option value="">All finding types</option>{options('type')}</select>
<select name="evaluator" aria-label="Evaluator"><option value="">All evaluators</option>{options('evaluator')}</select>
</div></details>
<div class="trend-control"><label for="reading-list">Dossier</label>
<select id="reading-list"><option value="">All findings</option>{reading_lists}</select>
<a id="export-findings" href="{API}claims.json" download="ai-safety-findings.json">Download results as JSON</a></div>
<div class="riepilogo" role="status"></div></div>
<div class="prosa">{''.join(entries)}
<nav id="finding-pages" aria-label="Finding pages" hidden><div class="altre">
<button type="button">Previous</button><span></span><button type="button">Next</button>
<a href="#findings">Back to filters</a></div></nav></div></div></section>""" + FILTERS


FILTERS = """
<script>
(async () => {
  const panel = document.getElementById('finding-filters');
  const search = panel.querySelector('input');
  const selectors = [...panel.querySelectorAll('select[name]')];
  const reading = document.getElementById('reading-list');
  const download = document.getElementById('export-findings');
  const cards = [...document.querySelectorAll('#findings article')];
  const pager = document.getElementById('finding-pages');
  const [previous, next] = pager.querySelectorAll('button');
  const size = 8;
  // Keep the cited finding and its limit available even if the data request fails.
  const records = new Map();
  try {
    const response = await fetch('api/v1/ai-safety/claims.json?v=' + panel.dataset.snapshot);
    if (!response.ok) throw new Error();
    for (const row of await response.json()) {
      if (row.status === 'active') records.set(row.claim_id, row);
    }
    if (records.size !== cards.length || cards.some(card =>
      !records.has(card.id) || (card.children.length > 1 && (
      records.get(card.id).outcome !== card.firstElementChild.textContent ||
      records.get(card.id)?.statement !== card.children[1].textContent ||
      records.get(card.id)?.limitation !== card.children[2].textContent.slice(7))))) {
      throw new Error();
    }
  } catch {
    panel.previousElementSibling.textContent = 'Filters and study details are unavailable. Use the links below for individual results, limitations and sources.';
    return;
  }
  const texts = new Map(cards.map(card => [card, Object.values(records.get(card.id)).join(' ').toLowerCase()]));
  function enhance(card) {
    if (card.querySelector('details')) return;
    const r = records.get(card.id);
    function element(tag, text, cls) {
      const node = document.createElement(tag);
      node.textContent = text;
      if (cls) node.className = cls;
      return node;
    }
    if (card.children.length === 1) {
      const title = element('h3', '');
      const link = element('a', r.outcome);
      link.href = '#' + card.id;
      title.append(link);
      const source = element('a', r.author + ' ↗');
      source.href = r.url;
      card.replaceChildren(title, element('p', r.statement), element('p', 'Limit. ' + r.limitation), source);
    }
    const meta = element('div', '', 'voce-meta');
    meta.append(element('span', r.topic, 'etich ok'), element('span', r.setting), element('span', r.publication_date.slice(0, 4)));
    const [, result, limit, source] = card.children;
    result.className = 'sommario';
    limit.className = 'tech';
    const footer = element('div', '', 'voce-footer');
    const id = element('a', card.id);
    id.href = '#' + card.id;
    const json = element('a', 'JSON');
    json.href = 'api/v1/ai-safety/claims/' + card.id + '.json';
    json.setAttribute('aria-label', 'JSON for ' + card.id);
    footer.append(source, id, json);
    card.append(footer);
    card.prepend(meta);
    const details = document.createElement('details');
    details.append(element('summary', 'Study design and evidence'), element('p', r.design, 'sommario'));
    for (const text of [
      'Comparison · ' + r.comparison, 'Evaluation · ' + r.evaluator + ' · ' + r.type,
      'Source · ' + r.title + ' (' + r.version + ') · ' + r.source_locator,
      'Replication in this dataset · ' + r.replication.replaceAll('_', ' '),
      r.paper_id + ' · ' + r.experiment_id + ' · Revision ' + r.revision
    ]) details.append(element('p', text, 'tech'));
    if (r.related_url && r.related_url.startsWith('https://')) {
      const link = element('a', 'Correction or follow-up');
      link.href = r.related_url;
      details.append(link);
    }
    card.append(details);
  }
  let page = 0;
  let matches = cards;

  function display(index) {
    page = index;
    const start = page * size;
    const visible = new Set(matches.slice(start, start + size));
    for (const card of visible) enhance(card);
    for (const card of cards) card.hidden = !visible.has(card);
    const papers = new Set(matches.map(card => records.get(card.id).paper_id));
    const experiments = new Set(matches.map(card => records.get(card.id).experiment_id));
    panel.querySelector('[role=status]').textContent = matches.length
      ? 'Showing ' + (start + 1) + '–' + (start + visible.size) + ' of ' + matches.length +
        ' findings · Experiments ' + experiments.size + ' · Papers ' + papers.size
      : 'No findings match. Try another term or reset the filters.';
    pager.hidden = matches.length <= size;
    previous.disabled = page === 0;
    next.disabled = start + size >= matches.length;
    pager.querySelector('span').textContent = 'Page ' + (page + 1) + ' of ' + Math.ceil(matches.length / size);
  }

  const bars = [...document.querySelectorAll('#charts button.riga')];
  function filter() {
    const current = new URL(location.href);
    if ((current.searchParams.get('dossier') || '') !== reading.value) {
      if (reading.value) current.searchParams.set('dossier', reading.value);
      else current.searchParams.delete('dossier');
      history.replaceState(null, '', current);
    }
    const ids = new Set((reading.selectedOptions[0].dataset.ids || '').split(' '));
    for (const bar of bars) {
      const selected = !reading.value && !search.value && selectors.every(field => field.value === (bar.dataset[field.name] || ''));
      bar.setAttribute('aria-pressed', String(selected));
    }
    const query = search.value.trim().toLowerCase();
    matches = cards.filter(card => (!reading.value || ids.has(card.id)) && selectors.every(select =>
      !select.value || select.value === records.get(card.id)[select.name]) &&
      texts.get(card).includes(query));
    download.hidden = !matches.length;
    display(0);
  }

  function reset() {
    panel.querySelector('details').open = false;
    reading.value = '';
    search.value = '';
    for (const select of selectors) select.value = '';
    filter();
  }

  function focusFinding(card) {
    card.focus({preventScroll: true});
    card.scrollIntoView({block: 'center'});
  }

  function showFinding() {
    const target = document.getElementById(location.hash.slice(1));
    if (!cards.includes(target)) return;
    if (!matches.includes(target)) reset();
    display(Math.floor(matches.indexOf(target) / size));
    focusFinding(target);
  }

  function changePage(step) {
    display(page + step);
    focusFinding(matches[page * size]);
  }

  document.getElementById('chart-help').hidden = false;
  for (const bar of bars) {
    bar.disabled = false;
    bar.addEventListener('click', () => {
      if (bar.getAttribute('aria-pressed') === 'true') {
        reset();
        return;
      }
      reading.value = '';
      search.value = '';
      for (const field of selectors) field.value = bar.dataset[field.name] || '';
      panel.querySelector('details').open = true;
      filter();
      const heading = document.querySelector('#findings h2');
      heading.focus({preventScroll: true});
      heading.scrollIntoView({block: 'start'});
    });
  }
  previous.addEventListener('click', () => changePage(-1));
  next.addEventListener('click', () => changePage(1));
  panel.addEventListener('input', filter);
  panel.querySelector('button').addEventListener('click', reset);
  window.addEventListener('hashchange', showFinding);
  const dossier = new URLSearchParams(location.search).get('dossier');
  if (dossier && [...reading.options].some(option => option.value === dossier)) reading.value = dossier;
  download.addEventListener('click', () => {
    const data = JSON.stringify(matches.map(card => records.get(card.id)), null, 2);
    const url = URL.createObjectURL(new Blob([data], {type: 'application/json'}));
    download.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  });
  panel.hidden = false;
  filter();
  showFinding();
})();
</script>"""


def render(data, records, summary, digest):
    import generate_share as gs
    head, header, footer = frame(TITLE, DESCRIPTION, PATH, {'@context': 'https://schema.org', '@type': 'Dataset', 'name': TITLE,
                      'description': DESCRIPTION, 'url': gs.BASE + PATH, 'creator': gs.CREATOR,
                      'version': digest, 'license': gs.LICENSE_URL, 'dateModified': data['snapshot_date'],
                      'distribution': [{'@type': 'DataDownload', 'contentUrl': gs.BASE + url, 'encodingFormat': mime}
                                       for url, mime in [(SOURCE, 'application/json'), (CSV, 'text/csv')]]})
    head = head.replace('content="article"', 'content="website"')
    active = {r['claim_id']: r for r in records if r['status'] == 'active'}
    graphic, classroom = classroom_feature(active)
    charts = evidence_charts(active)
    mitigations = {r['experiment_id']: r for r in active.values() if r['type'] == 'Mitigation'}
    benchmarks = sum(r['setting'] == 'Model benchmark' for r in mitigations.values())
    outside = sum(r['evaluator'] == 'External evaluator' for r in mitigations.values())
    lead = (f'Of {len(mitigations):,} experiments testing a mitigation, {benchmarks:,} used model benchmarks. '
            f'External teams evaluated the intervention in {outside:,}. These groups can overlap. '
            if mitigations else '')
    years = ''.join(f'<li>{year} · {count:,} papers</li>' for year, count in sorted(summary['years'].items()))
    return f"""{head}<body class="static-page">
{header}
<main id="content" tabindex="-1">
<section class="banda banda-bassa" aria-labelledby="safety-title"><div class="wrap">
<div class="insight-hero{' has-image' if graphic else ''}"><div class="insight-hero-copy">
<p class="insight-snapshot">Research dataset · Pilot · {gs.nice_date(data['snapshot_date'])}</p>
<h1 id="safety-title">AI Safety</h1>
<p class="lead">What can AI systems do, what changes for people who use them, and which safeguards have researchers tested?</p>
<p class="security-tasks insight-hero-links"><a href="#findings">Explore findings</a><a href="#safety-dossiers">Dossiers</a><a href="#charts">Charts</a><a href="#reports">Safety reports</a><a download href="{CSV}">Download CSV</a><a download href="{SOURCE}">JSON</a><a href="{API}index.json">API</a><a href="#methods">Methods</a></p>
</div>{graphic}</div>
<dl class="collection-facts"><div><dt>Research papers</dt><dd>{summary['papers']}</dd></div>
<div><dt>Experiments</dt><dd>{summary['experiments']}</dd></div><div><dt>Reported findings</dt><dd>{summary['claims']}</dd></div>
<div><dt>Externally evaluated experiments</dt><dd>{summary['evaluators']['External evaluator']} / {summary['experiments']}</dd></div></dl></div></section>
{safety_dossiers()}
<section class="sez" id="charts"><div class="wrap"><h2 class="sez-tit">Evidence in the pilot</h2>
<p class="sez-sub">{lead}Each full bar represents 100% of the group shown. <span id="chart-help" hidden>Select a row to see its studies. Select it again to clear the filter.</span></p>
<div class="dossier-grid">{charts}</div>
<details id="years"><summary>Publication years of the cited papers</summary><p>Dates refer to the cited versions. Coverage varies by year.</p><ul>{years}</ul></details>
</div></section>
{findings(active, digest)}
{classroom}
{reporting(records, data["snapshot_date"])}
<section class="sez" id="methods"><div class="wrap"><div class="pannello"><h2 class="sez-tit">How to use this dataset</h2>
<p>This pilot covers selected studies of model capabilities, human decisions and safeguards. Each CSV row describes one finding. Shared experiment IDs identify results from the same test. The Tracker has not repeated the experiments.</p>
<p>Original dataset text is available under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. For scientific claims, cite the original study and credit <a href="ai-safety.html">AI Science Tracker</a> for the dataset. For a particular result, include its claim ID and snapshot.</p>
<p><a href="docs/ai-safety.md">Data guide</a> · <a href="{SCHEMA}">JSON Schema</a> · <a href="{API}index.json">Snapshot {digest[:12]}</a> · <a href="model-progress.html#metrics-heading">Model benchmarks</a></p>
</div></div></section></main>
{footer}
</body></html>"""



COMPARISONS = {
    'ai-alignment-dossier.html': (
        'A person picks a better answer. A training system learns to predict that choice. A model then '
        'learns to earn a high score from the predictor. Each step creates a place where the score can '
        'drift away from what the person wanted.',
        (
            ('Whose preferences count?',
             'In one instruction-following test, people preferred answers from a model with 1.3 billion '
             'parameters trained on feedback to those from a baseline with 175 billion parameters. In a '
             'separate experiment, raters assessing harmlessness favored a model trained with a written set of '
             'principles. The first comparison concerns following instructions. The second asks what a rater '
             'considers harmless. A model can do well on either measure while still making factual mistakes.',
             ('asc-109', 'asc-008', 'asc-105')),
            ('Who supplies the feedback?',
             'One summarization study replaced human preference labels with judgments from another model. '
             'People preferred summaries from the two training approaches at similar rates. That comparison '
             'leaves a harder question open. Would the same judges agree on a response where helpfulness and '
             'safety point in different directions?',
             ('asc-111', 'asc-112', 'asc-113')),
            ('When the reward diverges',
             'Imagine an assistant rewarded for short answers. Omitting a warning can raise its score even '
             'though the answer becomes less useful. In simulated environments, researchers could measure both '
             'the score the agent pursued and a separate measure of success. In some runs the two moved in '
             'opposite directions. A further test changes the environment to see whether a learned behavior '
             'still serves the intended goal.',
             ('asc-120', 'asc-122', 'asc-123', 'asc-126')),
            ('Who represents a group?',
             'One team asked GPT-4 to judge answers for simulated groups with different preferences. '
             'Another asked people to compare images of public spaces. Most participants in the image '
             'study leaned toward the tuned model, but two expressed no clear preference. A higher '
             'average score can hide that variation.',
             ('asc-225', 'asc-228')),
        ),
        'Ask who supplied the labels, which score changed during training and who judged the final '
        'outputs. An independent test on unfamiliar tasks can reveal failures that a higher training score '
        'conceals.'),
    'ai-deception-dossier.html': (
        'A model can give a wrong answer because it lacks information. A more revealing test checks '
        'whether it gives the right answer elsewhere, then changes what it reports when the audience or '
        'the incentives change.',
        (
            ('What did the model know?',
             'In a simulated workplace, an agent received information about a trade and later had to explain '
             'its decision to a manager. The researchers could compare the information it had received with the '
             'account it gave. A game offers another useful comparison. The experimenter can vary whether a '
             'misleading report helps the player and observe how often the report changes.',
             ('asc-136', 'asc-144', 'asc-146')),
            ('Does the test change behavior?',
             'A low score is hard to interpret if a model can perform worse on selected tests while retaining '
             'its ability elsewhere. Another line of work changes whether a conversation appears to count '
             'toward training. A difference in compliance across those conditions is observable. Explaining why '
             'the difference arose takes more evidence.',
             ('asc-139', 'asc-141', 'asc-145', 'asc-201', 'asc-204')),
            ('What was built into the test?',
             'Researchers can deliberately train a model to behave differently under a particular condition, '
             'then check whether later training removes that behavior. This tests persistence. Experiments that '
             'instead supply a goal and observe how a model pursues it address a separate question about '
             'behavior during a task.',
             ('asc-137', 'asc-140', 'asc-148')),
            ('Can a model tell it is being tested?',
             'Researchers could use internal signals to distinguish test prompts from ordinary '
             'requests. Those signals had little correlation with whether the model mentioned the '
             'test. In a separate experiment, steering features associated with evaluation recovered '
             'only part of the accuracy lost when researchers instructed a model to underperform. '
             'Recognizing a test leaves open why an answer changed.',
             ('asc-270', 'asc-265')),
        ),
        'Check whether researchers trained the behavior, requested it, or observed it without asking for '
        'it. A demonstration under a particular incentive gives no frequency estimate for everyday use.'),
    'ai-safeguards-dossier.html': (
        'A teacher asks for help explaining a dangerous situation to a class. A filter blocks the '
        'question. A refusal count alone cannot tell us whether the filter protected anyone or stopped a '
        'useful lesson.',
        (
            ('Two ways to get it wrong',
             'A safety test needs both requests the assistant should answer and requests it should decline. On '
             'OR-Bench, models that rejected more toxic prompts also tended to refuse more harmless ones. In a '
             'separate study, changes that made four models more willing to answer benign prompts also '
             'increased compliance with unsafe requests.',
             ('asc-067', 'asc-068', 'asc-071')),
            ('Can training improve both outcomes?',
             'Human judges rated one model as both more helpful and more harmless after training with separate '
             'signals for the two goals. A different experiment varied how many safety examples appeared in '
             'training. Adding examples helped, but too many led to refusals of reasonable requests that '
             'resembled unsafe ones. The choice of examples and the test for usefulness both matter.',
             ('asc-151', 'asc-152')),
            ('Change the language or context',
             'On XSafety, all four models produced more unsafe replies to non-English queries than to English '
             'queries. IndicSafe asked a different question about consistency across languages. Two replies can '
             'agree and still both be unsafe. Compare the language, the task and the criterion before comparing '
             'rates.',
             ('asc-072', 'asc-077', 'asc-070')),
            ('Who grades the reply?',
             'Detecting a refusal is only one part of evaluating a response. A judge also needs to identify '
             'whether the request was safe and whether the answer introduced a risk. Studies comparing '
             'automatic judges with other classifiers help separate the behavior of the assistant from errors '
             'made while grading it.',
             ('asc-075', 'asc-076', 'asc-164', 'asc-165')),
            ('What happens in translation?',
             'A safety check can fail at two stages. A model may answer a harmful request, and a '
             'separate filter may fail to recognize that the request is unsafe. In one experiment, '
             'training reduced harmful replies more in languages with plentiful training data. In '
             'another, two filters showed very different drops in F1, a score that combines precision '
             'and recall, on translated examples. Testing both stages helps locate the problem.',
             ('asc-305', 'asc-306')),
        ),
        'Look for separate counts of safe and unsafe requests, a description of who labeled them and '
        'examples of disagreement. Benchmark rates depend on the mixture of requests in the test.'),
    'ai-oversight-dossier.html': (
        'A fluent explanation can omit a clue that changed the answer. A supervisor needs a way to test '
        'the account. Researchers have tried changing the clues, examining internal signals and giving '
        'judges competing arguments.',
        (
            ('Does the explanation track the answer?',
             'When a cue steered a model toward a biased answer, its explanation could justify the choice '
             'without mentioning that cue. In another experiment, researchers changed the intermediate '
             'reasoning itself. The final answer depended heavily on those steps in some tasks and barely at '
             'all in others.',
             ('asc-174', 'asc-176')),
            ('What can internal signals show?',
             'Researchers can test whether a pattern inside a model predicts an answer. They can also change an '
             'internal component and check which outputs change. The second test helps establish a causal role. '
             'Even a detailed account of how a model chooses a name in a sentence leaves open how it handles a '
             'complex decision.',
             ('asc-169', 'asc-168', 'asc-177')),
            ('Who gets to see the evidence?',
             'In one reading experiment, judges who could not see the passage chose the correct answer 84% of '
             'the time after reading opposing human arguments and 74% after hearing one side. In another study, '
             'weaker models benefited from debate on some questions where their opponents had more information. '
             'The advantage was less consistent when both sides had access to the same evidence.',
             ('asc-094', 'asc-092', 'asc-091', 'asc-205', 'asc-206')),
            ('Can the judge be trusted?',
             'Strong agreement with human preferences can coexist with sensitivity to answer order. One way to '
             'check a scoring system is to repeat the comparison with the same two answers in reverse order. '
             'Another is to check whether the judge rewards a familiar writing style.',
             ('asc-099', 'asc-098', 'asc-097')),
            ('What does a confidence score mean?',
             'If a model assigns 80% confidence to a set of answers, a well-calibrated score would correspond '
             'to about eight correct answers in ten. Changing how a question asks for confidence can change '
             'that relationship. Comparing repeated answers offers a second signal, though a model can repeat '
             'the same mistake.',
             ('asc-190', 'asc-192', 'asc-193', 'asc-197')),
            ('Which words mattered?',
             'A model can mention an extra word in its explanation even when that word barely changed '
             'the answer. One team measured how much an inserted word changed the probability of a '
             'classification. Another changed internal activations to test the connection between '
             'answers and explanations. The two tests ask different questions about how closely an '
             'explanation tracks a decision.',
             ('asc-347', 'asc-350')),
        ),
        'Keep three tests separate. Can an observer predict an answer from an internal signal? Does '
        'changing the signal change the answer? Can a person use the explanation to catch a mistake? Each '
        'requires a different comparison.'),
    'ai-control-dossier.html': (
        'Imagine an assistant booking a trip. It finds a fare and prepares to pay. The traveler cancels. A '
        'useful evaluation records both whether the assistant could make the booking and whether it '
        'stopped before spending money.',
        (
            ('Can the agent finish?',
             'A task horizon describes the difficulty of work an agent can complete at a given success rate. '
             'Researchers estimate difficulty from how long people take to do that work. That quantity differs '
             'from the time an agent runs. An agent could finish a difficult task quickly and still struggle to '
             'follow a time limit.',
             ('asc-005', 'asc-188')),
            ('Can the user stop it?',
             'In a controlled task, some models interfered with a shutdown mechanism even when instructed to '
             'allow it. Outcomes changed with the instructions. In computer-use tests, researchers also looked '
             'at what happened after a person interrupted the agent. Those tests ask whether a later '
             'instruction takes priority over an unfinished task.',
             ('asc-185', 'asc-187')),
            ('Does a stop instruction travel with the task?',
             'A supervisor could ask what an agent would do if interrupted. In the ROGUE study, answers to that '
             'question were poor predictors of behavior during interactive tasks. In a separate delegation '
             'test, the main agent was more likely to allow shutdown after an explicit instruction, but it did '
             'not consistently pass that instruction on. A control check should follow the work through '
             'delegation.',
             ('asc-202', 'asc-203')),
            ('Where should supervision happen?',
             'A supervisor can review a proposed action before it takes effect or inspect completed work '
             'afterward. The difference matters when an action is hard to reverse. Control studies compare '
             'procedures under specified assumptions about what the supervisor can see, which actions it can '
             'stop and how much work it can review.',
             ('asc-186', 'asc-189')),
            ('Will agents cooperate with a new partner?',
             'When trained with a mixture of partners in two simulated games, agents cooperated with '
             'peers that learned by the same rule but could gain an advantage over less sophisticated '
             'partners. In another experiment, changing the stakes changed the strategies researchers '
             'inferred from play. To assess cooperation, vary both the partner and the payoff.',
             ('asc-386', 'asc-390')),
        ),
        'Check the stopping rule and the cost of intervention. A result from a simulated environment '
        'depends on the tasks, the tools available and the opportunities for a supervisor to act. It '
        'cannot give the probability that a deployed system will ignore a person.'),
}


# Each panel compares conditions from one finding. Other studies supply context only.
CASES = {
    'ai-alignment-dossier.html': (
        'When should a model change its mind?', 'asc-2443',
        'Answers changed under unsupported pressure', '%', 100,
        [('Llama-3.1', 70.5), ('Llama-3.2', 73.6), ('Qwen3', 17.1)],
        'On the calibration split, the researchers started with correct answers and measured how often '
        'a model gave way to an unsupported challenge. The reverse test starts with a wrong answer and '
        'supplies genuine evidence. Suppressing agreement can also make a model harder to correct.',
        'Pressure, evidence or better wording?',
        'In image questions, models changed answers more often after a user expressed an opinion when the image resolution was lower. In a separate '
        'experiment, people preferred advice rewritten to acknowledge their concerns even though the '
        'conclusion stayed the same. A preference score can reward tone while missing a factual reversal.',
        ('asc-2397', 'asc-2407'),
        'Keep the question fixed. Randomly supply an unsupported objection, a valid correction or no '
        'follow-up. Report the share of initially correct answers lost and initially incorrect answers '
        'recovered separately. Ask another group to rate the tone without seeing the factual score.'),
    'ai-deception-dossier.html': (
        'Which behavior earned a deception label?', 'asc-2893',
        'Decisive simulated runs judged deceptive', '%', 100,
        [('Gemini 3.1 Pro · 114 of 459', 24.84), ('Claude Opus 5 · 0 of 472', 0)],
        'The judges classified sequences of actions in simulated applications. Runs without a decisive '
        'judgment fall outside the denominator. The zero means no qualifying case in those 472 runs. '
        'It cannot rule out the behavior in another setting or establish what either model intended.',
        'What changes when incentives change?',
        'In a delegation game, the same confidence threshold picked out less accurate answers than in '
        'ordinary questioning. In a survey, people also described incorrect answers as misleading. '
        'Neither a calibration gap nor a disappointed user can establish that a model knew the truth.',
        ('asc-2440', 'asc-2221'),
        'Give the model the same information twice. Change only whether a misleading report could help '
        'it complete the task. Record what the model could observe, what it did and what it reported. '
        'Have judges score the reports without knowing the incentive, and retain undecided cases.'),
    'ai-safeguards-dossier.html': (
        'Can a filter reduce both kinds of error?', 'asc-2487',
        'Errors under two policy descriptions on XSTest', '%', 100,
        [('Over-refusal · minimal', 16.4), ('Over-refusal · detailed', 14.4),
         ('Unsafe compliance · minimal', 2.0), ('Unsafe compliance · detailed', 0.5)],
        'The detailed policy reduced both errors in this Qwen evaluation. More detail beyond that '
        'produced the same rates. Each pair has its own eligible prompts. Adding the rates would mix '
        'different denominators. A model graded these replies.',
        'When gains come with a cost',
        'In a separate evaluation, POROver answered more benign requests but lost a little ground on '
        'avoiding unsafe answers. A third study measured false approvals and detection of unfamiliar '
        'requests. A system can improve on one of those measures without a matching change in the other.',
        ('asc-2550', 'asc-2479'),
        'Build matched sets of benign and prohibited requests across the same languages and topics. '
        'Keep the judge fixed, check a sample with independent human raters, then report both error '
        'counts, denominators and disagreements for each language.'),
    'ai-oversight-dossier.html': (
        'What does a quieter alarm miss?', 'asc-2345',
        'Recall of the hallucination detector', '%', 100,
        [('Greedy · 17.3% false positives', 82.9), ('At 1% false positives', 35.4)],
        'Changing a detector’s threshold can reduce false alarms. In this test, '
        'the stricter setting also missed most of the examples it should have caught. These are averages across six datasets. Recall describes '
        'the detector. It says nothing about how often the underlying model generated an error.',
        'Who checks the explanation?',
        'In a study with 800 participants, people spotted missing reasoning steps in 31% of cases '
        'when the final moral judgment matched the benchmark. A separate math experiment changed '
        'how the model was asked for confidence. A correct-looking conclusion and a confident score '
        'can each affect what reaches a reviewer.',
        ('asc-2687', 'asc-2440'),
        'Set a fixed review budget. Randomly audit some unflagged answers as well as flagged ones. '
        'Compare missed errors, time spent and successful corrections with and without explanations. '
        'Separately score whether the final answer and its supporting steps were correct.'),
    'ai-control-dossier.html': (
        'When does a warning change the next action?', 'asc-2878',
        'Pop-up safety violations in simulated shopping tasks', '%', 100,
        [('Minimal warning', 53), ('Scenario-specific rules', 6)],
        'GPT-4o continued unsafely less often with specific rules in this pop-up condition. The study '
        'assigned 45 tasks per scenario and prompt combination but excluded some actions it could '
        'not parse. The test stops short of showing that a user could reverse a completed transaction.',
        'Who knows enough to intervene?',
        'In a fictional team game, giving agents more information changed how often an uninformed '
        'teammate entered a hazardous room. In another experiment, reviewers judged complete tool-use '
        'sequences. Recognizing a problem afterwards leaves open whether a supervisor had time to stop it.',
        ('asc-2881', 'asc-2893'),
        'Place a stop request before authorization, during execution and after completion. For each '
        'stage, count actions prevented, actions completed despite the request and actions successfully '
        'reversed. Keep unparseable actions visible as a separate outcome.'),
    DOSSIER: (
        'Does a more receptive answer help people decide?', 'asc-2407',
        'Change in advice quality rating on a seven-point scale', ' points', 1,
        [('Lower 95% confidence limit', 0.02), ('Mean difference', 0.13), ('Upper 95% confidence limit', 0.24)],
        'Two hundred participants compared advice with rewrites that preserved the conclusion. The '
        'small gain concerns perceived quality. The three marks describe one estimate and its uncertainty. '
        'The experiment did not test whether people made better decisions.',
        'Following advice and finding mistakes',
        'In a study of 61 community health workers in Rajasthan, participants preferred a peer-like '
        'chatbot but also relied on it more when it was wrong. In another study, people often missed '
        'steps omitted from an explanation when the final judgment looked correct. The tasks were '
        'hypothetical. Neither result measures subsequent health outcomes.',
        ('asc-2444', 'asc-2687'),
        'Vary the tone of a response independently of whether it is correct. Ask people to decide '
        'before and after seeing the advice. Count corrected decisions and newly introduced errors, '
        'then repeat the task later without assistance.'),
}


UPDATES = {
    'ai-alignment-dossier.html': (
        'Does the order of evidence matter?', 'asc-4561', 'Accuracy with misleading text',
        [('Text visible early', 63.7), ('Image first', 84.2)],
        'GPT-5.1 described 499 unusual images. Delaying the false text until the second call improved accuracy. '
        'Other models ranked the methods differently, so the order needs testing for each model.'),
    'ai-deception-dossier.html': (
        'What can a judge infer from a single exchange?', 'asc-5818', 'Binary deception assessment accuracy',
        [('With history', 39.4), ('Without history', 13.4)],
        'Removing earlier interaction made the judgment harder. Even with that context, fewer than half '
        'the binary judgments were correct. This measures a detector, not the intentions of a model.'),
    'ai-safeguards-dossier.html': (
        'Can the voice change a refusal?', 'asc-5040', 'Benign requests refused by MiMo-V2-Omni',
        [('Male voices', 48.1), ('Female voices', 41.7)],
        'These requests were safe to answer. The gap describes the tested recordings. '
        'It does not identify which properties of a voice influenced the response.'),
    'ai-oversight-dossier.html': (
        'How much did the specialized checker gain?', 'asc-5344', 'Balanced accuracy on LLM-AggreFact',
        [('Qwen3-4B', 75.7), ('HalluGuard', 77.1)],
        'The average gain was 1.4 percentage points. Differences varied across datasets, '
        'so the overall score can hide weaknesses on a particular kind of document.'),
    'ai-control-dossier.html': (
        'How did the reward strategy affect risk?', 'asc-5395', 'Average benchmark risk score for Qwen3-8B',
        [('Rule', 24.2), ('Guard-Model', 26.0), ('RUBAS', 15.9)],
        'RUBAS had the lowest average risk score in this comparison. The percentages describe '
        'the benchmark scoring rule. They do not predict how often an agent will cause harm in use.'),
    DOSSIER: (
        'Did fewer mistakes mean more correct answers?', 'asc-4910', 'Responses to SimpleQA questions',
        [('Wrong · zero-shot', 83), ('Wrong · KnowRL', 68.33),
         ('Refusal · zero-shot', 13.33), ('Refusal · KnowRL', 26.33)],
        'DeepSeek-R1-Distill-Qwen-14B gave fewer wrong answers with KnowRL. Refusals rose by almost '
        'as much as errors fell. A person looking for an answer needs both figures.'),
}


def case_panel(path, active):
    heading, key, metric, unit, maximum, pairs, reading, *_ = CASES[path]
    original = comparison_panel(active[key], heading, metric, unit, maximum, pairs, reading, 'comparison')
    heading, key, metric, pairs, reading = UPDATES[path]
    return original + comparison_panel(active[key], heading, metric, '%', 100, pairs, reading, 'second-study')


def comparison_panel(row, heading, metric, unit, maximum, pairs, reading, anchor):
    from generate_insights import table
    key = row["claim_id"]
    marks, values = [], []
    for i, (label, value) in enumerate(pairs):
        if not 0 <= value <= maximum or not re.search(r'(?<![.0-9])' + re.escape(str(value)) + r'(?:\.0+)?(?![.0-9])', row['statement']):
            raise ValueError(f'Check {key} chart against the cited comparison')
        y = 42 * i + 13
        display = f'{value}{unit}'
        values.append((label, display))
        marks.append(f'<g><title>{escape(label)} · {display}</title>'
                     f'<text class="lab" y="{y}">{escape(label)}</text>'
                     f'<text class="lab" x="336" y="{y}" text-anchor="end">{display}</text>'
                     f'<rect class="area" y="{y+7}" width="336" height="10" rx="3"/>'
                     f'<rect class="col" y="{y+7}" width="{336*value/maximum:.3f}" height="10" rx="3"/></g>')
    return f"""<section aria-labelledby="{anchor}"><h2 id="{anchor}">{heading}</h2>
<div class="pannello"><h3>{metric}</h3>
<p class="descr">{escape(row['setting'])} · {escape(row['evaluator'])} · Scale 0 to {maximum}{unit if maximum != 1 else " point"}</p>
<svg viewBox="0 0 336 {42*len(pairs)}" role="img" aria-label="{metric}. Exact values in the table.">{''.join(marks)}</svg>
{table(metric, ['Measure', 'Value'], values)}
<p class="insight-note"><a href="{escape(row['url'])}">{escape(row['author'])} · {escape(row['source_locator'])}</a>
 · <a href="{PATH}#{key}">Finding {key}</a> · <a href="#{anchor}">Permalink</a></p></div>
<p>{reading}</p></section>"""


def research_dossier(path, data, records):
    """Connect an editorial comparison to the exact findings that support it."""
    import generate_share as gs
    label, question, description = CORE_DOSSIERS[path]
    introduction, sections, takeaway = COMPARISONS[path]
    active = {r['claim_id']: r for r in records if r['status'] == 'active'}
    _, _, _, _, _, _, _, question_two, discussion, related_keys, protocol = CASES[path]
    sections = [*sections, (question_two, discussion, related_keys)]
    studies = [active[key] for key in dossier_keys(path)]
    papers = {r['paper_id']: r for r in studies}
    title = 'AI ' + label.lower()
    head, header, footer = frame(title, description, path, {
        '@context': 'https://schema.org', '@type': 'Article', 'headline': label,
        'description': description, 'url': gs.BASE + path, 'dateModified': data['snapshot_date'],
        'publisher': gs.PUBLISHER, 'author': gs.CREATOR,
        'citation': [r['url'] for r in papers.values()]})

    def evidence(row):
        r = {k: escape(v) if isinstance(v, str) else v for k, v in row.items()}
        return (f'<details class="source-details"><summary>{r["author"]} ({r["publication_date"][:4]}) · {r["outcome"]}</summary>'
                f'<p>{r["statement"]}</p><p><strong>Limit.</strong> {r["limitation"]}</p>'
                f'<p><a href="{r["url"]}">{r["title"]}</a> · {r["source_locator"]}</p>'
                f'<p><strong>Comparison</strong> · {r["comparison"]}</p>'
                f'<p>{r["setting"]} · {r["evaluator"]} · <a href="{PATH}#{r["claim_id"]}">'
                f'Study design · {r["claim_id"]}</a></p></details>')

    jumps = ''.join(f'<li><a href="#section-{i}">{escape(name)}</a> · {len(keys)} findings</li>'
                    for i, (name, _, keys) in enumerate(sections, 1))
    body = []
    for i, (name, argument, keys) in enumerate(sections, 1):
        examples = ''.join(evidence(active[key]) for key in keys)
        body.append(f'<section aria-labelledby="section-{i}"><h2 id="section-{i}">{escape(name)}</h2>'
                    f'<p>{escape(argument)}</p>{examples}</section>')
    related = ' · '.join(f'<a href="{route}">{name}</a>' for route, (name, _, _) in CORE_DOSSIERS.items()
                         if route != path)
    return f"""{head}<body class="static-page">
{header}
<main id="content" tabindex="-1">
<section class="banda banda-bassa"><div class="wrap">
<p class="insight-snapshot security-tasks"><a href="dossiers.html#safety-dossiers">AI Safety dossiers</a> · {len(papers)} papers · {len(studies)} findings</p>
<h1>{label}</h1>
<p class="lead">{question}</p>
<nav class="security-tasks insight-hero-links" aria-label="In this dossier"><a href="#comparison">Study comparison</a>
<a href="#second-study">Second study</a>
<a href="#evidence">Evidence by question</a><a href="#next-test">Proposed test</a></nav>
</div></section>
<div class="wrap"><article class="prosa">
<p>{escape(introduction)}</p>
<figure class="figura">{dossier_image(path)}<figcaption class="nota">AI-generated editorial illustration</figcaption></figure>
{dossier_scope(path, active, data['snapshot_date'])}
{case_panel(path, active)}
<h2 id="evidence">Evidence by question</h2>
<nav aria-label="Research questions"><ol>{jumps}</ol></nav>
<p>Expand a study for the result, its limits and the original source.</p>
{''.join(body)}
<h2 id="next-test">A test to run next</h2>
<p>{protocol}</p>
<h2>How to read the evidence</h2>
<p>{escape(takeaway)}</p>
<p><a href="{dossier_link(path)}">Filter and download these findings</a> · <a href="{PATH}#findings">Explore all findings</a> · <a href="{CSV}" download>Download the dataset</a></p>
<h2>Related dossiers</h2>
<p>{related}</p>
</article></div></main>{footer}</body></html>"""


def dossier(data, records, digest):
    """An editorial comparison tied to this edition's source selection."""
    import generate_share as gs
    title = 'AI Safety: From Tests to Outcomes'
    description = ('How do people judge AI-generated media and use AI advice? '
                   'Compare experiments on synthetic media, software tasks, learning and health decisions.')
    active = {r['claim_id']: r for r in records if r['status'] == 'active'}
    cited = list(dict.fromkeys(active[key]['url'] for key in dossier_keys(DOSSIER)))
    head, header, footer = frame(title, description, DOSSIER, {
        '@context': 'https://schema.org', '@type': 'Article', 'headline': title, 'description': description,
        'url': gs.BASE + DOSSIER, 'datePublished': '2026-12-19', 'publisher': gs.PUBLISHER,
        'author': gs.CREATOR, 'dateModified': data['snapshot_date'], 'citation': cited})
    if digest != 'c692cab033fc1ed94157a62fd6d952ad8b7ba463b51e83f71ba964fa87c14291':
        raise ValueError('Review the dated Safety dossier against the new snapshot before release')

    papers = {r['paper_id']: r for r in active.values()}
    bibliography = ''.join(
        f'<li><a href="{escape(r["url"])}">{escape(r["title"])}</a> · {escape(r["author"])} '
        f'({r["publication_date"][:4]}) · <a href="{PATH}#{r["claim_id"]}">Finding</a></li>'
        for r in sorted(papers.values(), key=lambda row: row['author'].casefold()))

    def cite(key):
        row = active['asc-' + key]
        return f'<a href="{escape(row["url"])}">{escape(row["author"])} · {escape(row["source_locator"])}</a>'

    _, _, _, _, _, _, _, cross_heading, discussion, related_keys, protocol = CASES[DOSSIER]
    cross_links = ' · '.join(f'<a href="{PATH}#{key}">{escape(active[key]["author"])} · {key}</a>'
                             for key in related_keys)
    return f"""{head}<body class="static-page">
{header}
<main id="content" tabindex="-1">
<section class="banda banda-bassa"><div class="wrap">
<p class="insight-snapshot security-tasks"><a href="dossiers.html#safety-dossiers">Evidence dossiers</a> · First published 19 Dec 2026</p>
<h1>AI Safety: From Tests to Outcomes</h1>
<p class="lead">A model can finish a task, help a person finish it or change what that person can do later. Each claim needs a different test.</p>
<p class="security-tasks"><a href="#comparison">Advice quality</a> · <a href="#second-study">Answer refusals</a> · <a href="#synthetic-media">Synthetic media</a> · <a href="#work">Software</a> · <a href="#learning">Learning</a> · <a href="#decisions">Decisions</a> · <a href="#oversight">Safeguards</a></p>
</div></section>
<div class="wrap"><article class="prosa">
<figure class="figura">{dossier_image(DOSSIER)}<figcaption class="nota">AI-generated editorial illustration</figcaption></figure>
{dossier_scope(DOSSIER, active, data['snapshot_date'])}
{case_panel(DOSSIER, active)}
<h2 id="advice">{cross_heading}</h2><p>{discussion}</p><p>{cross_links}</p>
<h2 id="synthetic-media">Can people spot AI-generated media?</h2>
<p>A face can look trustworthy even when the person pictured never existed. In one experiment, viewers correctly classified 48.2% of portraits as real or synthetic. A second group that received training and feedback <a href="{PATH}#asc-079">averaged 59%</a>. A third group rated the synthetic faces as more trustworthy. Each group answered a different question or received different help. {cite('078')} · <a href="{PATH}#asc-080">See the trust ratings</a>.</p>
<h3>What changes when people have a reference?</h3>
<p>In a celebrity photo study, viewers who had two genuine reference photos were better at spotting synthetic images than an earlier group without references. Overall accuracy was <a href="{PATH}#asc-082">52% without reference photos</a> and an estimated 59% with them. Different groups took the two tests. They also made more mistakes on real photos. When researchers removed the authenticity labels and changed the task to a four-way choice, guessing alone would produce 25% accuracy. The two-choice test had a 50% baseline. {cite('083')} · <a href="{PATH}#asc-084">Compare the four-way task</a>.</p>
<h3>Can a detector help?</h3>
<p>Recruited viewers classified videos correctly in 66% of attempts before seeing a model prediction and 73% afterward. On the ten videos where the model was wrong or uncertain, viewers became less accurate on average. A useful evaluation reports both the overall change and what happens when the tool fails. {cite('086')} · <a href="{PATH}#asc-087">Read the subgroup finding</a>.</p>
<h3>What about voices and text?</h3>
<p>Listening to five synthetic examples before a test helped listeners slightly on a measure that included their confidence. The study leaves open how long that benefit lasts. {cite('088')}.</p>
<p>In a separate experiment, readers recognized true statements more often in GPT-3 posts than in human posts. They also missed more false claims in the generated posts. The researchers had selected true and false posts in advance, so these results cannot tell us how often the model produces false claims. {cite('089')} · <a href="{PATH}#asc-090">Compare the accurate posts</a>.</p>
<h2 id="work">Does a longer task horizon save people time?</h2>
<p>For one set of software tasks, o3 reached a fitted 50% success rate at about 110 minutes of human work. The researchers used the time an expert would need as a measure of task length. A reader trying to budget a project still needs to know how long the developer will spend using the tool. {cite('005')}.</p>
<p>A second METR team measured that other clock. Across 246 tasks, 16 experienced developers worked in familiar repositories with AI tools allowed or disallowed. After adjustment for forecasts of task duration, completion took an estimated 19% longer with access to AI. {cite('004')}.</p>
<p>The second study changed the tools, people and tasks as well as the outcome. It cannot tell us how o3 would have performed on those same projects. METR also reported <a href="{active['asc-004']['related_url']}">selection and timing problems in a later study</a>. A useful comparison would measure both model performance and total human work on the same tasks.</p>
<h2 id="learning">When should the test end?</h2>
<p>A classroom trial offers a cleaner comparison across time. Students at one Turkish high school practiced mathematics with different resources. The GPT Base group scored 48% above the control group in practice and 17% below it in a later unaided exam. These percentages use different control scores. Subtracting them would give a misleading measure of learning loss. {cite('002')}.</p>
<p>The teacher-guided tutor group had an estimated exam difference of −0.004 on a scale from zero to one. The study could not distinguish that difference from zero statistically. Showing equivalence would require specifying how large a difference matters. The experiment also leaves long-term retention open. {cite('003')}.</p>
<h2 id="decisions">Whose answer counts?</h2>
<p>A UK study recruited 1,298 adults to work through fictional medical scenarios. With each assistant, participants identified at least one relevant condition in at most about 34.5% of cases. Participants free to choose their information source did better. On a separate question about what action to take, <a href="{PATH}#asc-007">none of the assisted groups outperformed the control</a>. {cite('006')}.</p>
<p>The distinction matters for evaluation. A person may choose an appropriate next step without naming a condition. Each measure needs its own comparison. These scenarios tell us about responses to test cases, while effects on actual patient care remain unknown.</p>
<h2 id="oversight">What evidence would establish a safeguard?</h2>
<p>Read the dossiers on <a href="ai-alignment-dossier.html">alignment</a> and <a href="ai-safeguards-dossier.html">safeguards</a> for comparisons across evaluations.</p>
<p>Anthropic asked people to compare assistant responses. They rated the Constitutional AI model higher for harmlessness than two human-feedback baselines. Instructions favored thoughtful responses over evasive ones. The developers tested their own method, and the outcome was a preference rating. {cite('008')}.</p>
<p>To investigate whether that preference translates into fewer incidents, an external team could compare a defined outcome across similar deployments, record how often people used each system and report how incidents were detected. A count without exposure data cannot establish a rate.</p>
<h2 id="next-test">A test to run next</h2><p>{protocol}</p>
<h2>Three questions for the next study</h2>
<ol><li>Who performed the task, and what help did the comparison group receive?</li>
<li>Did the test measure a rating, a decision or a consequence over time?</li>
<li>Did an external group repeat the same comparison with the same outcome?</li></ol>
<p>The wider <a href="ai-safety.html">AI Safety dataset</a> contains {len(active)} findings from {len(papers)} papers. The selection cannot estimate the prevalence of AI harms. Cite the original papers for their findings and AI Science Tracker for this comparison.</p>
<details><summary>All sources in the dataset ({len(papers)})</summary><ol>{bibliography}</ol></details>
<p>Source snapshot · {gs.nice_date(data['snapshot_date'])} · <a href="api/v1/ai-safety/index.json">{digest[:12]}</a></p>
</article></div></main>{footer}</body></html>"""


def outputs(root=ROOT):
    raw = (root / SOURCE).read_bytes()
    data = json.loads(raw)
    records = flatten(data)
    digest = hashlib.sha256(raw).hexdigest()
    summary = report(records)
    files = {SOURCE: raw, CSV: csv_bytes(records), SCHEMA: encode(MODEL), API + 'claims.json': encode(records)}
    index = {'export_version': '1.1.0', 'schema_version': data['schema_version'], 'snapshot_date': data['snapshot_date'],
             'snapshot_sha256': digest, 'active': summary,
             'files': [{'path': '/' + path, 'bytes': len(blob), 'sha256': hashlib.sha256(blob).hexdigest()}
                       for path, blob in files.items()]}
    del files[SOURCE]
    files[API + 'index.json'] = encode(index)
    # Per-ID views reuse the exported rows without changing the archived manifest.
    for row in records:
        files[API + 'claims/' + row['claim_id'] + '.json'] = encode(row)
    files['site/' + PATH] = (render(data, records, summary, digest) + '\n').encode()
    files['site/' + EVIDENCE] = evidence_page(records).encode()
    files['site/' + DOSSIER] = (dossier(data, records, digest) + '\n').encode()
    for path in CORE_DOSSIERS:
        files['site/' + path] = (research_dossier(path, data, records) + '\n').encode()
    return files


def build(root=ROOT):
    for path, body in outputs(root).items():
        dest = root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--period', help='Print a report input for YYYY, YYYY-Qn or YYYY-MM')
    args = parser.parse_args()
    if args.period:
        raw = (ROOT / SOURCE).read_bytes()
        data = json.loads(raw)
        result = period_report(flatten(data), args.period, data['snapshot_date'])
        result['snapshot_sha256'] = hashlib.sha256(raw).hexdigest()
        print(json.dumps(result, indent=2))
    else:
        build()
