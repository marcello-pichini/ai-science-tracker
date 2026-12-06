"""Open problems: unanswered research questions stated in recent papers, sorted by field.

Usage:
  python3 scripts/research_problems.py --import CSV [CSV ...]  # merge reviewed batch CSVs into data/research-problems/
  python3 scripts/research_problems.py --release DIR          # write the full CSV, JSON and dataset card (CI uploads them)
  python3 scripts/research_problems.py                         # build research-problems.html (called by generate_share.py)

Each batch CSV comes from an extraction step in which a language model reads a
paper's abstract, writes down the open question it leaves, and reads the titles and abstracts of later citing papers
for an answer. Only rows still marked open are imported. Identifiers are stable, so re-importing changes nothing.
"""
import csv, hashlib, html, json, os, re, sys, tempfile
from urllib.parse import quote
from datetime import date
from html import escape as esc
from pathlib import Path

from site_paths import site_root

ROOT = Path(__file__).resolve().parents[1]
DIR = 'data/research-problems'
PAGE = 'research-problems.html'
SITE = 'https://aisciencetracker.org/'
MENU = 'Open problems'
NAME = 'Open problems in science'
TITLE = NAME + ' · AI Science Tracker'
DESCRIPTION = ('Questions and untested next steps a language model extracted from recent papers, by field; most are not '
               'screened. Free CSV and JSON, CC BY 4.0.')
LICENSE = 'CC BY 4.0'
LICENSE_ID = 'CC-BY-4.0'
LICENSE_URL = 'https://creativecommons.org/licenses/by/4.0/'
ATTRIBUTION = 'AI Science Tracker, Open problems in science, https://aisciencetracker.org/research-problems.html'
HF_DATASET = 'marcello-pichini/open-research-problems'
KAGGLE_DATASET = 'marcellopichini/open-research-problems'
HF_FILES = f'https://huggingface.co/datasets/{HF_DATASET}/resolve/main/'
PART = 2000  # rows per shard file, so the page loads a field a piece at a time
RECENT = 200  # newest questions across fields, the page's first load
FIELDS = ['id', 'question', 'kind', 'category', 'field', 'paper_title', 'doi', 'preprint', 'paper_date', 'status',
          'cited_by_count', 'citing_papers_checked', 'added']
STATUS = {'open': 'Screened, no answer found', 'uncited': 'Not screened'}
KIND = {'question': 'Open question',
        'validation': 'Untested extension or validation'}
NO_WARRANTY = ('Provided as is, without warranty of accuracy or completeness; not medical, scientific or legal advice.')
THIRD_PARTY = ('Paper titles and DOIs identify each source and stay with their publishers; they are not covered by '
               'CC BY 4.0. Question texts are short model-written paraphrases, not copies of abstracts. Sources were '
               'found through Europe PMC, arXiv and journal websites.')

