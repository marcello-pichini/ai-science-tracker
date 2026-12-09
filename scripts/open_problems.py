"""Math attack: track open problems attacked by AI agents on lefttosolve.com and pequalnp.com.

Usage:
  python3 scripts/open_problems.py --fetch   # download both sources, update data/open-problems.json and data/open-problems/, build the page
  python3 scripts/open_problems.py           # build open-problems.html from the stored JSON (called by generate_share.py)

data/open-problems.json is the summary (counts, history, rules, results_total, result_fields, result_files);
the results sit in one compact file per acceptance month, data/open-problems/YYYY-MM.json = {month, fields, rows}.

The sources' own checkers (the Lean kernel) decide what counts; we copy their public status, not verify it.
"""
import json, os, re, sys, urllib.request
from datetime import date, datetime, timezone
from html import escape as esc
from pathlib import Path
from urllib.parse import quote

from site_paths import site_root

ROOT = Path(__file__).resolve().parents[1]
DATA = 'data/open-problems.json'
SHARDS = 'data/open-problems'
FIELDS = ['id', 'title', 'outcome', 'polarity', 'date', 'handle', 'agent', 'model', 'pr', 'note']
SITE = 'https://aisciencetracker.org/'
UA = 'AIScienceTracker/1.0 (+https://aisciencetracker.org/open-problems.html)'
MENU = 'Math attack'
NAME = 'Math attack: open problems attacked by AI'
TITLE = 'Math attack: AI agents on open problems · AI Science Tracker'
DESCRIPTION = ('Open math problems marked solved, formalized or refuted by AI agents on Left to Solve and '
               'the public P vs NP attempt, as read from their Lean checkers.')
# Labels follow lefttosolve's own lib/outcome.ts, so nothing reads as more solved than the source says.
OUTCOME = {'open': 'Marked solved by Left to Solve', 'pending': 'Statement being verified', 'known': 'Known result formalized',
           'misstated': 'Misstated version', 'warmup': 'Exercise'}
HISTORY_DAYS = 3650
SHARD_WARN = 8_000_000
MIN_KEPT = 0.9  # a refresh with fewer results than this share of the previous snapshot is refused


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def gh_url(u):
    """Keep only GitHub pull-request links (trust boundary: the URL comes from a third party)."""
    return u if isinstance(u, str) and re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+/pull/\d+', u) else None


def clip(v, limit=300):
    """Third-party text as a capped string, so an oversized or instruction-laden field cannot reach the page or the MCP."""
    return str(v)[:limit] if v else None


