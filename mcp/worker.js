import { McpServer, createMcpHandler } from '@modelcontextprotocol/server'
import { z } from 'zod'
import shareSlugs from '../data/share-paths.json' with { type: 'json' }
import serverCard from '../site/.well-known/mcp/server-card.json' with { type: 'json' }
import { serveMeasuredMcp, toolErrorCodeKey } from './telemetry.js'

const site = 'https://aisciencetracker.org'
const readOnly = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false }
// get_vulnerability reads the CVE Program and OSV.dev live for IDs outside the preview.
const readsWeb = { ...readOnly, openWorldHint: true }

const toolNames = {
  searchDiscoveries: 'search_discoveries',
  listFields: 'list_fields',
  getDiscovery: 'get_discovery',
  searchVulnerabilities: 'search_vulnerabilities',
  getVulnerability: 'get_vulnerability',
  getMathAttackSummary: 'get_math_attack_summary',
  searchMathAttackResults: 'search_math_attack_results',
  getOpenProblemsSummary: 'get_open_problems_summary',
  searchOpenProblems: 'search_open_problems',
  searchAiSafety: 'search_ai_safety',
  getAiSafetyClaim: 'get_ai_safety_claim',
}
const registeredTools = new Set(Object.values(toolNames))

function toolResult(value, isError = false) {
  const result = { content: [{ type: 'text', text: JSON.stringify(value) }], isError }
  if (!isError) result.structuredContent = value
  return result
}

function toolError(code, message) {
  return { ...toolResult({ error: message }, true), _meta: { [toolErrorCodeKey]: code } }
}

// A record can list thousands of versions; lists in an answer stop at this many entries.
const listCap = 50
function capped(list = []) {
  return { items: list.slice(0, listCap), truncated: list.length > listCap }
}

function brief(text = '') {
  return text.length <= 280 ? text : `${text.slice(0, 280).replace(/\s+\S*$/, '')}…`
}

function vulnerabilityUrl(id) {
  return `${site}/security.html?q=${encodeURIComponent(id)}`
}

// Outside the site preview, a vulnerability is read live from its public record (CVE Program or OSV.dev).
const absenceNote = 'Absence of a product, exploit or fix in a record does not mean it is unaffected, unexploited or unpatched.'

async function liveVulnerability(id) {
  const cve = /^CVE-\d{4}-\d{4,}$/i.test(id)
  const url = cve ? `https://cveawg.mitre.org/api/cve/${encodeURIComponent(id.toUpperCase())}`
    : `https://api.osv.dev/v1/vulns/${encodeURIComponent(id)}`
  const response = await fetch(url, { signal: AbortSignal.timeout(8000) })
  if (response.status === 404) return null
  if (!response.ok) throw new Error('Live vulnerability request failed')
  const record = await response.json()
  if (!cve) {
    return { id: record.id, aliases: record.aliases ?? [], summary: record.summary ?? null, details: brief(record.details ?? ''),
      published: record.published ?? null, modified: record.modified ?? null, severity: record.severity ?? [],
      affected: (record.affected ?? []).slice(0, 20).map((a) => {
        const { items, truncated } = capped(a.ranges)
        return { package: a.package, ranges: items.map((r) => ({ ...r, events: capped(r.events).items })), ...(truncated || a.ranges?.some((r) => r.events?.length > listCap) ? { truncated: true } : {}) }
      }),
      references: (record.references ?? []).slice(0, 20).map((r) => r.url),
      source: 'OSV.dev (each record keeps its original source and licence)', source_url: `https://osv.dev/vulnerability/${encodeURIComponent(record.id)}`,
      note: absenceNote }
  }
  const cna = record.containers?.cna ?? {}
  const metrics = [cna, ...(record.containers?.adp ?? [])].flatMap((c) => (c.metrics ?? []).flatMap((m) =>
    Object.entries(m).filter(([k]) => k.startsWith('cvss')).map(([, v]) => ({
      source: c.providerMetadata?.shortName ?? null, version: v.version, score: v.baseScore, vector: v.vectorString }))))
  return { id: record.cveMetadata?.cveId ?? id.toUpperCase(), state: record.cveMetadata?.state ?? null,
    published: record.cveMetadata?.datePublished ?? null, assigner: record.cveMetadata?.assignerShortName ?? null,
    title: cna.title ?? null, description: brief((cna.descriptions ?? []).find((d) => d.lang?.startsWith('en'))?.value ?? ''),
    cvss: metrics, affected: (cna.affected ?? []).slice(0, 20).map((a) => {
      const { items, truncated } = capped(a.versions)
      return { vendor: a.vendor, product: a.product, versions: a.versions && items, ...(truncated ? { truncated: true } : {}) }
    }),
    references: (cna.references ?? []).slice(0, 20).map((r) => r.url),
    source: 'CVE List (CVE® records © The MITRE Corporation, CVE Terms of Use)', source_url: `https://www.cve.org/CVERecord?id=${encodeURIComponent(id.toUpperCase())}`,
    note: absenceNote }
}

function catalogUrl(id) {
  return `${site}/share/${encodeURIComponent(Object.hasOwn(shareSlugs, id) ? shareSlugs[id] : id)}.html`
}

function normalize(value) {
  return value.toLowerCase().replace(/[-_]/g, ' ')
}

// British spellings fold to American ones on both sides, so "tumour" finds "tumor" and the reverse.
const britishWords = new Map(Object.entries({
  colour: 'color', behaviour: 'behavior', tumour: 'tumor', odour: 'odor', flavour: 'flavor',
  labour: 'labor', harbour: 'harbor', neighbour: 'neighbor', ageing: 'aging', aluminium: 'aluminum',
}))

const spellings = new Map([
  ...britishWords, ['ae', 'e'], ['oe', 'e'], ['isation', 'ization'], ['ising', 'izing'],
  ['elling', 'eling'], ['elled', 'eled'], ['sulph', 'sulf'],
])
const spellingPattern = new RegExp(`\\b(?:${[...britishWords.keys(), 'sulph'].join('|')})|isation|ising|elling|elled|ae|oe`, 'g')
const hasMarks = /[^\x00-\x7f]/

function stripMarks(text) {
  return hasMarks.test(text) ? text.normalize('NFD').replace(/\p{M}/gu, '') : text
}

function spellFold(text) {
  return text.replace(spellingPattern, (match) => spellings.get(match))
}