# Fields are free text written by the extraction model; these patterns fold them into a few categories, first match wins.
CATEGORIES = [
    ('mathematics', 'Mathematics and statistics', r'^math|statist'),
    ('agriculture', 'Agriculture, food and veterinary', r'agri|agron|food|veterin|aquacult|fisher|animal|livestock|crop|horticult|'
     r'phytopath|plant path'),
    ('medicine', 'Medicine and health', r'medic|health|clinic|oncolog|cancer|cardio|dent|nurs|psychiatr|epidemiol|pharma|'
     r'(?<!eco)toxic|surg|radiol|patholog|ophthalm|dermat|endocrin|hemat|anesth|orthop|rehab|\bsports?\b|exercise|kinesio|'
     r'gerontol|aging|reproduct|physiolog|anatom|nutrition|biomechan|ergonom|occupational|forensic'),
    ('biology', 'Biology', r'biolog|microbio|genetic|genom|immun|biochem|virol|bioinform|biotech|botan|zoolog|evolution|'
     r'plant|biophys|bioengineer|metabol|parasit|entomol|ethol|paleont|marine|life'),
    ('neuroscience', 'Neuroscience and psychology', r'neuro|psycholog|cognit|speech|linguist|language'),
    ('chemistry', 'Chemistry and materials', r'chem|material|tribolog|catal'),
    ('physics', 'Physics and astronomy', r'physic|astro|acoustic|fluid|optic|quantum|planetar|space'),
    ('earth', 'Earth and environment', r'earth|ecolog|ecotox|environ|climat|geograph|geosci|hydrol|remote sensing|soil|'
     r'sustainab|atmospher|forest|ocean|geolog|seism'),
    ('engineering', 'Engineering and energy', r'engineer|energ|transport|aerospace|architect|urban|civil|mechanic|robot|'
     r'electr'),
    ('computing', 'Computer science', r'^cs$|comput|informatic|imaging|software|data'),
    ('society', 'Social sciences and humanities', r'educat|econom|sociol|social|societ|humanit|polic|law|manag|business|'
     r'financ|histor|philosoph|politic|anthropol|archaeol|\barts?\b|music|ethic|media|communic|touris|market|demograph|'
     r'governan|cultur|design|librar|bibliometr|metascience|research|methodolog|safety|sport'),
]
OTHER = ('other', 'Multidisciplinary and other')
LABEL = dict([(k, v) for k, v, _ in CATEGORIES] + [OTHER])
SYNONYMS = {'cs': 'computer science', 'sport': 'sports', 'sports science': 'sports', 'sport science': 'sports',
            'haematology': 'hematology', 'plants': 'plant biology', 'plant': 'plant biology', 'plant science': 'plant biology',
            'transportation': 'transport', 'math': 'mathematics', 'environmental': 'environment',
            'environmental science': 'environment', 'veterinary science': 'veterinary', 'veterinary medicine': 'veterinary'}
# shortcut: a keyword rule, not a judgement of each question; good enough to filter, labelled as approximate on the page.
VALIDATION = re.compile(
    r'generali[sz]|beyond (the|this|these|its|their|a |single|one|current)|outside (the|this|these)|other (populations|cohorts|'
    r'settings|countries|species|regions|centres|centers|hospitals|ethnic|datasets|sites|contexts|languages|cell lines|strains|crops)|'
    r'external(ly)? validat|independent(ly)? (cohort|validat|replicat|dataset|sample)|prospective|larger (and|or|,|sample|cohort|'
    r'stud|trial|multicent|population|dataset)|multicent|real-world|in (clinical )?practice|in humans|in vivo|in patients|'
    r'clinical (benefit|utility|outcome|translation|setting|use|trial|efficacy|validation)|randomi[sz]ed|long-term|replicat|'
    r'confirm|validated|untested|not (yet )?(been )?tested|remains? (to be )?(tested|validated|confirmed|established|verified)|'
    r'has not been (shown|tested|validated|established|demonstrated)|sample size|small sample|single[- ](centre|center|site|'
    r'institution|cohort)|retrospective', re.I)
PREPRINT = ('10.1101/', '10.64898/', '10.21203/', '10.20944/', '10.2139/', '10.48550/', '10.31234/', '10.26434/',
            '10.31219/', '10.22541/', '10.36227/', '10.31235/', '10.35542/', '10.32942/', '10.3897/arphapreprints.')


def norm_field(field):
    f = re.sub(r'[-_]+', ' ', (field or '').strip().lower())
    return SYNONYMS.get(f, f)


def category(field):
    f = norm_field(field)
    return next((k for k, _, rx in CATEGORIES if re.search(rx, f)), OTHER[0])


def rid(doi, question):
    key = (doi or '') + '|' + re.sub(r'\s+', ' ', question.strip().lower())
    return 'op-' + hashlib.sha1(key.encode()).hexdigest()[:12]


def norm(text):
    return re.sub(r'\s+', ' ', (text or '').strip())


def clean_title(text):
    """Europe PMC titles carry escaped markup such as &lt;i&gt;; keep the plain words."""
    return norm(re.sub(r'<[^>]+>', '', html.unescape(html.unescape(text or ''))))