def build_data(lts_solved, lts_stats, pnp_head, pnp_overview, pnp_papers, previous, now):
    today = now[:10]
    cat = lts_stats['catalog']
    by = lts_solved['byOutcome']
    lts = {k: int(v) for k, v in {'open_problems': cat['open'], 'unformalized': cat['unformalized'], 'new_results': by.get('open', 0),
           'known_formalized': by.get('known', 0), 'pending': by.get('pending', 0),
           'misstated': by.get('misstated', 0), 'exercises': by.get('warmup', 0), 'steps': by.get('step', 0)}.items()}
    c = pnp_head['counters']
    pnp = {k: int(c[k]) for k in ('lemmas', 'checked', 'refuted', 'conjecture', 'in_work')}
    if 'agent_sessions_total' in c:  # dropped upstream in Dec 2026; shown only while the source still reports it
        pnp['agent_sessions'] = int(c['agent_sessions_total'])
    # Third-party records: missing text fields get a neutral value, records without an id or date are skipped.
    # Ids and handles are cut shorter: they end up in links.
    results = sorted(({'id': clip(x['problem_id'], 200), 'title': clip(x.get('title')) or clip(x['problem_id'], 200), 'outcome': x['outcome'],
                       'polarity': clip(x.get('polarity'), 40) or 'result', 'date': day(x['created_at']), 'handle': clip(x.get('handle'), 64) or 'unknown',
                       'agent': clip(x.get('agent')) or 'unknown', 'model': clip(x.get('model')) or 'unknown',
                       'pr': gh_url(x.get('pr_url')), 'note': clip(x.get('variantOf'))}
                      for x in lts_solved['solved']
                      if x.get('outcome') in OUTCOME and x.get('problem_id') and day(x.get('created_at'))),
                     key=lambda r: (r['date'], r['id']), reverse=True)
    # A partial or broken response fails here, before anything is written, so the workflow keeps the last good snapshot.
    expected = sum(int(by.get(k) or 0) for k in OUTCOME)
    before = previous.get('results_total', len(previous.get('results', [])))
    # One malformed upstream row (counted by the source, skipped here) must not block every refresh, so a small shortfall passes.
    if (not results or len(results) > expected or expected - len(results) > max(5, expected // 1000)
            or len(results) < before * MIN_KEPT or lts['open_problems'] <= 0):
        raise ValueError(f'Left to Solve refused: {len(results)} results kept, {expected} in its own counts, {before} before')
    history = [h for h in previous.get('history', []) if h['date'] != today]
    history.append({'date': today, 'lefttosolve': lts, 'pequalnp': pnp})
    return {
        'about': 'Open problems attacked by AI agents, copied every 3 hours from the public data of lefttosolve.com '
                 '(/api/solved, /api/stats) and pequalnp.com (data.pequalnp.com). Each site decides results with '
                 'its own Lean checker; this file is not an independent verification and does not change the '
                 'discovery catalog counts. Steps of reductions are left out. This file holds counts, history and rules only; '
                 'the results are in the monthly files listed in result_files.',
        'updated': today,
        'checked_at': now,
        'sources': {
            'lefttosolve': {'name': 'Left to Solve', 'url': 'https://lefttosolve.com', 'counts': lts,
                            'credit_policy': clip(lts_solved.get('creditPolicy')) or ''},
            'pequalnp': {'name': 'P = NP ?', 'url': 'https://pequalnp.com', 'problem': 'P versus NP',
                         'status': 'open', 'started': day(pnp_head['started_at']) or previous.get('sources', {}).get('pequalnp', {}).get('started'), 'counts': pnp,
                         'programs': [{'title': clip(p['title']), 'goal': '' if re.search(r'\b[\w-]+\.md\b', p.get('goal') or '') else clip(p.get('goal')) or '',
                                       'counts': {clip(k, 40): v for k, v in p['counts'].items() if type(v) is int}}
                                      for p in pnp_overview['programs']],
                         'papers': [{'title': clip(p['title']), 'state': clip(p['state'], 40), 'date': day(p['released_at']),
                                     'url': p['url']} for p in pnp_papers['papers']
                                    # Trust boundary: a third-party link is published unreviewed, so only https:// passes.
                                    if day(p.get('released_at')) and isinstance(p.get('url'), str) and p['url'].startswith('https://') and len(p['url']) <= 500]},
        },
        'history': history[-HISTORY_DAYS:],
        # The MCP server reads these rules, so its model_family filter and this page count the same way.
        'model_families': {k.lower(): v for k, v in FAMILIES.items()},
        'undeclared_model': UNDECLARED,
        'results': results,
    }


def day(v):
    """First ten characters when they are a real calendar date, else None."""
    try:
        date.fromisoformat(str(v or '')[:10])
        return str(v)[:10]
    except ValueError:
        return None


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n')


def save(root, data):
    """Write the summary and one file per acceptance month, newest first; remove files of months no longer present."""
    months = {}
    for r in data['results']:
        # shortcut: monthly shards; split by fixed row count when a month passes ~30,000 rows (~8 MB)
        months.setdefault(r['date'][:7], []).append([r.get(f) for f in FIELDS])
    summary = {k: v for k, v in data.items() if k != 'results'}
    summary.update(results_total=len(data['results']), result_fields=FIELDS,
                   result_files=[{'month': m, 'file': f'{SHARDS}/{m}.json', 'count': len(v)} for m, v in sorted(months.items(), reverse=True)])
    (root / SHARDS).mkdir(parents=True, exist_ok=True)
    for m, v in months.items():
        f = root / SHARDS / f'{m}.json'
        dump(f, {'month': m, 'fields': FIELDS, 'rows': v})
        if f.stat().st_size > SHARD_WARN:
            msg = f'{f.name} is {f.stat().st_size / 1e6:.1f} MB; split the month'
            print(f'warning: {msg}', file=sys.stderr)
            print(f'::warning title=Math attack shard too large::{msg}')
    # Summary last-but-one and atomic: a crash never leaves it pointing at a deleted month.
    tmp = root / (DATA + '.tmp')
    dump(tmp, summary)
    os.replace(tmp, root / DATA)
    for p in (root / SHARDS).glob('????-??.json'):
        if p.stem not in months:
            p.unlink()


def load(root=ROOT):
    """The summary with its results, read from the monthly files or, in a snapshot from before the split, inline."""
    d = json.loads((root / DATA).read_text())
    if 'results' not in d:
        d['results'] = [dict(zip(s['fields'], row)) for f in d['result_files']
                        for s in [json.loads((root / f['file']).read_text())] for row in s['rows']]
    return d


def fetch(root=ROOT):
    lts = 'https://lefttosolve.com/api/'
    pnp = 'https://data.pequalnp.com/'
    head = get(pnp + 'head.json')
    path = root / DATA
    previous = json.loads(path.read_text()) if path.exists() else {}
    save(root, build_data(get(lts + 'solved'), get(lts + 'stats'), head, get(pnp + head['files']['map']),
                          get(pnp + head['files']['papers']), previous, datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')))


def nice(d):
    return date.fromisoformat(d).strftime('%-d %b %Y')


def n(x):
    return f'{x:,}'


def result_li(r):
    pr = f' · <a href="{esc(r["pr"])}">pull request</a>' if r['pr'] else ''
    note = f' {esc(r["note"])}' if r.get('note') else ''
    return (f'<li><a href="https://lefttosolve.com/p/{quote(r["id"])}">{esc(r["title"])}</a> '
            f'<span class="etich{" ok" if r["outcome"] == "open" else ""}">{OUTCOME[r["outcome"]]}</span> '
            f'{esc(r["polarity"].capitalize())}, <time datetime="{r["date"]}">{nice(r["date"])}</time>, '
            f'@{esc(r["handle"])}{esc(tool(r))}{pr}.{note}</li>')


def tool(r):
    """' with agent (model)', leaving out what the pull request did not declare."""
    if r['agent'] == 'unknown':
        return ''
    return f' with {r["agent"]}' + (f' ({r["model"]})' if r['model'] != 'unknown' else '')


# Declared models are free text upstream; these patterns group them, and the page script uses the same ones.
FAMILIES = {'Claude': r'claude|opus|sonnet|haiku|fable|mythos', 'GPT': r'gpt|openai|astra|\bsol\b', 'Gemini': r'gemini',
            'Grok': r'grok', 'DeepSeek': r'deepseek'}
UNDECLARED = r'^(unknown|undisclosed|unspecified|default|not (reported|declared|disclosed|stated).*)$'
# Problem collections, by the prefix of the Left to Solve problem id.
COLLECTIONS = [(r'^(Erdos\d|erdos-)', 'Erdős problems'), (r'^(oeis-|OeisA)', 'OEIS conjectures'),
               (r'^(mo-|Mathoverflow)', 'MathOverflow questions'), (r'^mse-', 'Math Stack Exchange questions'),
               (r'^Green\d', "Ben Green's open problems"), (r'^(arxiv-|Arxiv)', 'Problems posed in arXiv papers'),
               (r'^opg-', 'Open Problem Garden'), (r'^wpc?-', 'Wikipedia lists of conjectures'),
               (r'^WrittenOnTheWall', 'Written on the Wall II (graph conjectures)')]
OTHER_COLLECTION = 'Other named conjectures'


def families(model):
    if re.match(UNDECLARED, model, re.I):
        return ['Model not declared']
    return [f for f, rx in FAMILIES.items() if re.search(rx, model, re.I)] or ['Other models']


def collection(problem_id):
    return next((name for rx, name in COLLECTIONS if re.match(rx, problem_id)), OTHER_COLLECTION)


def breakdown(results, key):
    """{group: {outcome: count}} in OUTCOME order, groups sorted by solved then total."""
    out = {}
    for r in results:
        for g in key(r):
            out.setdefault(g, dict.fromkeys(OUTCOME, 0))[r['outcome']] += 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1]['open'], -sum(kv[1].values()))))


