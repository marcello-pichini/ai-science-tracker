/* Component metadata from the same exact-byte manifest used by collection views. */
(() => {
  const tr = (en, vars) => globalThis.AST_t ? AST_t(en, vars) : en;
  const LOCALE = globalThis.AST_INTL_LOCALE || 'en-GB';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const displayDate = value => /^\d{4}-\d{2}-\d{2}(?:T.*)?$/.test(value || '') ? new Date(value.slice(0, 10) + 'T12:00:00Z').toLocaleDateString(LOCALE, {day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}) : tr('Not recorded');
  const dates = value => Object.entries(value).map(([key, date]) => `${esc(tr('{label}:', {label: tr(key.replaceAll('_', ' '))}))} ${typeof date === 'object' && date ? displayDate(date.first) + '–' + displayDate(date.last) : displayDate(date)}`).join('<br>');
  CatalogData.run([], loaded => {
    const components = loaded.manifest.components;
    document.getElementById('dataset-components').innerHTML = Object.entries(components).filter(([id]) => !id.endsWith('-csv')).map(([id, component]) => {
      const csv = components[id + '-csv'];
      // Benchmark labels read "Benchmark · our selection label": only the label after the dot is ours.
      const cut = id.startsWith('benchmark-') ? component.label.indexOf(' · ') : -1;
      const name = cut < 0 ? tr(component.label) : component.label.slice(0, cut + 3) + tr(component.label.slice(cut + 3)), root = globalThis.AST_SITE_ROOT || '';
      const source = component.source_urls.map((url, i) => `<a href="${esc(url)}" aria-label="${esc(tr('Source {n}', {n: i + 1}) + ', ' + name)}">${esc(tr('Source {n}', {n: i + 1}))}</a>`).join(' · ') || tr('Catalog source-label classification');
      const license = component.license_url ? `<a href="${esc(component.license_url)}">${esc(tr(component.license))}</a>` : esc(tr(component.license));
      const kind = component.path.endsWith('.csv') ? 'CSV' : 'JSON';
      const format = `<a href="${esc(root + component.path)}?v=${esc(component.sha256)}" aria-label="${esc(kind + ', ' + name)}">${kind}</a>${csv ? ` · <a href="${esc(root + csv.path)}?v=${esc(csv.sha256)}" aria-label="${esc('CSV, ' + name)}">CSV</a>` : ''}`;
      const doi = component.catalog_doi ? `<a href="${esc(component.catalog_doi)}">${tr('Catalog DOI')}</a>` : tr('No component-specific DOI assigned here');
      return `<tr><th scope="row">${esc(name)}</th><td>${component.count.toLocaleString(LOCALE)} ${esc(tr(component.unit))}</td><td>${dates(component.dates)}<br>${source}</td><td>${format}<details class="source-details"><summary>SHA-256</summary><code>${esc(component.sha256)}</code>${csv ? `<p>CSV: <code>${esc(csv.sha256)}</code></p>` : ''}</details></td><td>${license}</td><td>${esc(tr(component.coverage))}</td><td>${doi}<br><a href="${esc(component.release_url)}">${tr('Repository releases')}</a><small>${esc(tr(component.doi_note))}</small></td></tr>`;
    }).join('');
  }, {clear:() => document.getElementById('dataset-components').replaceChildren()});
})();