def from_csv(path, today):
    """Rows of one reviewed batch CSV in the public schema; rows not marked open are left out."""
    out = []
    with open(path, newline='', encoding='utf-8') as f:
        batch = list(csv.DictReader(f))
    for r in batch:
        q = norm(r.get('open_question'))
        doi = (r.get('doi') or '').strip().lower()
        # Batches without a citing-paper check (the first one listed paper limitations) are not imported.
        if r.get('verification_status') != 'open' or len(q) < 30 or not re.fullmatch(r'10\.\d{4,9}/[^\s"<>]+', doi):
            continue
        checked = int(float(r.get('citing_papers_checked') or 0))
        screened = r.get('literature_searched') == 'yes'
        kind = r.get('kind') if screened and r.get('kind') in KIND else 'validation' if VALIDATION.search(q) else 'question'
        out.append({'id': rid(doi, q), 'question': q, 'kind': kind,
                    'category': category(r.get('field')), 'field': norm_field(r.get('field')),
                    'paper_title': clean_title(r.get('paper_title')), 'doi': doi, 'preprint': doi.startswith(PREPRINT),
                    'paper_date': (r.get('date') or '')[:10], 'status': 'open' if checked or screened else 'uncited',
                    'cited_by_count': int(float(r.get('cited_by_count') or 0)), 'citing_papers_checked': checked, 'added': today})
    return out


def load(root=ROOT):
    """Every stored row, as dicts, in stored order."""
    d = root / DIR
    if not (d / 'index.json').exists():
        return []
    idx = json.loads((d / 'index.json').read_text())
    rows = []
    for c in idx['categories']:
        for f in c['files']:
            rows += [dict(zip(idx['fields'], r)) for r in json.loads((d / f).read_text())['rows']]
    # A save interrupted mid-swap mixes old and new files; refuse it rather than re-saving a corrupt set.
    if not len(rows) == len({r['id'] for r in rows}) == idx['total']:
        raise SystemExit(f'{DIR} is inconsistent ({len(rows)} rows, index says {idx["total"]}); restore it from git')
    return rows


def newest(rows):
    return sorted(rows, key=lambda r: (r['paper_date'], r['id']), reverse=True)


def counts(rows, key, keys):
    return {k: sum(r[key] == k for r in rows) for k in keys}


def save(rows, root=ROOT, today=None):
    final = root / DIR
    final.mkdir(parents=True, exist_ok=True)
    # A unique temp folder on the same filesystem (os.replace is atomic per file), removed on success and on failure.
    with tempfile.TemporaryDirectory(dir=final.parent, prefix='.research-problems-') as tmp:
        _write(Path(tmp), final, rows, today)


def _write(d, final, rows, today):
    by = {}
    for r in rows:
        by.setdefault(r['category'], []).append(r)
    dump = lambda name, data: (d / name).write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n')
    cats = []
    for key, label in [(k, v) for k, v, _ in CATEGORIES] + [OTHER]:
        items = newest(by.get(key, []))
        if not items:
            continue
        files = []
        for i in range(0, len(items), PART):
            files.append(f'{key}-{i // PART + 1}.json')
            dump(files[-1], {'category': key, 'rows': [[r[f] for f in FIELDS] for r in items[i:i + PART]]})
        cats.append({'id': key, 'label': label, 'count': len(items), 'by_status': counts(items, 'status', STATUS),
                     'by_kind': counts(items, 'kind', KIND), 'files': files})
    cats.sort(key=lambda c: -c['count'])
    dump('recent.json', {'category': '', 'rows': [[r[f] for f in FIELDS] for r in newest(rows)[:RECENT]]})
    idx = {'name': NAME, 'about': ABOUT, 'license': LICENSE, 'license_id': LICENSE_ID, 'license_url': LICENSE_URL,
           'attribution': ATTRIBUTION, 'warranty': NO_WARRANTY, 'third_party': THIRD_PARTY,
           'updated': today or date.today().isoformat(), 'total': len(rows),
           'by_status': counts(rows, 'status', STATUS), 'by_kind': counts(rows, 'kind', KIND), 'status': STATUS, 'kind': KIND,
           'downloads': {'csv': HF_FILES + 'open-problems.csv', 'json': HF_FILES + 'open-problems.json'},
           'fields': FIELDS, 'recent': 'recent.json', 'categories': cats}
    (d / 'index.json').write_text(json.dumps(idx, ensure_ascii=False, indent=1) + '\n')
    new = sorted(p.name for p in d.glob('*.json'))
    # index.json last, so the folder is never empty and the index never lists a file that is not in place yet;
    # stale files go only after the new set is complete.
    for name in sorted(new, key=lambda n: n == 'index.json'):
        os.replace(d / name, final / name)
    for old in final.glob('*.json'):
        if old.name not in new:
            old.unlink()