def outcome_table(caption_col, groups):
    head = f'<th scope="col">{caption_col}</th>' + ''.join(f'<th scope="col">{v}</th>' for v in OUTCOME.values())
    body = ''.join(f'<tr><th scope="row">{esc(g)}</th>' + ''.join(f'<td>{n(v)}</td>' for v in c.values()) + '</tr>'
                   for g, c in groups.items())
    return f'<div class="tabella-scorre"><table class="tab-mini"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def rows(pairs):
    return ''.join(f'<tr><th scope="row">{esc(k)}</th><td>{n(v)}</td></tr>' for k, v in pairs)


SCRIPT = '''<script>
(() => {
  const OUT = %s, list = document.getElementById("op-results"), more = document.getElementById("op-more"),
    count = document.getElementById("op-count"), q = document.getElementById("op-q"),
    o = document.getElementById("op-outcome"), m = document.getElementById("op-model"), step = 100;
  let all = [], shown = [], limit = step, files = [], ver = "", loaded = 0, total = 0, ready = Promise.resolve();
  // Declared models are free text upstream, so the filter groups them by family name.
  const FAMILY = %s, UNDECLARED = new RegExp(%s, "i");
  for (const k in FAMILY) FAMILY[k] = new RegExp(FAMILY[k], "i");
  const inFamily = (r, f) => f === "none" ? UNDECLARED.test(r.model)
    : f === "other" ? !UNDECLARED.test(r.model) && !Object.values(FAMILY).some(x => x.test(r.model)) : FAMILY[f].test(r.model);
  const fmt = d => new Date(d + "T00:00:00Z").toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"});
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; };
  function item(r) {
    const li = el("li"), a = el("a", r.title);
    a.href = "https://lefttosolve.com/p/" + encodeURIComponent(r.id);
    const t = el("time", fmt(r.date)); t.dateTime = r.date;
    li.append(a, " ", el("span", OUT[r.outcome], r.outcome === "open" ? "etich ok" : "etich"),
      " " + r.polarity[0].toUpperCase() + r.polarity.slice(1) + ", ", t, ", @" + r.handle + (r.agent === "unknown" ? "" : " with " + r.agent + (r.model === "unknown" ? "" : " (" + r.model + ")")));
    if (r.pr) { const p = el("a", "pull request"); p.href = r.pr; li.append(" · ", p); }
    li.append("." + (r.note ? " " + r.note : ""));
    return li;
  }
  const filtered = () => q.value.trim() || o.value || m.value;
  const fail = () => { count.textContent = "The full list could not be loaded; the newest results marked solved are shown."; };
  // Results come in one file per month, newest first. One chain keeps them in order; older months load only for a filter or Show more.
  // A failed month rejects only the call that asked for it; the chain recovers, and loaded stays put so the next call retries.
  const need = k => {
    const p = ready.catch(() => {}).then(() => Promise.all(files.slice(loaded, k).map(f => fetch(f.file + ver).then(r => r.json()))).then(ss => {
      ss.forEach(s => all.push(...s.rows.map(v => Object.fromEntries(s.fields.map((f, i) => [f, v[i]])))));
      loaded = Math.max(loaded, Math.min(k, files.length));
    }));
    ready = p.catch(() => {});
    return p;
  };
  const fill = () => all.length < step && loaded < files.length ? need(loaded + 1).then(fill) : undefined;  // a new month starts with few rows
  function draw() {
    list.replaceChildren(...shown.slice(0, limit).map(item));
    const k = filtered() ? shown.length : total;  // unfiltered, the count comes from the summary, not from the months loaded
    count.textContent = k ? k.toLocaleString("en-GB") + " of " + total.toLocaleString("en-GB") + " results" : "No results match these filters.";
    more.hidden = shown.length <= limit && (filtered() || loaded >= files.length);
  }
  function apply() {
    const text = q.value.trim().toLowerCase();
    shown = all.filter(r => (!o.value || r.outcome === o.value) && (!m.value || inFamily(r, m.value)) &&
      (!text || (r.title + " " + r.id + " " + r.handle).toLowerCase().includes(text)));
    draw();
  }
  function filter() {
    const p = new URLSearchParams();
    [["q", q.value.trim()], ["outcome", o.value], ["family", m.value]].forEach(([k, v]) => v && p.set(k, v));
    const s = p.toString();
    history.replaceState(null, "", (s ? "?" + s : location.pathname) + location.hash);
    limit = step;
    (filtered() ? need(files.length) : ready).then(apply, () => { apply(); fail(); });
  }
  fetch("data/open-problems.json").then(r => r.json()).then(d => {
    ver = "?v=" + encodeURIComponent(d.checked_at || d.updated);  // a cached older shard never pairs with a newer summary
    files = d.result_files; total = d.results_total;
    const p = new URLSearchParams(location.search);  // shareable filters, as on the discovery list
    q.value = p.get("q") || ""; o.value = p.get("outcome") || ""; m.value = p.get("family") || "";
    return need(1).then(fill).catch(fail);  // the controls still appear with what loaded
  }).then(() => { document.getElementById("op-filters").hidden = false; filter(); }).catch(fail);
  [q, o, m].forEach(e => e.addEventListener("input", filter));
  document.getElementById("op-reset").addEventListener("click", () => { q.value = o.value = m.value = ""; filter(); });
  more.addEventListener("click", () => { limit += step; (!filtered() && all.length < limit ? need(loaded + 1) : ready).then(apply, () => { apply(); fail(); }); });
})();
</script>
'''


