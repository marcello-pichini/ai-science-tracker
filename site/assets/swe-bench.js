/* Independent source runs: no name-based joins or changes to ECI comparisons. */
(() => {
  const tr = (en, vars) => globalThis.AST_t ? AST_t(en, vars) : en;
  const LOCALE = globalThis.AST_INTL_LOCALE || 'en-GB';
  const pct = value => new Intl.NumberFormat(LOCALE, {style: 'percent', maximumFractionDigits: 2}).format(value / 100);
  const el = id => document.getElementById(id);
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const number = value => value == null ? tr('Not reported') : Number(value).toLocaleString(LOCALE, {maximumFractionDigits: 2});
  const displayDate = value => new Date(value + 'T00:00:00Z').toLocaleDateString(LOCALE, {day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
  let data, preferredVersion = null;
  function render() {
    if (!data) return;
    const version = el('swe-version').value, query = el('swe-search').value.trim().toLowerCase();
    const rows = data.records.filter(r => (version === 'all' || r.agent_version === version) && `${r.name} ${r.organization || ''} ${r.settings.join(' ')}`.toLowerCase().includes(query))
      .sort((a,b) => b.score - a.score || a.id.localeCompare(b.id));
    el('swe-count').textContent = tr('{n} of {total} evaluation runs shown. Snapshot retrieved {date}; latest included evaluation {latest}.', {n: rows.length.toLocaleString(LOCALE), total: data.records.length.toLocaleString(LOCALE), date: displayDate(data.fetched_on), latest: displayDate(data.records.map(r => r.evaluation_date).sort().at(-1))});
    el('swe-results').innerHTML = `<thead><tr><th>${tr('Model / evaluation settings')}</th><th>${tr('Agent version')}</th><th>${tr('Resolved')}</th><th>${tr('Mean cost / task')}</th><th>${tr('Evaluation date')}</th></tr></thead><tbody>${rows.map(r => `<tr><th scope="row">${escape(r.name)}<small>${escape(r.organization || tr('Organization not reported'))}</small><details class="source-details"><summary>${tr('Source configuration')}</summary><p>${escape(r.id)}</p><ul>${r.settings.map(s => `<li>${escape(s)}</li>`).join('')}</ul><p>${escape(tr('Reasoning effort: {effort}. Source team check: {check}.', {effort: r.reasoning_effort || tr('Not reported'), check: r.source_checked === true ? tr('Marked checked by source') : r.source_checked === false ? tr('Marked unchecked by source') : tr('Not stated')}))} <a href="https://www.swebench.com/">${tr('Official leaderboard')}</a></p></details></th><td>${escape(r.agent_version)}</td><td>${pct(r.score)}</td><td>${r.mean_cost_usd == null ? tr('Not reported') : '$' + number(r.mean_cost_usd)}</td><td>${displayDate(r.evaluation_date)}</td></tr>`).join('') || `<tr><td colspan="5">${tr('No evaluation runs match these filters.')}</td></tr>`}</tbody>`;
  }
  el('swe-version').addEventListener('change', () => {preferredVersion = el('swe-version').value; render();});
  el('swe-search').addEventListener('input', render);
  globalThis.SWEBench = {reset() {
    if (data) preferredVersion = el('swe-version').value;
    data = null;
    ['swe-results','swe-count','swe-version'].forEach(id => el(id).replaceChildren());
    el('swe-version').disabled = true; el('swe-search').disabled = true;
  }, init(value) {
    if (!value.records?.length) throw Error('SWE-bench export is empty');
    data = value;
    const versions = [...new Set(data.records.map(r => r.agent_version))].sort((a,b) => b.localeCompare(a, 'en', {numeric:true}));
    el('swe-version').innerHTML = versions.map(v => `<option value="${escape(v)}">${escape(tr('mini-SWE-agent {version}', {version: v}))}</option>`).join('') + `<option value="all">${tr('All versions (settings differ)')}</option>`;
    el('swe-version').value = preferredVersion === 'all' || versions.includes(preferredVersion) ? preferredVersion : versions[0];
    el('swe-version').disabled = false; el('swe-search').disabled = false;
    render();
  }};
})();
