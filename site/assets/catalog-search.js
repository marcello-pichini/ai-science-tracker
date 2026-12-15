/* Literal, inspectable search across independently counted collections. */
globalThis.AST_t ||= (en, vars) => {
  const table = globalThis.AST_MESSAGES;
  let s = table && Object.prototype.hasOwnProperty.call(table, en) && typeof table[en] === 'string' ? table[en] : en;
  if (vars) for (const key of Object.keys(vars)) s = s.split('{' + key + '}').join(String(vars[key]));
  return s;
};
const tr = globalThis.AST_t;
const count = n => Number(n).toLocaleString(globalThis.AST_INTL_LOCALE || 'en-GB');
// Match reasons name the stored fields; the label is shown in the page language.
const reasonLabel = label => ({'Organization aliases': tr('Organization aliases'), 'Title': tr('Title'), 'Identifier': tr('Identifier'), 'Summary': tr('Summary'), 'Field': tr('Field'), 'Organization': tr('Organization'), 'Technology': tr('Technology'), 'DOI': tr('DOI'), 'Model family': tr('Model family'), 'Sources': tr('Sources'), 'AI contribution': tr('AI contribution'), 'Test and limits': tr('Test and limits'), 'Product': tr('Product'), 'Category': tr('Category'), 'Weakness': tr('Weakness'), 'Name': tr('Name'), 'Family': tr('Family'), 'Domain': tr('Domain'), 'Source': tr('Source'), 'Lab': tr('Lab'), 'Evaluation configuration': tr('Evaluation configuration'), 'Catalog labels': tr('Catalog labels')})[label] || label;
globalThis.CatalogSearch = {
  normalize(value) {
    return String(value ?? '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  },
  exactDoi(query) {
    const value = query.trim().replace(/^doi:\s*/i, '');
    try {
      const raw = /^https?:\/\/(?:dx\.)?doi\.org\//i.test(value)
        ? decodeURIComponent(new URL(value).pathname.slice(1)) : value;
      return /^10\.\d{4,9}\/[^\s<>"']+$/i.test(raw) ? raw.toLowerCase() : null;
    } catch { return null; }
  },
  // Known inline tags in a query are not text to find ("p<0.05 and q>1" and "a<b and c>d" stay), and a one-character word ("x", "a", "1") occurs in nearly every record.
  plain(query) {
    return String(query ?? '').replace(/<\/?(?:b|i|em|strong|sub|sup|span|a)(?:\s+[\w-]+=(?:"[^"]*"|'[^']*'|[^\s>]*))*\s*\/?>/gi, ' ');
  },
  match(fields, query) {
    const normalized = this.normalize(this.plain(query));
    const words = normalized.split(' ').filter(word => word.length > 1);
    if (!words.length) return [];
    const entries = Object.entries(fields).map(([label, value]) => [label, this.normalize(value)]);
    const doi = query.trim().replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, '');
    if (/^10\.\d{4,9}\/\S+$/i.test(doi)) {
      return Object.entries(fields).filter(([, value]) => (String(value ?? '').match(/10\.\d{4,9}\/[^\s<>"']+/gi) || [])
        .some(candidate => candidate.toLowerCase() === doi.toLowerCase())).map(([label]) => label);
    }
    if (/^cve \d{4} \d{4,}$/.test(normalized)) {
      const exact = normalized;
      return entries.filter(([, value]) => (' ' + value + ' ').includes(' ' + exact + ' ')).map(([label]) => label);
    }
    return words.every(word => entries.some(([, value]) => value.includes(word)))
      ? entries.filter(([, value]) => words.some(word => value.includes(word))).map(([label]) => label) : [];
  },
  results(records, query) {
    const normalized = this.normalize(this.plain(query));
    return records.map(record => {
      const reasons = this.match(record.fields, query);
      const title = this.normalize(record.title);
      const exactIdentifier = [record.fields.Identifier, record.fields.DOI]
        .filter(Boolean).some(value => this.normalize(value) === normalized);
      const exactFamily = String(record.fields['Model family'] || '').split(' · ')
        .some(name => this.normalize(name) === normalized);
      const rank = exactIdentifier ? 0
        : title === normalized ? 1
        : title.startsWith(normalized + ' ') ? 2
        : exactFamily ? 3
        : (' ' + title + ' ').includes(' ' + normalized + ' ') ? 4 : 5;
      return {...record, reasons, rank};
    }).filter(record => record.reasons.length).sort((a, b) => a.rank - b.rank);
  },
  home() {
    let lang = 'en';
    try { lang = String(document.documentElement.lang || 'en').toLowerCase().split('-')[0]; } catch (e) {}
    return ['it', 'de', 'fr', 'es', 'zh'].includes(lang) ? '/' + lang + '/' : '/';
  },
  collections(discoveries, vulnerabilities, models, progress, citations = {}) {
    const root = globalThis.AST_SITE_ROOT || '';
    const site = path => /^(share|profiles|data|api|og)\//.test(path) ? root + path : path;
    const familyNames = new Map();
    for (const family of models.families) {
      for (const id of family.discoveries || []) {
        if (!familyNames.has(id)) familyNames.set(id, []);
        familyNames.get(id).push(family.name);
      }
    }
    const scientific = discoveries.map(r => ({id:r.id, title:r.title, href:site('share/' + (globalThis.CatalogUI?.shareSlug?.(r.id) ?? encodeURIComponent(r.id)) + '.html'),
      explorer:this.home() + '#discovery=' + encodeURIComponent(r.id),
      fields:{'Organization aliases':globalThis.CatalogEntities?.organization(r.organization).label, Title:r.title, Identifier:r.id, Summary:r.summary, Field:r.field, Organization:r.organization, Technology:r.ai_technology,
        DOI:r.doi ?? citations.records?.[r.id]?.doi, 'Model family':(familyNames.get(r.id) || []).join(' · '),
        Sources:[r.source_url, r.paper_url, ...(r.evidence?.evidence_urls || [])].join(' '),
        'AI contribution':r.evidence?.ai_role, 'Test and limits':[r.evidence?.tested, r.evidence?.unknown].join(' ')}}));
    // Vulnerabilities: the site preview of the global dataset (known exploited and recent critical).
    const cases = vulnerabilities.map(r => ({id:r.id, title:r.title || r.id, href:'security.html?q=' + encodeURIComponent(r.id),
      explorer:null, fields:{Title:r.title, Identifier:r.id, Product:(r.products || []).join(' '), Category:r.category,
        Weakness:(r.classes || []).join(' '), Sources:r.advisory}}));
    const releases = models.models.map((r, i) => ({id:String(i), title:r.name,
      href:'models.html?q=' + encodeURIComponent(r.name), fields:{Name:r.name, Organization:r.organization, Family:r.family, Domain:r.domain, Source:r.link}}));
    const activeIds = new Set(discoveries.map(r => r.id));
    const families = models.families.map(r => {
      const interactive = 'profile.html?family=' + encodeURIComponent(r.id);
      const hasStatic = (r.discoveries || []).some(id => activeIds.has(id));
      return {id:r.id, title:r.name, href:hasStatic ? site('profiles/family-' + encodeURIComponent(r.id) + '.html') : interactive,
        explorer:hasStatic ? interactive : null, fields:{Name:r.name, Identifier:r.id}};
    });
    const inventory = (progress?.models || []).map(r => ({id:r.id, title:r.name,
      href:'model-progress.html?model=' + encodeURIComponent(r.id),
      fields:{Name:r.name, Identifier:r.id, Lab:r.lab, Organization:r.organization,
        'Evaluation configuration':(r.variants || []).join(' '), 'Catalog labels':(r.catalog_releases || []).map(x => x.name).join(' ')}}));
    return [
      {title:tr('Scientific discoveries'),unit:tr('catalog entries'),records:scientific},
      {title:tr('Vulnerabilities'),unit:tr('vulnerabilities, one per CVE or advisory ID'),records:cases},
      {title:tr('Model inventory'),unit:tr('source entries; overlapping labels may remain'),records:inventory},
      {title:tr('Notable model releases'),unit:tr('releases in the selected Epoch import'),records:releases},
      {title:tr('Model families'),unit:tr('families; name links do not establish exact-version use'),records:families}
    ];
  }
};

if (typeof document !== 'undefined') {
  const esc = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const query = document.getElementById('search-query'), output = document.getElementById('search-results');
  const status = document.getElementById('search-status');
  const options = {clear:() => output.replaceChildren(), controls:'#global-search input, #global-search button'};
  let collections, shownSnapshot;
  const render = (groups, value, exact = false) => {
    output.innerHTML = groups.map((group, i) => {
      const matches = exact ? group.records.map(r => ({...r, reasons:['DOI']})) : CatalogSearch.results(group.records, value);
      return `<section class="search-group" aria-labelledby="search-group-${i}"><h3 id="search-group-${i}">${esc(group.title)} · ${tr('{n} of {total}', {n: count(matches.length), total: count(group.total ?? group.records.length)})}</h3><p class="nota">${esc(tr('Counting unit: {unit}.', {unit: group.unit}))}</p>` +
        (matches.length ? `<ol>${matches.map(r => `<li><a href="${esc(r.href)}">${esc(r.title)}</a><p class="descr">${esc(tr('Matched:'))} ${esc(r.reasons.map(reasonLabel).join(' · '))}${r.explorer ? ` · <a href="${esc(r.explorer)}" aria-label="${esc(tr('Open in explorer: {title}', {title: r.title}))}">${tr('Open in explorer')}</a>` : ''}</p></li>`).join('')}</ol>` : `<p>${tr('No matching records in this collection.')}</p>`) + '</section>';
    }).join('');
    status.textContent = exact ? tr('Scientific discoveries') + ' · ' + count(groups[0].records.length)
      : tr('Results for “{query}”. Counts are separate; model collections can overlap and must not be added together.', {query: value});
  };
  const updateLinks = () => {
    const value = query.value.trim(), params = new URLSearchParams();
    if (value) params.set('q', value);
    for (const id of ['research-search-link','math-search-link']) {
      const link = document.getElementById(id);
      if (link) { const url = new URL(link.href); url.search = params.toString(); link.href = url.href; }
    }
    return params;
  };
  query.addEventListener('input', updateLinks);
  const search = () => {
    const value = query.value.trim(), params = updateLinks();
    history.replaceState(null, '', location.pathname + (value ? '?' + params : ''));
    if (!CatalogSearch.normalize(value)) {
      status.textContent = tr('Enter a query to search.');
      output.replaceChildren();
      return;
    }
    const doi = CatalogSearch.exactDoi(value);
    if (!doi && shownSnapshot === collections?.snapshot && collections) {
      render(collections.groups, value);
      return;
    }
    shownSnapshot = null;
    if (doi) {
      const root = globalThis.AST_SITE_ROOT || '';
      return CatalogData.run([], async loaded => {
        // Snapshot loading restores controls before the asynchronous record reads finish.
        const controls = [...document.querySelectorAll(options.controls)];
        controls.forEach(control => {control.disabled = true;});
        const stamp = loaded.manifest.components;
        const url = new URL(root + 'api/v1/doi-index.json', document.baseURI);
        url.searchParams.set('v', stamp.discoveries.sha256.slice(0,16) + stamp.citations.sha256.slice(0,16));
        const response = await fetch(url, {signal:AbortSignal.timeout(15000)});
        if (!response.ok) throw Error('DOI index unavailable');
        const index = await response.json();
        if (['discoveries','citations'].some(key => index.source_sha256?.[key] !== stamp[key].sha256)) throw Error('DOI index snapshot mismatch');
        const first = index.dois[doi], ids = first ? [first, ...(index.additional_ids[doi] || [])] : [];
        const records = await Promise.all(ids.map(async id => {
          const record = await CatalogData.record('api/v1/discoveries/' + encodeURIComponent(id) + '.json', index.record_sha256[id]);
          if (record.id !== id) throw Error('DOI record mismatch');
          return {title:record.title, href:root + 'share/' + (globalThis.CatalogUI?.shareSlug?.(id) ?? encodeURIComponent(id)) + '.html', explorer:CatalogSearch.home() + '#discovery=' + encodeURIComponent(id)};
        }));
        controls.forEach(control => {control.disabled = false;});
        render([{title:tr('Scientific discoveries'),unit:tr('catalog entries'),total:index.record_count,records}], value, true);
      }, options);
    }
    return CatalogData.run(['catalog-search','models','model-progress','entity-aliases'], loaded => {
      if (collections?.snapshot !== loaded.snapshot) {
        CatalogEntities.configure(loaded.data['entity-aliases']);
        const {discoveries, vulnerabilities} = loaded.data['catalog-search'];
        collections = {snapshot:loaded.snapshot, groups:CatalogSearch.collections(discoveries, vulnerabilities,
          loaded.data.models, loaded.data['model-progress'])};
      }
      shownSnapshot = loaded.snapshot;
      render(collections.groups, value);
    }, options);
  };
  query.value = new URLSearchParams(location.search).get('q') || '';
  document.getElementById('global-search').addEventListener('submit', e => {e.preventDefault(); search();});
  document.getElementById('clear-search').addEventListener('click', () => {query.value = ''; search(); query.focus();});
  search();
}