ABOUT = ('Open questions paraphrased from recent paper abstracts and full texts, sorted by field. Screening used '
         'citing papers from Europe PMC for the original batches. Later batches may also use other citation indexes '
         'and targeted literature searches. The status open means no answer was found in the sources checked. '
         'The historical status value uncited means no screen was performed. Some rows with that value have indexed '
         'citations. The kind identifies open questions and untested extensions or validations.')


def import_csvs(paths, root=ROOT):
    today = date.today().isoformat()
    rows = load(root)
    seen = {r['id'] for r in rows}
    texts = {r['question'].lower() for r in rows}
    added = 0
    for p in paths:
        for r in from_csv(p, today):
            if r['id'] in seen or r['question'].lower() in texts:
                continue
            seen.add(r['id']); texts.add(r['question'].lower()); rows.append(r); added += 1
    save(rows, root, today)
    print(f'added {added}, total {len(rows)}')


def release(out, root=ROOT):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = load(root)
    with open(out / 'open-problems.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    (out / 'open-problems.json').write_text(json.dumps(rows, ensure_ascii=False) + '\n')
    (out / 'README.md').write_text(readme(json.loads((root / DIR / 'index.json').read_text())))
    print(len(rows), 'rows written to', out)


def readme(idx):
    sys.path.insert(0, str(ROOT / 'scripts'))
    from build_hf_dataset import size_category
    cats = '\n'.join(f'| {c["label"]} | {c["count"]:,} |' for c in idx['categories'])
    st, kd = idx['by_status'], idx['by_kind']
    return f'''---
license: cc-by-4.0
language: [en]
pretty_name: Open problems in science
size_categories: [{size_category(idx['total'])}]
task_categories: [text-classification, question-answering]
tags: [science, open-problems, research-questions, literature-mining]
---
# Open problems in science

{idx["total"]:,} questions and untested extensions extracted from recent papers, sorted into
{len(idx["categories"])} fields. Maintained by [AI Science Tracker](https://aisciencetracker.org/research-problems.html),
updated {idx["updated"]}.

{ABOUT}

- Screened against later literature, no answer found (`open`): {st["open"]:,}. Not screened (`uncited`): {st["uncited"]:,}.
- Open questions (`question`): {kd["question"]:,}. Untested extensions or validations (`validation`): {kd["validation"]:,}.

## Files

`open-problems.csv` and `open-problems.json`, one row per question.

| Column | Meaning |
|---|---|
| id | Stable identifier (`op-` and 12 hex characters) |
| question | A paraphrase of the open question or next step in the source paper |
| kind | `question` or `validation` (untested extension or validation), assigned by a keyword rule or during review |
| category | One of the fields below |
| field | The finer field the model assigned |
| paper_title, doi, paper_date | The paper the question comes from |
| preprint | True when the DOI belongs to a preprint server |
| status | `open`: screened and no answer was found. `uncited`: historical value for unscreened rows |
| cited_by_count, citing_papers_checked | Citations found in the index used for the batch, and how many later citing papers were read. A targeted search can be completed even if no later citing papers were indexed. |
| added | Date the row entered the dataset |

| Field | Questions |
|---|---|
{cats}

## Limits

Paraphrases may simplify or misread a paper, especially when based on the abstract.
Citation indexes and targeted searches have incomplete coverage, so screening can miss an answer. Many questions are next steps a single study leaves untested
rather than long-standing problems. Preprints are not peer reviewed.

## License and attribution

[CC BY 4.0]({LICENSE_URL}). You may copy, share and adapt the data for any purpose, including commercially, if you
credit **AI Science Tracker** with a link, for example: "{ATTRIBUTION}", link the license and say if you changed
the data. {THIRD_PARTY} {NO_WARRANTY}
'''


def n(x):
    return f'{x:,}'


SCRIPT = '''<script>
(() => {
  const DIR = "%s", STATUS = %s, KIND = %s, step = 20;
  const $ = id => document.getElementById(id);
  const list = $("rp-list"), more = $("rp-more"), count = $("rp-count"), q = $("rp-q"), st = $("rp-status"),
    kd = $("rp-kind"), cat = $("rp-category"), bars = [...document.querySelectorAll("#rp-chart .riga")];
  let idx, label = {}, shown = [], limit = step, token = 0;
  const cache = {};
  const n = x => x.toLocaleString("en-GB");
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; };
  const fmt = d => d ? new Date(d + "T00:00:00Z").toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"}) : "";
  function item(r) {
    const card = el("article", null, "voce"); card.id = r.id;
    card.append(el("h3", r.question));
    const meta = el("p", null, "voce-meta");
    meta.append(el("span", label[r.category], "etich"), " ", el("span", KIND[r.kind], "etich"), " ",
      el("span", STATUS[r.status], r.status === "open" ? "etich ok" : "etich"));
    if (r.preprint) meta.append(" ", el("span", "Preprint", "etich"));
    const src = el("p", null, "tech"), a = el("a", r.paper_title || r.doi);
    const arxiv = r.doi.match(/^10\.48550\/arxiv\.(\d{4}\.\d{4,5})$/i);
    a.href = arxiv ? "https://arxiv.org/abs/" + arxiv[1] : "https://doi.org/" + encodeURI(r.doi).replace(/[#?]/g, encodeURIComponent);
    src.append("Source: ", a, r.paper_date ? ", " + fmt(r.paper_date) : "", ".");
    card.append(meta, src);
    return card;
  }
  // Each file is fetched once; rows keep a lowercase copy of their searchable text.
  const part = f => cache[f] ??= fetch(DIR + "/" + f).then(r => { if (!r.ok) throw r; return r.json(); })
    .then(d => d.rows.map(x => { const r = Object.fromEntries(idx.fields.map((k, i) => [k, x[i]]));
      r.text = (r.question + " " + r.paper_title + " " + r.field + " " + r.doi + " " + r.id).toLowerCase(); return r; }))
    .catch(e => { delete cache[f]; throw e; });
  async function load(c, all, me) {
    if (!c && !all) return part(idx.recent);
    const files = idx.categories.filter(x => !c || x.id === c).flatMap(x => all ? x.files : x.files.slice(0, 1));
    const out = [];
    for (let i = 0; i < files.length; i += 4) {  // a few files at a time, so a new search can stop an old one
      if (me !== token) return null;
      if (files.length > 4) count.textContent = "Searching " + n(Math.min(i + 4, files.length)) + " of " + n(files.length) + " files (about 0.6 MB each)…";
      out.push(...(await Promise.all(files.slice(i, i + 4).map(part))).flat());
    }
    return out;
  }
  function draw(reset) {
    const from = reset ? 0 : list.children.length;
    if (reset) list.replaceChildren();
    list.append(...shown.slice(from, limit).map(item));
    more.hidden = shown.length <= limit;
  }
  async function filter() {
    const me = ++token, text = q.value.trim().toLowerCase(), c = cat.value;
    bars.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.cat === c)));
    const p = new URLSearchParams();
    [["category", c], ["kind", kd.value], ["status", st.value], ["q", q.value.trim()]].forEach(([k, v]) => v && p.set(k, v));
    history.replaceState(null, "", (p.toString() ? "?" + p : location.pathname) + location.hash);
    count.setAttribute("aria-busy", "true");
    let rows;
    try { rows = await load(c, !!text, me); } catch { if (me === token) { count.removeAttribute("aria-busy"); count.textContent = "The questions could not be loaded. Download the full dataset below."; } return; }
    if (rows === null || me !== token) return;
    const words = text.split(/\\s+/).filter(Boolean);
    shown = rows.filter(r => (!st.value || r.status === st.value) && (!kd.value || r.kind === kd.value) && words.every(w => r.text.includes(w)));
    if (!c && !text) shown.sort((a, b) => b.paper_date.localeCompare(a.paper_date));
    const scope = c ? label[c] : "all fields", total = c ? idx.categories.find(x => x.id === c).count : idx.total;
    count.textContent = !shown.length ? "No questions match."
      : text ? n(shown.length) + " questions match in " + scope + "."
      : (st.value || kd.value) ? n(shown.length) + " of the " + n(rows.length) + " most recent questions in " + scope + " match; search to look through all " + n(total) + "."
      : "The most recent of " + n(total) + " questions in " + scope + "; search to look through all of them.";
    count.removeAttribute("aria-busy");
    limit = step; draw(true);
  }
  fetch(DIR + "/index.json").then(r => r.json()).then(d => {
    idx = d; idx.categories.forEach(c => label[c.id] = c.label);
    const p = new URLSearchParams(location.search);
    cat.value = p.get("category") || ""; st.value = p.get("status") || ""; kd.value = p.get("kind") || ""; q.value = p.get("q") || "";
    if (cat.value && !label[cat.value]) cat.value = "";
    $("rp-filters").hidden = false; more.hidden = false;
    if (location.search) filter();
  }).catch(() => { count.textContent = "The questions could not be loaded. Download the full dataset below."; });
  let wait;
  q.addEventListener("input", () => { clearTimeout(wait); wait = setTimeout(filter, 300); });
  [st, kd, cat].forEach(e => e.addEventListener("input", filter));
  bars.forEach(b => b.addEventListener("click", () => { cat.value = cat.value === b.dataset.cat ? "" : b.dataset.cat; filter(); }));
  $("rp-reset").addEventListener("click", () => { q.value = st.value = kd.value = cat.value = ""; filter(); });
  more.addEventListener("click", async () => {
    // The prerendered cards have no data behind them until the first filter runs.
    if (!shown.length) { await filter(); }
    limit += step; draw(false);
  });
})();
</script>
'''


def card(r):
    tags = [LABEL[r['category']], KIND[r['kind']]]
    meta = ''.join(f'<span class="etich">{esc(t)}</span> ' for t in tags)
    meta += f'<span class="etich{" ok" if r["status"] == "open" else ""}">{esc(STATUS[r["status"]])}</span>'
    meta += ' <span class="etich">Preprint</span>' if r['preprint'] else ''
    when = date.fromisoformat(r['paper_date']).strftime('%-d %b %Y') if r['paper_date'] else ''
    arxiv = re.fullmatch(r'10\.48550/arxiv\.(\d{4}\.\d{4,5})', r['doi'], re.I)
    source = f'https://arxiv.org/abs/{arxiv[1]}' if arxiv else f'https://doi.org/{quote(r["doi"], safe="/")}'
    return (f'<article class="voce" id="{r["id"]}"><h3>{esc(r["question"])}</h3><p class="voce-meta">{meta}</p>'
            f'<p class="tech">Source: <a href="{esc(source)}">{esc(r["paper_title"] or r["doi"])}</a>'
            f'{", " + when if when else ""}.</p></article>')


def build(root=ROOT):
    path = root / DIR / 'index.json'
    if not path.exists():
        return
    idx = json.loads(path.read_text())
    recent = [dict(zip(idx['fields'], r)) for r in json.loads((root / DIR / idx['recent']).read_text())['rows']]
    top = max(c['count'] for c in idx['categories'])
    chart = ''.join(f'<button type="button" class="riga" data-cat="{c["id"]}" aria-pressed="false" title="{esc(c["label"])}">'
                    f'<span class="et">{esc(c["label"])}</span><span class="bin"><span class="bar" style="width:{c["count"] / top * 100:.1f}%"></span></span>'
                    f'<span class="val">{n(c["count"])}</span></button>' for c in idx['categories'])
    options = ''.join(f'<option value="{c["id"]}">{esc(c["label"])}</option>' for c in idx['categories'])
    statuses = ''.join(f'<option value="{k}">{esc(v)}</option>' for k, v in STATUS.items())
    kinds = ''.join(f'<option value="{k}">{esc(v)}</option>' for k, v in KIND.items())
    st, kd = idx['by_status'], idx['by_kind']
    first = ''.join(card(r) for r in recent[:20])
    updated = f'<time datetime="{idx["updated"]}">{date.fromisoformat(idx["updated"]).strftime("%-d %b %Y")}</time>'
    body = f'''<section class="banda banda-bassa" aria-labelledby="titolo-pagina">
  <div class="wrap">
    <h1 id="titolo-pagina">{NAME}</h1>
    <p class="lead">{n(idx["total"])} questions and untested next steps extracted from recent papers, sorted into {len(idx["categories"])} fields. {n(st["open"])} were screened and no answer was found; {n(st["uncited"])} are not screened. Free to reuse under {LICENSE} with credit and a link. Each question links to the paper it comes from, so a researcher or an AI agent can check it against the source before relying on it.</p>
  </div>
</section>

<main id="content" tabindex="-1" class="wrap prosa">
  <section aria-labelledby="rp-what">
    <h2 id="rp-what">What this is</h2>
    <p>Each question paraphrases a gap in a recent paper. The original batches used abstracts found through <a href="https://europepmc.org/">Europe PMC</a>. Other batches also read preprints and journal articles.</p>
    <p>Screening checks whether later papers answer the question. It can include targeted searches for related work in addition to reading papers listed by citation indexes. The screen found no answer for {n(st["open"])} records. The remaining {n(st["uncited"])} are unscreened. The collection includes {n(kd["question"])} open questions and {n(kd["validation"])} untested extensions or validations. Updated {updated}.</p>
    <p>The <a href="open-problems-dossier.html">Open problems dossier</a> explains how the questions were extracted and screened, and what the counts do and do not show.</p>
  </section>

  <section id="charts" aria-labelledby="rp-fields">
    <h2 id="rp-fields">Questions by field</h2>
    <p>Select a field to list its questions; select it again to clear.</p>
    <div class="righe" id="rp-chart" role="group" aria-label="Filter the questions by field">{chart}</div>
  </section>

  <section aria-labelledby="rp-browse">
    <h2 id="rp-browse">Browse the questions</h2>
    <div class="filtri" id="rp-filters" hidden>
      <div class="campi">
        <input type="search" id="rp-q" aria-label="Search questions" placeholder="Search questions, papers or DOIs">
        <select id="rp-category" aria-label="Field"><option value="">All fields</option>{options}</select>
        <select id="rp-kind" aria-label="Kind of question"><option value="">Any kind</option>{kinds}</select>
        <select id="rp-status" aria-label="Literature screening"><option value="">Any screening</option>{statuses}</select>
        <button type="button" id="rp-reset">Reset</button>
      </div>
    </div>
    <noscript><p>Search and filters need JavaScript. The 20 most recent questions are below; the full dataset is under Download and reuse.</p></noscript>
    <p id="rp-count" aria-live="polite">The 20 most recent of {n(idx["total"])} questions.</p>
    <div id="rp-list">{first}</div>
    <p><button type="button" class="badge" id="rp-more" hidden>Show more</button></p>
  </section>

  <section aria-labelledby="rp-download">
    <h2 id="rp-download">Download and reuse</h2>
    <ul>
      <li>Full dataset: <a href="{HF_FILES}open-problems.csv">open-problems.csv</a> and <a href="{HF_FILES}open-problems.json">open-problems.json</a>, with a dataset card, on <a href="https://huggingface.co/datasets/{HF_DATASET}">Hugging Face</a>; also on <a href="https://www.kaggle.com/datasets/{KAGGLE_DATASET}">Kaggle</a>. Updated with every new batch.</li>
      <li>By field, as JSON: <a href="{DIR}/index.json">index.json</a> lists every file and the counts.</li>
      <li>For AI assistants: the <a href="dataset.html#mcp">MCP server</a> at <code>https://mcp.aisciencetracker.org/mcp</code> has <code>search_open_problems</code> and <code>get_open_problems_summary</code>.</li>
    </ul>
    <p><strong>License: <a href="{LICENSE_URL}">{LICENSE}</a>.</strong> You may copy, share and adapt the data for any purpose, including commercial use, if you credit AI Science Tracker with a link to this page, link the license and say if you changed the data. For example: <q>{esc(ATTRIBUTION)}</q>.</p>
    <p>{esc(THIRD_PARTY)} {esc(NO_WARRANTY)}</p>
  </section>

  <section aria-labelledby="rp-limits">
    <h2 id="rp-limits">Limits</h2>
    <p>Read the source paper before relying on its paraphrase. A literature screen can miss answers because of incomplete indexing, search limits or evidence available only in full text. Many questions are next steps a single study leaves untested rather than long-standing problems, and papers marked Preprint are not peer reviewed. These questions are not discoveries and do not change the catalog counts. For open math problems attacked by AI agents, see <a href="open-problems.html">Math attack</a>.</p>
  </section>
</main>
''' + SCRIPT % (DIR, json.dumps(STATUS), json.dumps(KIND))
    page = (site_root(root) / 'contact.html').read_text()
    page = re.sub(r'<section class="banda.*?</main>\n', lambda m: body, page, count=1, flags=re.S)
    page = re.sub(r'<link rel="alternate" hreflang=[^>]*>\n|<meta property="og:locale:alternate"[^>]*>\n', '', page)
    page = page.replace('<title>Contact · AI Science Tracker</title>', f'<title>{TITLE}</title>')
    page = re.sub(r'(<meta (?:name|property)="(?:description|og:description|twitter:description)" content=")[^"]*', lambda m: m.group(1) + esc(DESCRIPTION), page)
    page = re.sub(r'(<meta (?:name|property)="(?:og:title|twitter:title)" content=")[^"]*', lambda m: m.group(1) + esc(TITLE), page)
    page = re.sub(r'(<meta (?:name|property)="(?:og:image:alt|twitter:image:alt)" content=")[^"]*', lambda m: m.group(1) + esc(NAME + ', AI Science Tracker'), page)
    page = page.replace(f'{SITE}contact.html', f'{SITE}{PAGE}')
    page = page.replace(f'<a href="{PAGE}">', f'<a href="{PAGE}" aria-current="page">', 1)
    import generate_share as gs
    ld = gs.jsonld({'@context': 'https://schema.org/', '@type': 'Dataset', 'name': NAME, 'description': DESCRIPTION,
                    'url': SITE + PAGE, 'inLanguage': 'en', 'dateModified': idx['updated'], 'license': LICENSE_URL,
                    'creditText': ATTRIBUTION, 'creator': gs.CREATOR, 'publisher': gs.PUBLISHER, 'isAccessibleForFree': True,
                    'isBasedOn': 'https://europepmc.org/', 'keywords': ['open problems', 'research questions', 'unanswered questions in science'],
                    'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'text/csv', 'contentUrl': HF_FILES + 'open-problems.csv'},
                                     {'@type': 'DataDownload', 'encodingFormat': 'application/json', 'contentUrl': HF_FILES + 'open-problems.json'}]})
    page = page.replace('</head>', f'<link rel="alternate" type="application/json" href="{SITE}{DIR}/index.json">\n{ld}\n</head>', 1)
    assert 'Contact · AI' not in page and 'contact-privacy' not in page, 'frame substitution failed'
    (site_root(root) / PAGE).write_text(page)


if __name__ == '__main__':
    if '--import' in sys.argv:
        import_csvs(sys.argv[sys.argv.index('--import') + 1:])
    elif '--release' in sys.argv:
        release(sys.argv[sys.argv.index('--release') + 1])
    else:
        sys.path.insert(0, str(ROOT / 'scripts'))
        build()
