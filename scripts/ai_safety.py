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

from safety_navigation import safety_navigation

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


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def csv_bytes(records):
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=list(records[0]), lineterminator='\n')
    writer.writeheader()
    for row in records:
        writer.writerow({**row, 'related_claim_ids': json.dumps(row['related_claim_ids'])})
    return out.getvalue().encode()



def chart(slug, title, groups, unit, note):
    from generate_insights import table
    total = sum(groups.values())
    ordered = sorted(groups.items(), key=(lambda pair: pair[0]) if slug == 'years' else (lambda pair: (-pair[1], pair[0])))
    marks = []
    for i, (name, n) in enumerate(ordered):
        y = 39 * i + 14
        marks.append(f'<g><title>{escape(name)} · {n} of {total}</title>'
                     f'<text class="lab" x="0" y="{y}">{escape(name)}</text>'
                     f'<text class="lab" x="316" y="{y}" text-anchor="end">{n} / {total}</text>'
                     f'<rect class="area" y="{y+6}" width="316" height="9" rx="3"/>'
                     f'<rect class="col" y="{y+6}" width="{316*n/total:.2f}" height="9" rx="3"/></g>')
    return f"""<article class="pannello" id="{slug}">
<h3>{title}</h3><p class="descr">{total} {unit} · full bar = 100% · <a href="#{slug}">Permalink</a></p>
<svg viewBox="0 0 316 {39*len(ordered)}" role="img" aria-label="{title}. Counts in the following table.">{''.join(marks)}</svg>
{table(title, ['Group', unit.capitalize()], ordered)}
<p class="insight-note">{note}</p></article>"""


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
    if path == DOSSIER:
        header = header.replace('href="ai-safety.html" aria-current="page"', 'href="ai-safety.html"')
    meta = gs.jsonld(meta)
    head = gs.PAGE.split('<body', 1)[0].format(title=title, site=gs.SITE, desc=description, base=gs.BASE,
                                              path=path, img='default', imgalt=gs.DEFAULT_ALT, jsonld=meta)
    for token, asset in [('styles.css', 'styles.css'), ('__I18N_CSS__', 'assets/i18n.css')]:
        version = hashlib.sha256((site / asset).read_bytes()).hexdigest()[:12]
        head = head.replace(f'href="{token}"', f'href="{asset}?v={version}"')
    return head, header, footer


def findings(active):
    def options(field):
        return ''.join(f'<option>{escape(v)}</option>' for v in sorted({r[field] for r in active.values()}))

    cards = []
    for key, row in active.items():
        r = {k: escape(v) if isinstance(v, str) else v for k, v in row.items()}
        related = f' · <a href="{r["related_url"]}">Correction or follow-up</a>' if r['related_url'] else ''
        cards.append(f"""<div data-topic="{r['topic']}" data-type="{r['type']}"
 data-setting="{r['setting']}" data-evaluator="{r['evaluator']}" data-paper="{r['paper_id']}" data-experiment="{r['experiment_id']}">
<article class="plain-card" id="{key}" tabindex="-1">
<span class="plain-level">{r['topic']} · {r['type']}</span>
<h3><a href="#{key}">{r['outcome']}</a></h3>
<span>{r['setting']} · {r['evaluator']}</span>
<p>{r['statement']}</p><p><strong>Limit.</strong> {r['limitation']}</p>
<details><summary>Comparison and study design</summary>
<p>{r['comparison']}</p><p>{r['design']}</p>
<p>Replication in this dataset · {r['replication'].replace('_', ' ')}</p>
<p>{r['title']} ({r['version']}){related}</p>
<p>{r['paper_id']} · {r['experiment_id']} · {key} (revision {r['revision']})</p></details>
<span><a href="{r['url']}">{r['author']} ({r['publication_date'][:4]}) ↗</a> · {r['source_locator']}</span>
</article></div>""")
    return f"""<section class="sez" id="findings"><div class="wrap">
<h2 class="sez-tit">Explore the findings</h2>
<p>Filter by study setting to separate tests of models from studies involving people. Several findings can come from one experiment. <a href="{DOSSIER}">Read the AI Safety dossier</a> to compare model tests with outcomes for people.</p>
<div class="filtri" id="finding-filters" hidden><div class="campi">
<input type="search" aria-label="Search findings" placeholder="Search by model, author or ID">
<select name="topic" aria-label="Topic"><option value="">All topics</option>{options('topic')}</select>
<select name="type" aria-label="Finding type"><option value="">All finding types</option>{options('type')}</select>
<button type="button">Reset</button></div>
<div class="campi">
<select name="setting" aria-label="Study setting"><option value="">All study settings</option>{options('setting')}</select>
<select name="evaluator" aria-label="Evaluator"><option value="">All evaluators</option>{options('evaluator')}</select>
</div>
<div class="riepilogo" role="status"></div></div>
<div class="plain-cards">{''.join(cards)}</div></div></section>""" + FILTERS