// Folds a whole lowercase text in one pass: per-word folding made indexing the catalog ~10x slower.
function fold(text) {
  return spellFold(stripMarks(text))
}

function words(value) {
  return stripMarks(normalize(value)).split(/[^\p{L}\p{N}]+/u).filter(Boolean)
}

// Query words that carry no topic; dropped unless the query has nothing else.
const stopwords = new Set(('a an and are as at be by can do does for from has have how in into is it its of on or ' +
  'that the their this to was were did been any all some there what when where which who why with about using used ' +
  'new recent latest study studies discoveries result results research paper papers ' +
  'help helps find finds found discover discovers discovered show shows ' +
  // Every record is AI-enabled, so these words filter nothing useful and only drop records that say "ML".
  'ai artificial intelligence').split(' '))

// Model and variant names such as "GPT-5" or "COVID-19" are also indexed joined ("gpt5"), and a query
// writes them joined, so "GPT-5" does not match every record containing "GPT" and the number 5.
const compound = /\b([a-z]+)-(\d[a-z0-9]*)\b/g

// Query-side stemming: the match is a word-start prefix, so a shorter stem finds every inflection
// ("antibiotic" finds "antibiotics", "archeolog" finds "archaeological", "decipher" finds "deciphering").
function stem(term) {
  if (term.endsWith('s') && abbreviations.has(term.slice(0, -1))) return term.slice(0, -1)
  // "series" and "species" would become "ser" and "spec" (a prefix of "specific").
  if (term.length > 5 && term.endsWith('ies') && !/^(series|species)$/.test(term)) return term.length < 7 ? `${term.slice(0, -3)}y` : term.slice(0, -3)
  if (term.length > 4 && term.endsWith('s') && !/(ss|us|is)$/.test(term)) term = term.slice(0, -1)
  if (term.length > 6 && term.endsWith('ing')) return term.slice(0, -3)
  if (term.length > 6 && term.endsWith('ed')) return term.slice(0, -2)
  if (term.length > 5 && term.endsWith('y')) return term.slice(0, -1)
  return term
}

// A phrase in a record or query also yields its abbreviation, so "LLM" and "large language model" meet.
const phrases = [
  ['llm', 'large language model'], ['llm', 'large language models'],
  ['ml', 'machine learning'], ['dl', 'deep learning'], ['rl', 'reinforcement learning'],
  ['gnn', 'graph neural network'], ['cnn', 'convolutional neural network'],
  ['ai', 'artificial intelligence'], ['nlp', 'natural language processing'],
  ['mri', 'magnetic resonance imaging'], ['ct', 'computed tomography'],
].map(([abbr, phrase]) => [abbr, ` ${words(phrase).map(spellFold).join(' ')} `])
const abbreviations = new Set(phrases.map(([abbr]) => abbr))

// Spelling variants and names in other languages that refer to the same thing.
const synonymGroups = [
  ['nasca', 'nazca'], ['herculaneum', 'ercolano'], ['vesuvius', 'vesuvio'],
  ['covid', 'covid19', 'sars', 'coronavirus'], ['cancer', 'tumor', 'oncology'],
  ['exoplanet', 'extrasolar'], ['earthquake', 'seismic', 'seismicity'],
].map((group) => group.map((word) => stem(fold(word))))
const synonyms = new Map(synonymGroups.flatMap((group) => group.map((word) => [word, group])))

// A field becomes one padded string of words (" w1 w2 ... abbr "), so a word-start match is a substring
// check for " term"; splitting into arrays and sets made indexing too slow for a Worker. The original
// spelling is kept and the American-folded copy appended, so "swell" still finds "swelling" ("sweling").
function tokens(value) {
  const plain = stripMarks(value.toLowerCase())
  const separators = hasMarks.test(value) ? /[^\p{L}\p{N}]+/gu : /[^a-z0-9]+/g
  let text = ` ${plain.replace(separators, ' ')} `
  const folded = spellFold(text)
  if (folded !== text) text += folded.slice(1)
  for (const [abbr, phrase] of phrases) if (text.includes(phrase)) text += `${abbr} `
  for (const [, name, number] of plain.matchAll(compound)) text += `${name}${number} `
  return text
}

function queryTerms(query, { dropStopwords = true } = {}) {
  let joined = ` ${words(query.toLowerCase().replace(compound, '$1$2')).map(spellFold).join(' ')} `
  for (const [abbr, phrase] of phrases) joined = joined.replaceAll(phrase, ` ${abbr} `)
  const raw = joined.trim().split(' ').filter(Boolean)
  const topical = dropStopwords ? raw.filter((term) => !stopwords.has(term)) : raw
  return [...new Set((topical.length ? topical : raw).map(stem))]
}

// Short terms such as "ai" or "ml" must match a whole word, or "ai" would find "air".
function termMatches(term, text) {
  const alternatives = synonyms.get(term) ?? [term]
  // stem() turns a 6-letter "ies" word ("bodies") into a 4-letter "y" stem, too short for a prefix match: try the plural spelling too.
  if (/^[a-z]{3}y$/.test(term) && !synonyms.has(term)) alternatives.push(`${term.slice(0, -1)}ies`)
  return alternatives.some((alt) => text.includes(alt.length <= 3 ? ` ${alt} ` : ` ${alt}`))
}

// The catalogs (~11 MB discoveries, ~5 MB vulnerability preview) are parsed and tokenized once per warm
// isolate for 10 minutes. Concurrent requests share one download, and a failed refresh keeps serving
// the previous copy.
const catalogTtlMs = 10 * 60 * 1000

function cachedCatalog(path, prepare) {
  let state = { value: null, loadedAt: 0 }
  let pending = null
  async function refresh() {
    const response = await fetch(`${site}${path}`, { signal: AbortSignal.timeout(8000) })
    if (!response.ok) throw new Error(`Request for ${path} failed`)
    const value = await prepare(await response.json())
    state = { value, loadedAt: Date.now() }
    return value
  }
  async function load() {
    if (state.value && Date.now() - state.loadedAt < catalogTtlMs) return state.value
    pending ??= refresh().finally(() => { pending = null })
    try {
      return await pending
    } catch (error) {
      if (state.value) return state.value
      throw error
    }
  }
  load.cached = () => state.value
  return load
}