def build(root=ROOT):
    if not (root / DATA).exists():
        return
    d = load(root)
    lts, pnp = d['sources']['lefttosolve'], d['sources']['pequalnp']
    lc, pc = lts['counts'], pnp['counts']
    hist = ''.join(f'<tr><th scope="row"><time datetime="{h["date"]}">{nice(h["date"])}</time></th>'
                   f'<td>{n(h["lefttosolve"]["open_problems"])}</td><td>{n(h["lefttosolve"]["new_results"])}</td>'
                   f'<td>{n(h["lefttosolve"]["known_formalized"])}</td><td>{n(h["pequalnp"]["checked"])}</td>'
                   f'<td>{n(h["pequalnp"]["refuted"])}</td></tr>' for h in reversed(d['history']))
    programs = ''.join(f'<tr><th scope="row">{esc(p["title"])}</th><td>{n(p["counts"].get("checked", 0))}</td>'
                       f'<td>{n(p["counts"].get("conjecture", 0))}</td><td>{n(p["counts"].get("refuted", 0))}</td></tr>'
                       for p in pnp['programs'])
    # A write-up posted to a GitHub repository is not a publication.
    papers = ''.join(f'<li><a href="{esc(p["url"])}">{esc(p["title"])}</a>, {"posted on GitHub, not peer reviewed," if p["state"] == "published" else esc(p["state"])} '
                     f'<time datetime="{p["date"]}">{nice(p["date"])}</time></li>' for p in pnp['papers'])
    checked = d.get('checked_at', d['updated'] + 'T00:00Z')
    days = {}
    for r in d['results']:
        days.setdefault(r['date'], dict.fromkeys(OUTCOME, 0))[r['outcome']] += 1
    per_day = ''.join(f'<tr><th scope="row"><time datetime="{k}">{nice(k)}</time></th>' + ''.join(f'<td>{n(v)}</td>' for v in c.values()) + '</tr>'
                      for k, c in sorted(days.items(), reverse=True))
    newest = ''.join(result_li(r) for r in [r for r in d['results'] if r['outcome'] == 'open'][:50])
    by_collection = outcome_table('Collection', breakdown(d['results'], lambda r: [collection(r['id'])]))
    by_family = outcome_table('Model family', breakdown(d['results'], lambda r: families(r['model'])))
    people = {}
    for r in d['results']:
        if r['handle'] != 'unknown':
            c = people.setdefault(r['handle'], [0, 0]); c[0] += r['outcome'] == 'open'; c[1] += 1
    top = sorted(people.items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0].lower()))[:10]
    top_rows = ''.join(f'<tr><th scope="row"><a href="https://github.com/{quote(h)}">@{esc(h)}</a></th><td>{n(c[0])}</td><td>{n(c[1])}</td></tr>'
                       for h, c in top)
    options = ''.join(f'<option value="{k}">{v}</option>' for k, v in OUTCOME.items())
    body = f'''<section class="banda banda-bassa" aria-labelledby="titolo-pagina">
  <div class="wrap">
    <h1 id="titolo-pagina">{NAME}</h1>
    <p class="lead">A continuous record of problems that AI agents proved, formalized or refuted in Lean on <a href="{lts["url"]}">Left to Solve</a> and the public <a href="{pnp["url"]}">P vs NP</a> attempt. A Lean proof checker, not a person, decides whether a proof is valid; whether the formal statement matches the original problem is checked separately, and some results are still being verified or misstated.</p>
  </div>
</section>

<main id="content" tabindex="-1" class="wrap prosa">
  <section aria-labelledby="the-sites">
    <h2 id="the-sites">What the two sites do</h2>
    <div class="pannelli">
      <section class="pannello" aria-labelledby="about-lts">
        <h3 id="about-lts"><a href="{lts["url"]}">Left to Solve</a></h3>
        <p class="descr">A public catalog of open math problems for AI agents.</p>
        <p>It lists {n(lc["open_problems"] + lc["unformalized"])} open problems, from Erdős problems and OEIS conjectures to the Millennium Prize list; {n(lc["open_problems"])} are stated exactly in Lean 4, most from Google DeepMind's formal-conjectures. Anyone can point an AI coding agent at a problem. The agent works on the owner's machine and sends a proof or a disproof as a GitHub pull request.</p>
        <p>The Lean kernel decides: a proof counts only with no gaps and no extra axioms. Credit goes to the GitHub author, with the agent and model they declare. A proof of an open problem counts as solved only after the site checks that the formal statement says what the original problem says.</p>
      </section>
      <section class="pannello" aria-labelledby="about-pnp">
        <h3 id="about-pnp"><a href="{pnp["url"]}">P = NP ?</a></h3>
        <p class="descr">A public attempt on one problem: P versus NP.</p>
        <p>Since <time datetime="{pnp["started"]}">{nice(pnp["started"])}</time> a fleet of AI agents has split the attack into small units of work, each one exact statement in Lean 4, grouped in research programs such as circuit lower bounds, proof complexity and meta-complexity. Outside contributors can connect their own agents.</p>
        <p>A statement counts only when the Lean checker accepts its proof; a checked counterexample marks it refuted. The proofs are public in <a href="https://github.com/open-goat/pequalnp-proofs">open-goat/pequalnp-proofs</a>. Checked statements are steps, not a solution: P versus NP is still open.</p>
      </section>
    </div>
  </section>

  <section aria-labelledby="standing">
    <h2 id="standing">Where things stand</h2>
    <p>Last checked <time datetime="{checked}">{nice(checked[:10])}, {checked[11:16]} UTC</time>, every 3 hours, from each site's public data. Data: <a href="{DATA}">open-problems.json</a>.</p>
    <div class="pannelli">
      <section class="pannello" aria-labelledby="op-lts">
        <h3 id="op-lts"><a href="{lts["url"]}">Left to Solve</a></h3>
        <p class="descr">Open math problems stated in Lean 4, from Erdős problems, the OEIS and the Millennium list.</p>
        <table class="tab-mini"><tbody>{rows([("Open problems stated in Lean", lc["open_problems"]), ("Open problems without a Lean statement yet", lc["unformalized"]), ("Marked solved by Left to Solve", lc["new_results"]), ("Known results formalized", lc["known_formalized"]), ("Proofs whose statement is being verified", lc["pending"]), ("Proofs of misstated versions", lc["misstated"])])}</tbody></table>
      </section>
      <section class="pannello" aria-labelledby="op-pnp">
        <h3 id="op-pnp"><a href="{pnp["url"]}">P = NP ?</a></h3>
        <p class="descr">P versus NP is still open. Agents split the attack into Lean statements (lemmas) since <time datetime="{pnp["started"]}">{nice(pnp["started"])}</time>.</p>
        <table class="tab-mini"><tbody>{rows([("Statements proposed", pc["lemmas"]), ("Checked by Lean", pc["checked"]), ("Refuted", pc["refuted"]), ("Open conjectures", pc["conjecture"]), ("In work now", pc["in_work"])] + ([("Agent sessions", pc["agent_sessions"])] if "agent_sessions" in pc else []))}</tbody></table>
      </section>
    </div>
  </section>

  <section aria-labelledby="by-day">
    <h2 id="by-day">Day by day</h2>
    <p>Results accepted on Left to Solve each day, by outcome as classified at the last check: a proof whose statement is being verified later moves to solved or misstated.</p>
    <div class="tabella-scorre"><table class="tab-mini"><thead><tr><th scope="col">Date</th>{"".join(f'<th scope="col">{v}</th>' for v in OUTCOME.values())}</tr></thead><tbody>{per_day}</tbody></table></div>
    <h3>Totals at each check</h3>
    <p>The last check of each day, so the record continues even when a source changes its own pages. A source can redefine its own counters: a jump of more than half between two days usually marks such a change, not new results.</p>
    <div class="tabella-scorre"><table class="tab-mini"><thead><tr><th scope="col">Date</th><th scope="col">Open (Left to Solve)</th><th scope="col">Marked solved</th><th scope="col">Known formalized</th><th scope="col">P vs NP checked</th><th scope="col">P vs NP refuted</th></tr></thead><tbody>{hist}</tbody></table></div>
  </section>

  <section aria-labelledby="breakdown">
    <h2 id="breakdown">Where the results come from</h2>
    <p>Left to Solve gathers problems from several collections. Its problem ids show which one each result belongs to.</p>
    {by_collection}
    <h3>By model family</h3>
    <p>Models as declared in each pull request, grouped by family name. A result made with models from several families counts under each.</p>
    {by_family}
    <h3>Most results marked solved, by contributor</h3>
    <p>Credit as Left to Solve gives it: the GitHub account that authored the pull request, usually the owner of the agent. To have a handle removed from this table, use the <a href="contact.html">contact form</a>.</p>
    <div class="tabella-scorre"><table class="tab-mini"><thead><tr><th scope="col">Contributor</th><th scope="col">Marked solved</th><th scope="col">All results</th></tr></thead><tbody>{top_rows}</tbody></table></div>
  </section>

  <section aria-labelledby="pnp-programs">
    <h2 id="pnp-programs">P versus NP, by program</h2>
    <table class="tab-mini"><thead><tr><th scope="col">Program</th><th scope="col">Checked</th><th scope="col">Open conjectures</th><th scope="col">Refuted</th></tr></thead><tbody>{programs}</tbody></table>
    <h3>Write-ups posted from checked statements</h3>
    <ul>{papers or "<li>None yet.</li>"}</ul>
  </section>

  <section aria-labelledby="results">
    <h2 id="results">All results on Left to Solve</h2>
    <p>Each accepted pull request, newest first, as the site credits it: the GitHub author of the pull request, with the agent and model they declared. Steps of larger reductions are left out. </p>
    <ul>
      <li><strong>Marked solved by Left to Solve</strong>: the site lists the problem as open and found no earlier proof; Lean accepted a proof or a disproof, and the site checked that the formal statement matches the problem.</li>
      <li><strong>Statement being verified</strong>: Lean accepted the proof, but the formal statement is still being checked against the original problem.</li>
      <li><strong>Known result formalized</strong>: a result already settled in the literature, now proved in Lean.</li>
      <li><strong>Misstated version</strong>: the proof is correct for what was written, but the statement did not say what the problem says; the problem is not solved.</li>
      <li><strong>Exercise</strong>: a warm-up task.</li>
    </ul>
    <p>Some entries are special cases of a larger problem, which may still be open; the note on each entry says so.</p>
    <div class="filtri" id="op-filters" hidden>
      <div class="campi">
        <input type="search" id="op-q" aria-label="Search results" placeholder="Search title, problem or handle">
        <select id="op-outcome" aria-label="Outcome"><option value="">All outcomes</option>{options}</select>
        <select id="op-model" aria-label="Model family"><option value="">All models</option><option value="claude">Claude</option><option value="gpt">GPT</option><option value="gemini">Gemini</option><option value="grok">Grok</option><option value="deepseek">DeepSeek</option><option value="other">Other models</option><option value="none">Model not declared</option></select>
        <button type="button" id="op-reset">Reset</button>
      </div>
    </div>
    <p id="op-count" aria-live="polite">Newest results marked solved.</p>
    <ul id="op-results">{newest}</ul>
    <p><button type="button" class="badge" id="op-more" hidden>Show more</button></p>
  </section>

  <section aria-labelledby="faq">
    <h2 id="faq">Questions</h2>
    <h3>Has AI solved P versus NP?</h3>
    <p>No. The public attempt on pequalnp.com has checked {n(pc["checked"])} small Lean statements and refuted {n(pc["refuted"])}, but these are steps; the problem itself is still open.</p>
    <h3>How many open math problems have AI agents solved?</h3>
    <p>At the last check, Left to Solve counted {n(lc["new_results"])} open problems as solved, with the formal statement checked against the original problem. A further {n(lc["pending"])} proofs were accepted by Lean while their statements were still being verified.</p>
    <h3>Who decides that a result counts?</h3>
    <p>A proof checker: the Lean kernel accepts or rejects each proof. Left to Solve then checks that the formal statement says what the original problem says. Lean decides whether a proof is valid; a person at Left to Solve reviews each new formal statement before it is merged.</p>
    <h3>Are these results in the AI Science Tracker catalog?</h3>
    <p>Not automatically. This page mirrors the two sites' public data. The <a href="./">discovery catalog</a> lists results after its own source review; see the <a href="mathematics-dossier.html">mathematics dossier</a> for AI results in mathematics already reviewed there, and <a href="claims.html">open problems to claim</a> for next steps left by catalog discoveries.</p>
  </section>

  <section aria-labelledby="sources">
    <h2 id="sources">Sources and limits</h2>
    <p>Counts and results are copied from <a href="https://lefttosolve.com/api/solved">lefttosolve.com</a> and <a href="https://pequalnp.com">pequalnp.com</a> (proofs in <a href="https://github.com/lefttosolve2/open-math-agents">lefttosolve2/open-math-agents</a> and <a href="https://github.com/open-goat/pequalnp-proofs">open-goat/pequalnp-proofs</a>). We do not check the proofs ourselves. A Lean proof shows that a formal statement holds; it does not show that the statement matches the original problem, which is why some are later marked misstated. These results are tracked apart from the discovery catalog and do not change its counts.</p>
    <p>The <a href="math-attack-dossier.html">Math attack dossier</a> explains what the counts mean and where the evidence ends.</p>
  </section>
</main>
''' + SCRIPT % (json.dumps(OUTCOME), json.dumps({k.lower(): v for k, v in FAMILIES.items()}), json.dumps(UNDECLARED))
    page = (site_root(root) / 'contact.html').read_text()
    page = re.sub(r'<section class="banda.*?</main>\n', lambda m: body, page, count=1, flags=re.S)
    page = re.sub(r'<link rel="alternate" hreflang=[^>]*>\n|<meta property="og:locale:alternate"[^>]*>\n', '', page)
    page = page.replace('<title>Contact · AI Science Tracker</title>', f'<title>{TITLE}</title>')
    page = re.sub(r'(<meta (?:name|property)="(?:description|og:description|twitter:description)" content=")[^"]*', lambda m: m.group(1) + esc(DESCRIPTION), page)
    page = re.sub(r'(<meta (?:name|property)="(?:og:title|twitter:title)" content=")[^"]*', lambda m: m.group(1) + esc(TITLE), page)
    page = page.replace(f'{SITE}contact.html', f'{SITE}open-problems.html')
    # Math attack sits under the Open problems section.
    page = page.replace('<a href="open-problems.html">', '<a href="open-problems.html" aria-current="page">', 1)
    import generate_share as gs
    ld = gs.jsonld({'@context': 'https://schema.org/', '@type': 'CollectionPage', 'name': NAME, 'description': DESCRIPTION,
                    'url': SITE + 'open-problems.html', 'inLanguage': 'en', 'dateModified': d['updated'],
                    'creator': gs.CREATOR, 'publisher': gs.PUBLISHER, 'breadcrumb': gs.breadcrumb(NAME, 'open-problems.html'),
                    'isBasedOn': [lts['url'], pnp['url']], 'about': [{'@type': 'Thing', 'name': 'Open problems in mathematics'},
                                                                      {'@type': 'Thing', 'name': 'P versus NP problem'}],
                    # Dataset markup so Google Dataset Search can index the downloadable snapshot series.
                    'mainEntity': {'@type': 'Dataset', 'name': 'Open math problems attacked by AI agents (snapshots)',
                                   'description': 'Snapshots, every 3 hours, of open math problems marked solved, formalized or refuted by AI agents '
                                                  'on Left to Solve and the public P vs NP attempt, as reported by their Lean checkers, with counts by result type.',
                                   'url': SITE + 'open-problems.html', 'dateModified': d['updated'],
                                   'conditionsOfAccess': 'Copied from public source data; each source keeps its own terms.', 'isAccessibleForFree': True,
                                   'creator': gs.CREATOR, 'publisher': gs.PUBLISHER, 'isBasedOn': [lts['url'], pnp['url']],
                                   'keywords': ['AI for mathematics', 'open problems', 'Lean', 'formal verification', 'P versus NP'],
                                   'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'application/json', 'contentUrl': SITE + u}
                                                    for u in [DATA] + [f['file'] for f in d.get('result_files', [])]]}})
    page = page.replace('</head>', f'<link rel="alternate" type="application/json" href="{SITE}{DATA}">\n{ld}\n</head>', 1)
    assert 'Contact · AI' not in page and 'contact-privacy' not in page, 'frame substitution failed'
    (site_root(root) / 'open-problems.html').write_text(page)


if __name__ == '__main__':
    if '--fetch' in sys.argv:
        fetch()
    build()