FILTERS = """
<script>
(() => {
  const panel = document.getElementById('finding-filters');
  const search = panel.querySelector('input');
  const selectors = [...panel.querySelectorAll('select')];
  const cards = [...document.querySelectorAll('#findings [data-topic]')];
  function filter() {
    const query = search.value.trim().toLowerCase();
    const papers = new Set();
    const experiments = new Set();
    let count = 0;
    for (const card of cards) {
      card.hidden = selectors.some(select => select.value && select.value !== card.dataset[select.name]) ||
        !card.textContent.toLowerCase().includes(query);
      if (card.hidden) continue;
      papers.add(card.dataset.paper);
      experiments.add(card.dataset.experiment);
      count++;
    }
    panel.querySelector('[role=status]').textContent = count
      ? 'Findings ' + count + '/' + cards.length + ' · Experiments ' + experiments.size +
        ' · Papers ' + papers.size + ' · Charts and downloads cover the full dataset.'
      : 'No findings match. Try another term or reset the filters.';
  }
  function reset() {
    search.value = '';
    for (const select of selectors) select.value = '';
    filter();
  }
  function showFinding() {
    const target = document.getElementById(location.hash.slice(1));
    if (!target || !target.matches('#findings article')) return;
    if (target.parentElement.hidden) reset();
    target.focus({preventScroll: true});
    target.scrollIntoView({block: 'center'});
  }
  panel.addEventListener('input', filter);
  panel.querySelector('button').addEventListener('click', reset);
  window.addEventListener('hashchange', showFinding);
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
    charts = ''.join([
        chart('types', 'What did researchers measure?', summary['types'], 'claims',
              'One experiment can support several findings. These counts cannot estimate how often harm occurs.'),
        chart('settings', 'Where did they test it?', summary['settings'], 'experiments',
              'Each experiment counts once, even when the paper reports several outcomes.'),
        chart('evaluators', 'Who evaluated the system?', summary['evaluators'], 'experiments',
              'External teams studied someone else’s system. That alone does not establish replication.'),
        chart('years', 'When were the sources published?', summary['years'], 'papers',
              'Years refer to the cited versions. The selection is too small to show research trends.')])
    return f"""{head}<body class="static-page">
{header}
<main id="content" tabindex="-1">
<section class="banda banda-bassa" aria-labelledby="safety-title"><div class="wrap">
<div class="insight-hero{' has-image' if graphic else ''}"><div class="insight-hero-copy">
<p class="insight-snapshot">Research dataset · Pilot · {gs.nice_date(data['snapshot_date'])}</p>
<h1 id="safety-title">AI Safety</h1>
<p class="lead">What can AI systems do, what changes for people who use them, and which safeguards have researchers tested?</p>
<p class="security-tasks insight-hero-links"><a href="#findings">Explore findings</a><a href="#charts">Charts</a><a download href="{CSV}">Download CSV</a><a download href="{SOURCE}">JSON</a><a href="{API}index.json">API</a><a href="#methods">Methods</a></p>
</div>{graphic}</div>
<dl class="collection-facts"><div><dt>Research papers</dt><dd>{summary['papers']}</dd></div>
<div><dt>Experiments</dt><dd>{summary['experiments']}</dd></div><div><dt>Reported findings</dt><dd>{summary['claims']}</dd></div>
<div><dt>Externally evaluated experiments</dt><dd>{summary['evaluators']['External evaluator']} / {summary['experiments']}</dd></div></dl></div></section>
{findings(active)}
<section class="sez" id="charts"><div class="wrap"><h2 class="sez-tit">Evidence in the pilot</h2>
<div class="dossier-grid">{charts}</div></div></section>
{classroom}
<section class="sez" id="methods"><div class="wrap"><div class="pannello"><h2 class="sez-tit">How to use this dataset</h2>
<p>This pilot covers selected studies of model capabilities, human decisions and safeguards. Each CSV row describes one finding. Shared experiment IDs identify results from the same test. The Tracker has not repeated the experiments.</p>
<p>Original dataset text is available under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. For scientific claims, cite the original study and credit <a href="ai-safety.html">AI Science Tracker</a> for the dataset. For a particular result, include its claim ID and snapshot.</p>
<p><a href="docs/ai-safety.md">Data guide</a> · <a href="{SCHEMA}">JSON Schema</a> · <a href="{API}index.json">Snapshot {digest[:12]}</a> · <a href="model-progress.html#metrics-heading">Model benchmarks</a></p>
<h3 id="reports">AI Safety reports</h3><p>No Safety editions have been issued yet. Monthly, quarterly and annual analyses will use dated snapshots. <a href="reports.html">Browse general AI science reports</a>.</p>
</div></div></section></main>
{footer}
</body></html>"""



def dossier(data, records, digest):
    """An editorial comparison tied to this edition's source selection."""
    import generate_share as gs
    title = 'AI Safety: From Tests to Outcomes'
    description = ('What can a model benchmark tell us about learning, work or health decisions? '
                   'Five studies illustrate how the choice of outcome changes the answer.')
    head, header, footer = frame(title, description, DOSSIER, {
        '@context': 'https://schema.org', '@type': 'Article', 'headline': title, 'description': description,
        'url': gs.BASE + DOSSIER, 'datePublished': '2026-12-19', 'publisher': gs.PUBLISHER,
        'author': gs.CREATOR, 'citation': [paper['url'] for paper in data['papers']]})
    active = {r['claim_id']: r for r in records if r['status'] == 'active'}
    if digest != 'a8fd3dd8e4088ba4f8c60d14dbcfded635243629f8860b27f6a5ad1c0255edbd':
        raise ValueError('Review the dated Safety dossier against the new snapshot before release')

    papers = {r['paper_id']: r for r in active.values()}
    bibliography = ''.join(
        f'<li><a href="{escape(r["url"])}">{escape(r["title"])}</a> · {escape(r["author"])} '
        f'({r["publication_date"][:4]}) · <a href="{PATH}#{r["claim_id"]}">Finding</a></li>'
        for r in sorted(papers.values(), key=lambda row: row['author'].casefold()))

    def cite(key):
        row = active['asc-' + key]
        return f'<a href="{escape(row["url"])}">{escape(row["author"])} · {escape(row["source_locator"])}</a>'

    return f"""{head}<body class="static-page">
{header}
<main id="content" tabindex="-1">
<section class="banda banda-bassa"><div class="wrap">
<p class="insight-snapshot"><a href="dossiers.html#models-security">Evidence dossiers</a> · 19 Dec 2026</p>
<h1>AI Safety: From Tests to Outcomes</h1>
<p class="lead">A model can finish a task, help a person finish it or change what that person can do later. Each claim needs a different test.</p>
<p class="security-tasks"><a href="#work">Software</a> · <a href="#learning">Learning</a> · <a href="#decisions">Decisions</a> · <a href="#oversight">Safeguards</a></p>
</div></section>
<div class="wrap"><article class="prosa">
<h2 id="work">Does a longer task horizon save people time?</h2>
<p>For one set of software tasks, o3 reached a fitted 50% success rate at about 110 minutes of human work. The researchers used the time an expert would need as a measure of task length. A reader trying to budget a project still needs to know how long the developer will spend using the tool. {cite('005')}.</p>
<p>A second METR team measured that other clock. Across 246 tasks, 16 experienced developers worked in familiar repositories with AI tools allowed or disallowed. After adjustment for forecasts of task duration, completion took an estimated 19% longer with access to AI. {cite('004')}.</p>
<p>The second study changed the tools, people and tasks as well as the outcome. It cannot tell us how o3 would have performed on those same projects. METR also reported <a href="{active['asc-004']['related_url']}">selection and timing problems in a later study</a>. A useful comparison would measure both model performance and total human work on the same tasks.</p>
<h2 id="learning">When should the test end?</h2>
<p>A classroom trial offers a cleaner comparison across time. Students at one Turkish high school practiced mathematics with different resources. The GPT Base group scored 48% above the control group in practice and 17% below it in a later unaided exam. These percentages use different control scores. Subtracting them would give a misleading measure of learning loss. {cite('002')}.</p>
<p>The teacher-guided tutor group had an estimated exam difference of −0.004 on a scale from zero to one. The study could not distinguish that difference from zero statistically. Showing equivalence would require specifying how large a difference matters. The experiment also leaves long-term retention open. {cite('003')}.</p>
<h2 id="decisions">Whose answer counts?</h2>
<p>A UK study recruited 1,298 adults to work through fictional medical scenarios. With each assistant, participants identified at least one relevant condition in at most about 34.5% of cases. Participants free to choose their information source did better. On a separate question about what action to take, none of the assisted groups outperformed the control. {cite('006')}.</p>
<p>The distinction matters for evaluation. A person may choose an appropriate next step without naming a condition. Each measure needs its own comparison. These scenarios tell us about responses to test cases, while effects on actual patient care remain unknown.</p>
<h2 id="oversight">What evidence would establish a safeguard?</h2>
<p>Anthropic asked people to compare assistant responses. They rated the Constitutional AI model higher for harmlessness than two human-feedback baselines. Instructions favored thoughtful responses over evasive ones. The developers tested their own method, and the outcome was a preference rating. {cite('008')}.</p>
<p>To investigate whether that preference translates into fewer incidents, an external team could compare a defined outcome across similar deployments, record how often people used each system and report how incidents were detected. A count without exposure data cannot establish a rate.</p>
<h2>Three questions for the next study</h2>
<ol><li>Who performed the task, and what help did the comparison group receive?</li>
<li>Did the test measure a rating, a decision or a consequence over time?</li>
<li>Did an external group repeat the same comparison with the same outcome?</li></ol>
<p>This comparison draws on five papers. The wider <a href="ai-safety.html">AI Safety dataset</a> contains {len(active)} findings from {len(papers)} papers. The selection cannot estimate the prevalence of AI harms. Cite the original papers for their findings and AI Science Tracker for this comparison.</p>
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
    files['site/' + DOSSIER] = (dossier(data, records, digest) + '\n').encode()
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
        result = report(flatten(json.loads(raw)), args.period)
        result['snapshot_sha256'] = hashlib.sha256(raw).hexdigest()
        print(json.dumps(result, indent=2))
    else:
        build()