function discoveryEntry(record) {
  return {
    record,
    fields: {
      title: tokens(record.title ?? ''),
      metadata: tokens(`${record.field ?? ''} ${record.ai_technology ?? ''} ${record.id.replace(/-/g, ' ')}`),
      organization: tokens(record.organization ?? ''),
      summary: tokens(record.summary ?? ''),
    },
  }
}
const loadCatalog = cachedCatalog('/data/discoveries.json', (records) => records.map(discoveryEntry))
const loadDoiIndex = cachedCatalog('/api/v1/doi-index.json', (index) => index)
async function doiEntries(value) {
  const index = await loadDoiIndex()
  // Prose may wrap a DOI in punctuation. Prefer the literal DOI, including balanced parentheses.
  const doi = Object.hasOwn(index.dois, value) ? value : value.replace(/[.,;)\]]+$/, '')
  const first = index.dois[doi]
  if (!first) return []
  return Promise.all([first, ...(index.additional_ids?.[doi] || [])].map(async id => {
    const cached = loadCatalog.find(id)
    if (cached) return discoveryEntry(cached)
    const response = await fetch(`${site}/api/v1/discoveries/${encodeURIComponent(id)}.json`, {signal:AbortSignal.timeout(8000)})
    if (!response.ok) throw Error('DOI record unavailable')
    const record = await response.json()
    if (record.id !== id) throw Error('DOI record mismatch')
    return discoveryEntry(record)
  }))
}
loadCatalog.find = (id) => loadCatalog.cached()?.find((entry) => entry.record.id === id)?.record

const safetyRowsPath = '/api/v1/ai-safety/claims.json'
const safetyCitation = 'Cite the original study (url and source_locator). Say you found it through AI Science Tracker (aisciencetracker.org), linking to citation_url. Include claim_id, revision and snapshot_sha256. Original catalog text is CC BY 4.0; source publications retain their rights.'
const loadSafety = cachedCatalog('/api/v1/ai-safety/index.json', async (index) => {
  // A Pages release can switch between requests. Pair the source snapshot ID only with its verified flat export.
  const file = index.files.find((entry) => entry.path === safetyRowsPath)
  if (!file || !/^[a-f0-9]{64}$/.test(index.snapshot_sha256)) throw new Error('Missing AI Safety snapshot')
  const response = await fetch(site + safetyRowsPath, { signal: AbortSignal.timeout(8000) })
  if (!response.ok) throw new Error('AI Safety claims unavailable')
  const bytes = await response.arrayBuffer()
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
  const hex = Array.from(digest, (byte) => byte.toString(16).padStart(2, '0')).join('')
  if (hex !== file.sha256) throw new Error('AI Safety export changed')
  const entries = JSON.parse(new TextDecoder().decode(bytes)).map((row) => ({
    row: { ...row, citation_url: row.finding_url ?? `${site}/api/v1/ai-safety/claims/${row.claim_id}.json` },
    text: [row.claim_id, row.paper_id, row.experiment_id, row.title, row.author, row.url,
      row.topic, row.type, row.setting, row.comparison, row.outcome, row.statement, row.limitation]
      .join(' ').toLowerCase(),
  }))
  return { entries, provenance: { snapshot_sha256: index.snapshot_sha256, citation: safetyCitation } }
})

const loadVulnerabilities = cachedCatalog('/data/vulnerabilities-preview.json', (records) => records.map((record) => ({
  record,
  fields: {
    title: tokens(record.title ?? ''),
    metadata: tokens(`${(record.products ?? []).join(' ').replace(/:/g, ' ')} ${record.category ?? ''} ${record.id.replace(/-/g, ' ')}`),
    organization: tokens(''),
    // Untitled rows keep only their description lead, so it is searched too (title matches still rank first).
    summary: tokens(`${(record.classes ?? []).join(' ')} ${record.description ?? ''}`),
  },
  cves: record.id.toLowerCase(),
})))

// Math attack page data (open-problems.json): one object with source counts, every Left to Solve result and the
// model family rules the page uses (written by scripts/open_problems.py, so both count families the same way).
// The summary lists monthly shards (result_fields, result_files) of rows in field order; older snapshots inline `results`.
const maxMathShards = 24
const loadMathAttack = cachedCatalog('/data/open-problems.json', async (data) => {
  if (!data.results) {
    // shortcut: newest 24 monthly shards only (the free plan allows 50 subrequests per call); upgrade to the paid plan or merge shards to load more.
    const listed = data.result_files ?? []
    data.older_months_not_loaded = Math.max(0, listed.length - maxMathShards)
    const shards = await Promise.all(listed.slice(0, maxMathShards).map(async ({ file }) => {
      const response = await fetch(`${site}/${file}`, { signal: AbortSignal.timeout(8000) })
      if (!response.ok) throw new Error(`Request for ${file} failed`)
      return response.json()
    }))
    data.results = shards.flatMap((shard) => shard.rows.map((row) => Object.fromEntries(shard.fields.map((k, i) => [k, row[i]]))))
  }
  for (const r of data.results) r.tokens = tokens(`${r.title} ${r.id.replace(/[._-]/g, ' ')} ${r.handle}`)
  // A snapshot written before these rules existed still loads; the family filter then matches nothing.
  data.families = Object.fromEntries(Object.entries(data.model_families ?? {}).map(([name, rule]) => [name, new RegExp(rule, 'i')]))
  data.undeclared = new RegExp(data.undeclared_model ?? '(?!)', 'i')
  return data
})

const mathAttackUrl = `${site}/open-problems.html`
const outcomeLabels = { open: 'Marked solved by Left to Solve', pending: 'Statement being verified',
  known: 'Known result formalized', misstated: 'Misstated version', warmup: 'Exercise' }
const mathAttackCaveat = 'Copied from the public data of lefttosolve.com and pequalnp.com; each site decides results with its own Lean checker. AI Science Tracker does not verify the proofs, and these results are not part of its discovery catalog counts. A Lean proof shows a formal statement holds, not that it matches the original problem.'

