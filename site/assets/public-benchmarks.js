/* Independently licensed evidence: no cross-benchmark ranking or model-name joins. */
globalThis.AST_t ||= (en, vars) => {
  const table = globalThis.AST_MESSAGES;
  let s = table && Object.prototype.hasOwnProperty.call(table, en) && typeof table[en] === 'string' ? table[en] : en;
  if (vars) for (const key of Object.keys(vars)) s = s.split('{' + key + '}').join(String(vars[key]));
  return s;
};
(() => {
  const tr = globalThis.AST_t;
  const el = id => document.getElementById(id);
    const dateLocale = globalThis.AST_INTL_LOCALE || 'en-GB';
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const number = value => value == null ? tr('Not reported') : Number(value).toLocaleString(dateLocale, {maximumFractionDigits: 4});
  const date = value => value ? new Date(value.slice(0, 10) + 'T00:00:00Z').toLocaleDateString(dateLocale, {day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}) : tr('Not reported');
  // Repository paths resolve from the site root, also on locale pages one folder down.
  const link = (url, label) => `<a href="${escape(/^(?:[a-z][\w+.-]*:|\/|#)/i.test(url) ? url : (globalThis.AST_SITE_ROOT || '') + url)}">${escape(label)}</a>`;
  // Source names read "Benchmark · our selection label": the benchmark name stays, the label is ours.
  const sourceName = name => { const i = String(name).indexOf(' · '); return i < 0 ? name : name.slice(0, i + 3) + tr(name.slice(i + 3)); };
  let registry = null, current = null;
  const snapshots = new Map();
  function updateURL() {
    const url = new URL(location.href);
    url.searchParams.set('evidence', current.id);
    url.searchParams.set('evidence-slice', el('metric-slice').value);
    history.replaceState(null, '', url);
  }
  function details(record) {
    return `<details class="source-details"><summary>${tr('Configuration and source values')}</summary>${Object.entries(record.details).map(([key,value]) => `<p><b>${escape(key)}:</b> ${escape(typeof value === 'object' && value !== null ? JSON.stringify(value) : key === 'Organization' && typeof value === 'string' ? value.split(/,(?! )/).join(', ') : value ?? tr('Not reported'))}</p>`).join('')}<p>${escape(tr('Record: {id}.', {id: record.id}))} ${link(record.source_url, tr('Original numerical source'))}.</p></details>`;
  }
  function interval(record) {
    if (!record.interval) return '';
    const range = record.interval;
    return `<small>${escape(tr('{level}% CI: {low}–{high} {unit}', {level: range.level_percent, low: number(range.low), high: number(range.high), unit: range.unit}))}</small>${record.caution ? `<small>${escape(tr(record.caution))}</small>` : ''}`;
  }
  function render() {
    if (!current) return;
    const group = el('metric-slice').value, query = el('metric-search').value.trim().toLowerCase();
    const rows = current.records.filter(r => r.comparison_group === group &&
      `${r.model} ${JSON.stringify(r.details)}`.toLowerCase().includes(query));
    const units = [...new Set(rows.map(r => tr(r.unit)))].join(', ');
    el('metric-count').textContent = tr('{n} of {total} source observations shown · {units} · retrieved {date}. Source order retained; counts are not unique models.', {n: rows.length.toLocaleString(dateLocale), total: current.records.length.toLocaleString(dateLocale), units: units || tr('no matching observations'), date: date(current.retrieved_on)});
    el('metric-count-summary').textContent = tr('{n} source observations shown', {n: rows.length.toLocaleString(dateLocale)});
    el('metric-results').innerHTML = `<caption>${escape(sourceName(current.name))} — ${escape(group)}</caption><thead><tr><th scope="col">${tr('Exact source label and configuration')}</th><th scope="col">${tr('Source score')}</th><th scope="col">${tr('Source date')}</th></tr></thead><tbody>${rows.map(r => `<tr><th scope="row">${escape(r.model)}${details(r)}</th><td>${number(r.value)} ${escape(tr(r.unit))}${interval(r)}<small>${escape(tr(r.direction))}</small></td><td>${date(r.date)}<small>${escape(tr(r.date_basis))}</small></td></tr>`).join('') || `<tr><td colspan="3">${tr('No source observations match this search.')}</td></tr>`}</tbody>`;
  }
  function selectSource(preferredSlice, clearQuery = true) {
    if (!registry) return;
    const source = registry.sources.find(s => s.id === el('metric-source').value);
    current = snapshots.get(source.id);
    el('metric-context').innerHTML = `<h3>${escape(sourceName(source.name))}</h3><p>${escape(tr(source.scope))}</p><p>${escape(tr(source.selection))}</p><p><b>${tr('Maintenance:')}</b> ${escape(tr(source.maintenance))}</p>${source.source_status?.page_last_updated ? `<p><b>${tr('Source page notice:')}</b> ${date(source.source_status.page_last_updated)}. ${source.citation_url ? link(source.citation_url, tr('Research paper')) : ''}</p>` : ''}<p><b>${tr('Attribution:')}</b> ${escape(tr(source.attribution))}. ${link(source.license_url, source.license)} · ${link(source.license_notice, tr('Full license notice'))} · ${link(source.path + '?v=' + source.sha256, tr('Download this attributed JSON'))} · ${link(source.source_url, tr('Original source'))}.</p>`;
    const groups = [...new Set(current.records.map(r => r.comparison_group))];
    el('metric-slice').innerHTML = groups.map(group => `<option value="${escape(group)}">${escape(group)}</option>`).join('');
    el('metric-slice').value = groups.includes(preferredSlice) ? preferredSlice : groups[0];
    el('metric-slice').disabled = false; el('metric-search').disabled = false;
    if (clearQuery) el('metric-search').value = '';
    render();
  }
  el('metric-source').addEventListener('change', () => {selectSource(); if (current) updateURL();});
  el('metric-slice').addEventListener('change', () => {if (!current) return; render(); updateURL();});
  el('metric-search').addEventListener('input', render);
  globalThis.PublicBenchmarks = {reset() {
    registry = null; current = null; snapshots.clear();
    ['metric-source','metric-slice','metric-context','metric-count','metric-count-summary','metric-results','metric-directory'].forEach(id => el(id).replaceChildren());
    ['metric-source','metric-slice','metric-search'].forEach(id => {el(id).disabled = true;});
  }, init(loaded) {
    const data = loaded.data['benchmark-registry'];
    if (!data?.sources?.length) throw Error('Benchmark registry is empty');
    const next = new Map();
    for (const source of data.sources) {
      const id = 'benchmark-' + source.id, value = loaded.data[id];
      if (!value || value.id !== source.id || !value.records?.length || value.license !== source.license || value.records.length !== source.record_count || loaded.hashes[id] !== source.sha256) throw Error('Numerical snapshot does not match registry');
      next.set(source.id, value);
    }
    registry = data; snapshots.clear(); next.forEach((value, id) => snapshots.set(id, value));
    el('metric-source').innerHTML = registry.sources.map(s => `<option value="${escape(s.id)}">${escape(sourceName(s.name))}</option>`).join('');
    el('metric-source').disabled = false;
    el('metric-directory').innerHTML = registry.sources.map(s => `<details class="source-details"><summary>${escape(sourceName(s.name))} · ${escape(s.license)} · ${escape(tr('{n} observations', {n: s.record_count.toLocaleString(dateLocale)}))}</summary><p>${escape(tr(s.scope))}</p><p><b>${tr('Selection:')}</b> ${escape(tr(s.selection))}</p><p><b>${tr('Maintenance:')}</b> ${escape(tr(s.maintenance))}</p><p><b>${tr('Credit:')}</b> ${escape(tr(s.attribution))}. ${link(s.license_url, s.license)} · ${link(s.license_notice, tr('License text'))} · ${link(s.path, tr('Attributed JSON'))} · ${link(s.source_url, tr('Original source'))}.</p></details>`).join('');
    const params = new URLSearchParams(location.search);
    el('metric-source').value = registry.sources.some(s => s.id === params.get('evidence')) ? params.get('evidence') : registry.sources[0].id;
    selectSource(params.get('evidence-slice'), false);
  }};
})();