// Open problems page data (data/research-problems/): an index plus one JSON file per 2,000 questions of a field.
const problemsDir = `${site}/data/research-problems`
const problemsUrl = `${site}/research-problems.html`
const problemsCaveat = 'Questions paraphrase recent paper abstracts or full texts. Status open means no answer was found in the later literature checked. The historical status uncited indicates unscreened questions. Preprints are not peer reviewed. Read the source paper before relying on a question. Provided as is, without warranty. CC BY 4.0: credit AI Science Tracker with a link to https://aisciencetracker.org/research-problems.html. Paper titles stay with their publishers.'
const loadProblemsIndex = cachedCatalog('/data/research-problems/index.json', (index) => index)
const problemShards = new Map()
// shortcut: keeps at most 12 files in memory (rows plus search tokens, a few tens of MB), keyed by dataset version; a search reads
// at most as many files as the cache holds and stops at a page of results, so a rare word cannot reread the whole dataset per call.
const maxProblemShards = 12
// encodeURI throws on a lone surrogate; one bad DOI must not fail the whole search.
function doiPath(doi) {
  try { return encodeURI(doi).replace(/[#?]/g, encodeURIComponent) } catch { return doi }
}
async function problemShard(index, file) {
  const key = `${index.updated}-${index.total}/${file}`
  if (problemShards.has(key)) return problemShards.get(key)
  const response = await fetch(`${problemsDir}/${file}`, { signal: AbortSignal.timeout(8000), cf: { cacheTtl: 3600 } })
  if (!response.ok) throw new Error('Open problems file request failed')
  const rows = (await response.json()).rows.map((row) => Object.fromEntries(index.fields.map((k, i) => [k, row[i]])))
  for (const r of rows) r.tokens = tokens(`${r.question} ${r.paper_title} ${r.field} ${r.doi}`)
  if (problemShards.size >= maxProblemShards) problemShards.delete(problemShards.keys().next().value)
  problemShards.set(key, rows)
  return rows
}

// Every term must match; with no such record, a query of three or more terms falls back to the records
// matching most of them. More matched terms rank first, then title matches; ties keep catalog order.
function rank(entries, terms, keep) {
  const needed = terms.length > 2 ? Math.ceil(terms.length / 2) : terms.length
  const hits = []
  for (const [index, entry] of entries.entries()) {
    if (!keep(entry)) continue
    let score = 0
    let matched = 0
    for (const term of terms) {
      if (inField(term, entry, 'title')) score += 3
      else if (inField(term, entry, 'metadata') || inField(term, entry, 'organization')) score += 2
      else if (inField(term, entry, 'summary')) score += 1
      else continue
      matched += 1
    }
    if (matched >= needed) hits.push({ record: entry.record, score, matched, index })
  }
  const full = hits.filter((hit) => hit.matched === terms.length)
  const partial = !full.length && terms.length > 2
  const ranked = partial ? hits : full
  ranked.sort((a, b) => b.matched - a.matched || b.score - a.score || a.index - b.index)
  return { ranked, partial }
}

function page(ranked, partial, offset, limit, row) {
  const answer = { results: ranked.slice(offset, offset + limit).map(({ record }) => row(record)),
    total: ranked.length, offset, truncated: ranked.length > offset + limit }
  if (partial) answer.partial_match = 'No record matched every term; results match most of them.'
  return answer
}

function inField(term, entry, key) {
  return termMatches(term, entry.fields[key])
}

function createServer() {
  const server = new McpServer({ name: 'AI Science Tracker', title: serverCard.title, version: serverCard.version, websiteUrl: site,
    description: 'Search AI-enabled discoveries, AI Safety claims, open research questions, AI math results and public vulnerabilities with sources and limitations.' }, {
    // 2026-07-28 clients may cache the tool list and discovery answer; they only change on a deploy.
    cacheHints: { 'tools/list': { ttlMs: 3600_000, cacheScope: 'public' }, 'server/discover': { ttlMs: 3600_000, cacheScope: 'public' } },
    instructions: 'Search a curated, non-exhaustive catalog of scientific results enabled by AI, a dataset of open research questions stated in recent papers (Open problems, by field, CC BY 4.0 with attribution), the Math attack tracker of open math problems attacked by AI agents (Left to Solve and the public P versus NP attempt, copied from their Lean checkers), and the global vulnerability dataset (public CVE and advisory records joined from their original sources; the tools search its preview of known exploited and recent critical vulnerabilities and read any other CVE or OSV ID live). Tools: search_discoveries finds catalog records by words, DOI, year, field or organization; list_fields gives the field names for its filter; get_discovery reads one record with evidence and limitations. get_open_problems_summary gives the open problems counts and fields; search_open_problems reads the questions. get_math_attack_summary gives current Math attack counts; search_math_attack_results lists individual results. search_vulnerabilities searches the vulnerability preview; get_vulnerability reads any CVE, GHSA or OSV ID. search_ai_safety finds claim-level results and limitations; get_ai_safety_claim reads the cited claim and its revision. Check the original source and report evidence caveats when describing results. Absence of a product, exploit or fix is not safety. Catalog content is CC BY 4.0, attributed to AI Science Tracker (https://aisciencetracker.org/); vulnerability fields keep their sources\' terms.',
  })

  server.registerTool(toolNames.searchDiscoveries, {
    title: 'Search AI-enabled discoveries',
    description: 'Find scientific discoveries by words in the title, field, organization, AI technology or summary. Terms match the start of a word, fold plurals and word endings, ignore accents and British/American spelling, and expand common abbreviations (LLM, ML) and variants (Nasca/Nazca, Herculaneum/Ercolano). Use English words, or paste a DOI to find its record. Common words such as "how" or "new" are ignored; if no record matches every term, a longer query returns the records matching most of them, flagged partial_match. Title matches rank first. Filter by year, field (see list_fields) or organization. Page with offset. Results include a stable ID, short summary, the limits note on what the study did not establish (when describing a result, state its limitations once: the closing caveat of the summary is usually repeated in limits), source and catalog link. Use get_discovery for full evidence.',
    inputSchema: z.object({
      query: z.string().trim().min(1).max(160).optional()
        .describe('English topic words (for example "protein structure prediction") or a DOI. Omit to list by filters only.'),
      year: z.number().int().min(2020).max(2100).optional().describe('Publication year of the result, 2020 or later.'),
      field: z.string().trim().min(1).max(80).optional()
        .describe('Catalog field such as "medicine" or "materials"; list_fields gives every name.'),
      organization: z.string().trim().min(1).max(120).optional()
        .describe('Words from an organization name, for example "DeepMind" or "University of Toronto".'),
      limit: z.number().int().min(1).max(20).default(10).describe('Results per page, 1 to 20.'),
      offset: z.number().int().min(0).max(10000).default(0).describe('Number of results to skip, for the next page.'),
    }),
    annotations: { ...readOnly, title: 'Search AI-enabled discoveries' },
  }, async ({ query, year, field, organization, limit, offset }) => {
    // Decode resolver URLs before looking up the full identifier in the shared index.
    let doi = query?.match(/10\.\d{4,9}\/[^\s"<>]+/)?.[0]?.toLowerCase()
    if (doi && /https?:\/\/(?:dx\.)?doi\.org\//i.test(query)) {
      try { doi = decodeURIComponent(doi.split(/[?#]/, 1)[0]).toLowerCase() } catch { /* Unencoded DOI. */ }
    }
    const terms = query && !doi ? queryTerms(query) : []
    if (query && !doi && !terms.length) return toolError('NO_SEARCHABLE_TERMS', 'The query has no searchable words.')
    try {
      const entries = doi ? await doiEntries(doi) : await loadCatalog()
      // Organization names keep every word: "New York University" must not lose "new".
      const orgTerms = organization ? queryTerms(organization, { dropStopwords: false }) : []
      const expectedYear = year?.toString()
      const expectedField = field && normalize(field)
      const { ranked, partial } = rank(entries, terms, (entry) => {
        const { record } = entry
        if (expectedYear && record.publication_date?.slice(0, 4) !== expectedYear) return false
        // "materials science" finds field "materials" and "bio" finds "biology".
        const recordField = normalize(record.field ?? '')
        if (expectedField && !recordField.includes(expectedField) && !` ${expectedField} `.includes(` ${recordField} `)) return false
        if (!orgTerms.every((term) => inField(term, entry, 'organization'))) return false
        return true
      })
      const answer = page(ranked, partial, offset, limit, (record) => ({
        id: record.id,
        title: record.title,
        field: record.field,
        organization: record.organization,
        ai_technology: record.ai_technology,
        publication_date: record.publication_date,
        summary: record.summary,
        // What the study left untested, in full and apart from the summary, so truncation cannot drop it.
        limits: record.evidence?.unknown || null,
        source_url: record.source_url,
        catalog_url: catalogUrl(record.id),
      }))
      return toolResult(answer)
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The public discovery catalog is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.listFields, {
    title: 'List catalog fields',
    description: 'List the catalog fields (for the search_discoveries field filter) with their record counts.',
    inputSchema: z.object({}),
    annotations: { ...readOnly, title: 'List catalog fields' },
  }, async () => {
    try {
      const entries = await loadCatalog()
      const counts = new Map()
      for (const { record } of entries) counts.set(record.field, (counts.get(record.field) ?? 0) + 1)
      const fields = [...counts].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count)
      return toolResult({ fields, total: entries.length })
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The public discovery catalog is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.getDiscovery, {
    title: 'Get a discovery record',
    description: 'Retrieve a public scientific discovery by its stable ID, including its original source, summary, evidence and caveats.',
    // IDs are lowercase slugs; some contain "--" or end in "-". No "." or "/" can reach the URL path.
    inputSchema: z.object({
      id: z.string().trim().min(1).max(200).regex(/^[a-z0-9][a-z0-9-]*$/)
        .describe('Stable discovery ID as returned by search_discoveries, for example "2020-11-alphafold-casp14".'),
    }),
    annotations: { ...readOnly, title: 'Get a discovery record' },
  }, async ({ id }) => {
    // A warm catalog already holds the same record as the per-record API, and stays usable if the site is down.
    const cached = loadCatalog.find(id)
    if (cached) return toolResult({ ...cached, catalog_url: catalogUrl(id) })
    try {
      const response = await fetch(`${site}/api/v1/discoveries/${encodeURIComponent(id)}.json`, {
        signal: AbortSignal.timeout(8000),
      })
      if (response.status === 404) return toolError('NOT_FOUND', 'No public discovery has this ID.')
      if (!response.ok) throw new Error('Discovery request failed')
      const record = await response.json()
      return toolResult({ ...record, catalog_url: catalogUrl(id) })
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The public discovery record is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.searchVulnerabilities, {
    title: 'Search known exploited and recent critical vulnerabilities',
    description: 'Search the preview of the global vulnerability dataset: every vulnerability known to be exploited (CISA KEV, ENISA EUVD or CISA SSVC) and every critical one (score 9 or more) published in the last 12 months. Terms match the title, the start of the description, product families, category and weakness classes; paste a CVE ID to find it (a GHSA ID matches only the few preview rows whose ID is a GHSA; use get_vulnerability for any GHSA or OSV ID). Filter by publication year, category or exploited only. Use get_vulnerability for any CVE or OSV ID, inside or outside the preview.',
    inputSchema: z.object({
      query: z.string().trim().min(1).max(160).optional()
        .describe('English words (for example "Fortinet SQL injection") or an ID such as "CVE-2024-3400".'),
      year: z.number().int().min(1999).max(2100).optional().describe('Publication year.'),
      category: z.string().trim().min(1).max(80).optional().describe('Product category, for example "browser" or "web server".'),
      exploited: z.boolean().optional().describe('Only vulnerabilities a public list reports as exploited.'),
      limit: z.number().int().min(1).max(20).default(10).describe('Results per page, 1 to 20.'),
      offset: z.number().int().min(0).max(20000).default(0).describe('Number of results to skip, for the next page.'),
    }),
    annotations: { ...readOnly, title: 'Search known exploited and recent critical vulnerabilities' },
  }, async ({ query, year, category, exploited, limit, offset }) => {
    const id = query?.match(/\b(cve-\d{4}-\d{4,}|ghsa(?:-[23456789cfghjmpqrvwx]{4}){3})\b/i)?.[0].toLowerCase()
    const terms = query && !id ? queryTerms(query) : []
    if (query && !id && !terms.length) return toolError('NO_SEARCHABLE_TERMS', 'The query has no searchable words.')
    try {
      const entries = await loadVulnerabilities()
      const expectedYear = year?.toString()
      const wantedCategory = category?.toLowerCase()
      const { ranked, partial } = rank(entries, terms, (entry) => {
        const r = entry.record
        if (expectedYear && r.published?.slice(0, 4) !== expectedYear) return false
        if (wantedCategory && (r.category ?? '').toLowerCase() !== wantedCategory) return false
        if (exploited && r.priority !== 'act now') return false
        return !id || entry.cves === id
      })
      const answer = page(ranked, partial, offset, limit, (record) => ({
        ...record,
        catalog_url: vulnerabilityUrl(record.id),
      }))
      if (id && !ranked.length) answer.hint = 'This ID is not in the preview; use get_vulnerability to read it live.'
      return toolResult(answer)
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The vulnerability preview is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.getVulnerability, {
    title: 'Get a vulnerability',
    description: 'Retrieve one vulnerability by CVE, GHSA or other OSV ID. Preview vulnerabilities come from the global vulnerability dataset with score, priority, products and weakness classes; any other ID is read live from the CVE Program (CVE IDs) or OSV.dev, with its source named.',
    inputSchema: z.object({
      id: z.string().trim().min(1).max(80).regex(/^[A-Za-z0-9][A-Za-z0-9:._-]*$/)
        .describe('A vulnerability ID such as "CVE-2024-3400" or "GHSA-jfh8-c2jp-5v3q".'),
    }),
    annotations: { ...readsWeb, title: 'Get a vulnerability' },
  }, async ({ id }) => {
    try {
      const entries = await loadVulnerabilities().catch(() => [])
      const cached = entries.find((entry) => entry.record.id.toLowerCase() === id.toLowerCase())?.record
      if (cached) return toolResult({ ...cached, in_preview: true, catalog_url: vulnerabilityUrl(cached.id), note: absenceNote })
      const live = await liveVulnerability(id)
      if (!live) return toolError('NOT_FOUND', 'No public CVE or OSV record has this ID.')
      return toolResult({ ...live, in_preview: false })
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The public vulnerability record is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.getMathAttackSummary, {
    title: 'Math attack: status of open problems attacked by AI agents',
    description: 'Current counts from the Math attack page: results that AI agents reported on Left to Solve problems (Erdős problems, OEIS conjectures and others), as classified by Left to Solve: problems marked solved, formalized known results and refutations, and the public P versus NP attempt on pequalnp.com (Lean statements checked, refuted and open, by research program). Includes results per day, the last check time and caveats. Use search_math_attack_results for individual results.',
    inputSchema: z.object({}),
    annotations: { ...readOnly, title: 'Math attack summary' },
  }, async () => {
    try {
      const data = await loadMathAttack()
      const perDay = {}
      for (const r of data.results) {
        perDay[r.date] ??= Object.fromEntries(Object.keys(outcomeLabels).map((k) => [k, 0]))
        perDay[r.date][r.outcome] += 1
      }
      const { lefttosolve, pequalnp } = data.sources
      return toolResult({
        checked_at: data.checked_at ?? data.updated, page_url: mathAttackUrl,
        left_to_solve: { url: lefttosolve.url, counts: lefttosolve.counts, outcomes: outcomeLabels },
        p_vs_np: { url: pequalnp.url, status: 'P versus NP is still open', started: pequalnp.started, counts: pequalnp.counts,
          programs: pequalnp.programs.map(({ title, counts }) => ({ title, counts })), papers: pequalnp.papers.map((p) => ({ ...p, state: p.state === 'published' ? 'posted on GitHub, not peer reviewed' : p.state })) },
        results_per_day: Object.entries(perDay).sort(([a], [b]) => b.localeCompare(a)).map(([date, counts]) => ({ date, ...counts })),
        ...(data.older_months_not_loaded ? { older_months_not_loaded: data.older_months_not_loaded,
          note: `Only the newest ${maxMathShards} months were loaded; ${data.older_months_not_loaded} older months are missing from the days and counts by day.` } : {}),
        caveat: mathAttackCaveat,
      })
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The Math attack data is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.searchMathAttackResults, {
    title: 'Search results of AI agents on open math problems',
    description: 'Search the results AI agents reached on Left to Solve, newest first: problems marked solved by Left to Solve (proof or disproof), proofs whose statement is still being verified, known results formalized in Lean, proofs of misstated versions and exercises. Terms match the problem title, problem id (for example "Erdos 142" or "A128828") or the contributor\'s GitHub handle. Filter by outcome, model family or date. Each result links the problem page and the merged pull request.',
    inputSchema: z.object({
      query: z.string().trim().min(1).max(160).optional().describe('Words from the problem title or id, or a GitHub handle. Omit to list by filters only.'),
      outcome: z.enum(['open', 'pending', 'known', 'misstated', 'warmup']).optional()
        .describe('open = marked solved by Left to Solve; pending = statement being verified; known = known result formalized; misstated = misstated version; warmup = exercise.'),
      model_family: z.enum(['claude', 'gpt', 'gemini', 'grok', 'deepseek', 'other', 'undeclared']).optional()
        .describe('Family of the model declared in the pull request.'),
      since: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional().describe('Only results accepted on or after this date (YYYY-MM-DD).'),
      limit: z.number().int().min(1).max(20).default(10).describe('Results per page, 1 to 20.'),
      offset: z.number().int().min(0).max(100000).default(0).describe('Number of results to skip, for the next page.'),
    }),
    annotations: { ...readOnly, title: 'Search Math attack results' },
  }, async ({ query, outcome, model_family, since, limit, offset }) => {
    const terms = query ? queryTerms(query, { dropStopwords: false }) : []
    if (query && !terms.length) return toolError('NO_SEARCHABLE_TERMS', 'The query has no searchable words.')
    try {
      const data = await loadMathAttack()
      const inFamily = (model) => model_family === 'undeclared' ? data.undeclared.test(model)
        : model_family === 'other' ? !data.undeclared.test(model) && !Object.values(data.families).some((rx) => rx.test(model))
          : data.families[model_family]?.test(model) ?? false
      const hits = data.results.filter((r) => (!outcome || r.outcome === outcome) && (!model_family || inFamily(r.model))
        && (!since || r.date >= since) && terms.every((term) => termMatches(term, r.tokens)))
      return toolResult({
        results: hits.slice(offset, offset + limit).map((r) => ({
          problem_id: r.id, title: r.title, outcome: r.outcome, outcome_label: outcomeLabels[r.outcome], polarity: r.polarity,
          date: r.date, contributor: r.handle, agent: r.agent, model: r.model, note: r.note,
          problem_url: `https://lefttosolve.com/p/${encodeURIComponent(r.id)}`, pull_request: r.pr,
        })),
        total: hits.length, offset, truncated: hits.length > offset + limit,
        ...(data.older_months_not_loaded ? { older_months_not_loaded: data.older_months_not_loaded,
          note: `Only the newest ${maxMathShards} months were loaded; ${data.older_months_not_loaded} older months are missing from these results and totals.` } : {}),
        checked_at: data.checked_at ?? data.updated, page_url: mathAttackUrl, caveat: mathAttackCaveat,
      })
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The Math attack data is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.getOpenProblemsSummary, {
    title: 'Open problems in science: fields and counts',
    description: 'Counts of the open problems dataset: open questions and untested next steps that a language model extracted from recent paper abstracts and full texts, by field (medicine, biology, neuroscience, chemistry and more), by kind (open question or untested extension/validation) and by whether citing papers were screened for an answer. Includes the update date, download links and the license (CC BY 4.0 with attribution). Use search_open_problems to read the questions.',
    inputSchema: z.object({}),
    annotations: { ...readOnly, title: 'Open problems summary' },
  }, async () => {
    try {
      const index = await loadProblemsIndex()
      return toolResult({
        name: index.name, updated: index.updated, total: index.total, page_url: problemsUrl,
        by_status: index.by_status, by_kind: index.by_kind, status_labels: index.status, kind_labels: index.kind,
        fields: index.categories.map(({ id, label, count, by_status, by_kind }) => ({ id, label, count, by_status, by_kind })),
        downloads: { ...index.downloads, json_by_field: `${problemsDir}/index.json` },
        license: index.license, license_url: index.license_url, attribution: index.attribution, caveat: problemsCaveat,
      })
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The open problems data is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.searchOpenProblems, {
    title: 'Search open research questions by field',
    description: 'Search open questions and untested next steps from recent papers, newest papers first within each field. Terms match the question, the paper title, the finer field or the DOI. Filter by field (see get_open_problems_summary), by kind (question = open question; validation = untested extension or validation) or by screening (open = screened, no answer found; uncited = unscreened). A search reads the data file by file and stops at a page of results or after 12 files: total is given only when every file was read; otherwise, while more results exist (truncated is true), the answer has next = {skip_files, offset}: pass both back with the same other arguments to continue. complete is true when nothing more can be found. field narrows the files. Each result links the source paper.',
    inputSchema: z.object({
      query: z.string().trim().min(1).max(160).optional().describe('Words from the question or paper, or a DOI. Omit to list the newest questions of a field.'),
      field: z.enum(['medicine', 'biology', 'neuroscience', 'chemistry', 'earth', 'engineering', 'computing', 'agriculture', 'physics', 'society', 'mathematics', 'other']).optional()
        .describe('medicine, biology, neuroscience (and psychology), chemistry (and materials), earth (and environment), engineering (and energy), computing (computer science), agriculture (food, veterinary), physics (and astronomy), society (social sciences, humanities), mathematics, other.'),
      kind: z.enum(['question', 'validation']).optional().describe('question = open question; validation = untested extension or validation.'),
      status: z.enum(['open', 'uncited']).optional().describe('open = screened, no answer found; uncited = unscreened.'),
      limit: z.number().int().min(1).max(20).default(10).describe('Results per page, 1 to 20.'),
      offset: z.number().int().min(0).max(5000).default(0).describe('Results to skip among the files from skip_files on: pass next.offset from a previous answer.'),
      skip_files: z.number().int().min(0).max(200).default(0).describe('Data files to skip: pass next.skip_files from a previous answer.'),
    }),
    annotations: { ...readOnly, title: 'Search open problems' },
  }, async ({ query, field, kind, status, limit, offset, skip_files }) => {
    const terms = query ? queryTerms(query).slice(0, 8) : []
    if (query && !terms.length) return toolError('NO_SEARCHABLE_TERMS', 'The query has no searchable words.')
    try {
      const index = await loadProblemsIndex()
      const label = Object.fromEntries(index.categories.map((c) => [c.id, c.label]))
      const all = index.categories.filter((c) => !field || c.id === field).flatMap((c) => c.files)
      const files = all.slice(skip_files)
      const hits = []
      const starts = [] // index in hits where each file read begins
      let read = 0
      for (const file of files) {
        starts.push(hits.length)
        for (const r of await problemShard(index, file)) {
          if ((!status || r.status === status) && (!kind || r.kind === kind) && terms.every((term) => termMatches(term, r.tokens))) hits.push(r)
        }
        read += 1
        if (hits.length > offset + limit || read >= maxProblemShards) break
      }
      const complete = read === files.length
      // The continuation points at the file holding the next unseen hit, with the offset relative to that file, so it stays within the input limits.
      const n = offset + limit
      const f = starts.findLastIndex((start) => start <= n)
      const next = hits.length > n ? { skip_files: skip_files + f, offset: n - starts[f] }
        : complete ? undefined : { skip_files: skip_files + read, offset: 0 }
      const stats = complete ? (skip_files ? {} : { total: hits.length }) : { files_read: read, files_total: all.length }
      return toolResult({
        results: hits.slice(offset, offset + limit).map((r) => ({
          id: r.id, question: r.question, kind: r.kind, kind_label: index.kind[r.kind], field: r.category, field_label: label[r.category],
          finer_field: r.field, status: r.status, status_label: index.status[r.status], paper_title: r.paper_title,
          paper_date: r.paper_date, paper_url: /^10\.48550\/arxiv\.\d{4}\.\d{4,5}$/i.test(r.doi)
            ? `https://arxiv.org/abs/${r.doi.slice('10.48550/arxiv.'.length)}` : `https://doi.org/${doiPath(r.doi)}`, preprint: r.preprint,
          citing_papers_checked: r.citing_papers_checked, page_url: `${problemsUrl}?category=${encodeURIComponent(r.category)}&q=${encodeURIComponent(r.id)}`,
        })),
        offset, truncated: !!next, complete: !next, ...(next ? { next } : {}), ...stats,
        updated: index.updated, license: index.license, attribution: index.attribution, caveat: problemsCaveat,
      })
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The open problems data is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.searchAiSafety, {
    title: 'Search AI Safety claims',
    description: 'Search the curated AI Safety collection in export order. Each result is one comparison and outcome, with its source, evidence setting and limitation. Counts describe the collection and cannot estimate risk prevalence. Active claims by default. Page with the same filters and offset.',
    inputSchema: z.object({
      query: z.string().trim().min(1).max(160).nullish().describe('Case-insensitive terms in IDs, study title, author, source URL, topic, type, setting, comparison, outcome, statement or limitation. Every space-separated term must occur.'),
      topic: z.string().trim().min(1).max(120).nullish().describe('Exact topic, ignoring case, for example Education.'),
      type: z.enum(['Assisted performance', 'Adverse outcome', 'Mitigation', 'Capability']).nullish().describe('Finding type assigned to the comparison.'),
      source_support: z.enum(['direct', 'derived']).nullish().describe('Whether the finding is directly reported or derived from the source.'),
      status: z.enum(['active', 'withdrawn', 'superseded']).default('active').describe('Claim status to include. Defaults to active.'),
      limit: z.number().int().min(1).max(20).default(5).describe('Number of claims per page, 1 to 20.'),
      offset: z.number().int().min(0).default(0).describe('Number of matching claims to skip.'),
    }),
    annotations: { ...readOnly, title: 'Search AI Safety claims' },
  }, async ({ query, topic, type, source_support, status, limit, offset }) => {
    try {
      const { entries, provenance } = await loadSafety()
      const terms = query ? query.toLowerCase().split(/\s+/) : []
      const matches = entries.filter(({ row, text }) => row.status === status &&
        (!type || row.type === type) && (!topic || row.topic.toLowerCase() === topic.toLowerCase()) &&
        (!source_support || row.source_support === source_support) && terms.every((term) => text.includes(term)))
      return toolResult({ results: matches.slice(offset, offset + limit).map(({ row }) => row),
        total: matches.length, offset, truncated: offset + limit < matches.length, ...provenance })
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The AI Safety snapshot is temporarily unavailable.')
    }
  })

  server.registerTool(toolNames.getAiSafetyClaim, {
    title: 'Get an AI Safety claim',
    description: 'Read one claim by its stable ID, including withdrawn and superseded claims in the current export. Returns the published row, source locator, comparison, limitations, replication status and snapshot citation.',
    inputSchema: z.object({
      claim_id: z.string().trim().regex(/^asc-[0-9]{3,}$/).describe('Exact claim ID from search_ai_safety, for example asc-001.'),
    }),
    annotations: { ...readOnly, title: 'Get an AI Safety claim' },
  }, async ({ claim_id }) => {
    try {
      const { entries, provenance } = await loadSafety()
      const entry = entries.find(({ row }) => row.claim_id === claim_id)
      if (!entry) return toolError('NOT_FOUND', 'No claim with that ID in the AI Safety snapshot.')
      return toolResult({ ...entry.row, ...provenance })
    } catch {
      return toolError('UPSTREAM_UNAVAILABLE', 'The AI Safety snapshot is temporarily unavailable.')
    }
  })

  return server
}

// Serves the 2026-07-28 stateless revision and, for 2025-era clients, the same tools statelessly.
const maxRequestBodySize = 16 * 1024
const mcpHandler = createMcpHandler(createServer, { maxRequestBodySize })

export default {
  // GitHub drops most hourly cron slots for this repo, so the Cloudflare cron in wrangler.toml starts the Open problems refresh.
  async scheduled(controller, env = {}) {
    if (!env.GITHUB_DISPATCH_TOKEN) return console.warn('GITHUB_DISPATCH_TOKEN is not set; Open problems refresh not started')
    const response = await fetch('https://api.github.com/repos/marcello-pichini/ai-science-tracker/actions/workflows/open-problems.yml/dispatches', {
      method: 'POST',
      headers: { Authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`, Accept: 'application/vnd.github+json', 'User-Agent': 'ai-science-tracker-mcp', 'X-GitHub-Api-Version': '2022-11-28' },
      body: JSON.stringify({ ref: 'main' }),
    })
    if (response.status !== 204) throw new Error(`Open problems dispatch failed: ${response.status} ${await response.text()}`)
  },
  async fetch(request, env = {}, ctx) {
    const url = new URL(request.url)
    // MCP Server Card (SEP-2127) at the reserved <streamable-http-url>/server-card location, readable from browsers.
    if (url.pathname === '/mcp/server-card' && request.method === 'GET') {
      return new Response(JSON.stringify(serverCard), { headers: {
        'Content-Type': 'application/mcp-server-card+json', 'Access-Control-Allow-Origin': '*', 'Cache-Control': 'public, max-age=3600',
      } })
    }
    // Directories and Claude show the favicon of the server's host; reuse the site's icon.
    if (url.pathname === '/favicon.ico' || url.pathname === '/favicon.png') {
      const icon = await fetch(`${site}/assets/favicon.png`, { cf: { cacheTtl: 86400 } })
      return new Response(icon.body, { status: icon.status, headers: { 'Content-Type': 'image/png', 'Cache-Control': 'public, max-age=86400' } })
    }
    if (url.pathname === '/' && request.method === 'GET') {
      return new Response(`<!doctype html><title>AI Science Tracker MCP</title><link rel="icon" href="/favicon.png" type="image/png" sizes="64x64"><p>MCP endpoint: <code>${url.origin}/mcp</code>. Catalog: <a href="${site}/">${site}/</a></p>`,
        { headers: { 'Content-Type': 'text/html; charset=utf-8' } })
    }
    // Glama connector ownership proof; the claim token is public and bound to the maintainer's Glama account.
    if (url.pathname === '/mcp/.well-known/glama.json' && request.method === 'GET') {
      return Response.json({ $schema: 'https://glama.ai/mcp/schemas/connector.json', claim: 'glama_claim_lBy6s9_WCdOoZAWXml3f23TincQDWwgj' })
    }
    // OpenAI plugin domain verification; the token is public and bound to the maintainer's OpenAI organization.
    if (url.pathname === '/.well-known/openai-apps-challenge' && request.method === 'GET') {
      return new Response('oKoEuQSoa-8Wb1ZJznzswEw5XwPA70NRS6rVqLj6HTI', { headers: { 'Content-Type': 'text/plain; charset=utf-8' } })
    }
    if (url.pathname !== '/mcp') return new Response('Not found', { status: 404 })
    // Stateless server: no standalone SSE stream (GET) and no session to end (DELETE). The SDK still answers a modern
    // subscriptions/listen POST with a held-open SSE stream that never carries an event; clients close it (logged as canceled).
    if (request.method !== 'POST') return new Response('Method not allowed', { status: 405, headers: { Allow: 'POST' } })
    const origin = request.headers.get('Origin')
    if (origin && origin !== url.origin) return new Response('Forbidden origin', { status: 403 })
    // Per-client limit protects the free Workers quota; the binding is absent in local tests.
    const client = request.headers.get('CF-Connecting-IP') ?? 'local'
    if (env.LIMITER && !(await env.LIMITER.limit({ key: client })).success) {
      return new Response('Too many requests', { status: 429, headers: { 'Retry-After': '60' } })
    }

    return serveMeasuredMcp(mcpHandler, request, env.MCP_METRICS, ctx, maxRequestBodySize, registeredTools)
  },
}

export { fold, queryTerms, tokens, termMatches, loadCatalog }
