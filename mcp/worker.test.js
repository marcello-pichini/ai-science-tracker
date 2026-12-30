import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js'
import { Client as ModernClient, StreamableHTTPClientTransport as ModernTransport } from '@modelcontextprotocol/client'
import worker, { fold, queryTerms, tokens, termMatches, loadCatalog } from './worker.js'

test('search terms fold spelling, accents, abbreviations and synonyms', () => {
  const matchesText = (term, text) => termMatches(term, tokens(text))
  assert.equal(fold('tumours'), 'tumors')
  assert.equal(fold('optimisation'), 'optimization')
  assert.equal(fold('paediatric'), 'pediatric')
  assert.equal(fold('Gödel'.toLowerCase()), 'godel')
  assert.deepEqual(queryTerms('Large Language Models for chemistry'), ['llm', 'chemistr'])
  assert.deepEqual(queryTerms('how AI helps discover new antibiotics'), ['antibiotic'])
  assert.deepEqual(queryTerms('AI'), ['ai'])
  assert.deepEqual(queryTerms('studies of whales'), ['whale'])
  assert.deepEqual(queryTerms('what did GPT-5 discover'), ['gpt5'])
  assert.deepEqual(queryTerms('recent discoveries in archaeology'), ['archeolog'])
  assert.ok(matchesText(queryTerms('ancient scrolls deciphered')[2], 'Deciphering a burned scroll'))
  assert.ok(matchesText(queryTerms('oncology')[0], 'A tumour atlas'))
  assert.ok(matchesText('gpt5', 'GPT-5 proposes a proof'))
  assert.ok(matchesText(queryTerms('COVID-19')[0], 'COVID-19 detection from coughs'))
  assert.ok(!matchesText('gpt5', 'GPT-4 and 5 other models'))
  assert.deepEqual(queryTerms('LLMs and GNNs'), ['llm', 'gnn'])
  assert.deepEqual(queryTerms('New York University', { dropStopwords: false }), ['new', 'york', 'universit'])
  assert.deepEqual(queryTerms('the'), ['the'])
  assert.deepEqual(queryTerms('???'), [])
  assert.ok(matchesText('swell', 'Swelling of the tissue'))
  assert.ok(matchesText('promis', 'A promising compound'))
  assert.ok(matchesText(queryTerms('modelling')[0], 'Climate modeling at scale'))
  assert.ok(matchesText(queryTerms('modeling')[0], 'Climate modelling at scale'))
  assert.ok(matchesText(queryTerms('optimising')[0], 'Optimizing reactors'))
  assert.ok(matchesText('nasca', 'AI finds 303 new Nazca geoglyphs'))
  assert.ok(matchesText('ercolano', 'A Herculaneum scroll read'))
  assert.ok(matchesText('llm', 'A large language model proposes catalysts'))
  assert.ok(matchesText(queryTerms('tumour')[0], 'Tumor boundaries from MRI'))
  assert.ok(!matchesText('ai', 'Air quality forecasts'))
  assert.ok(!matchesText('ants', 'Rare variants in cohorts'))
})

const origin = 'https://aisciencetracker.org'
const endpoint = new URL('https://mcp.aisciencetracker.org/mcp')
const vulnerability = {
  id: 'CVE-2026-34197',
  title: 'ActiveMQ code injection',
  published: '2026-04-07',
  score: 9.8,
  band: 'critical',
  score_source: 'apache',
  priority: 'act now',
  products: ['apache:activemq'],
  category: 'message broker',
  classes: ['code injection'],
}
const discovery = {
  id: '2025-04-example',
  title: 'AI-guided materials testing',
  field: 'Materials science',
  publication_date: '2025-04-11',
  ai_technology: 'Example model',
  source_url: 'https://example.org/paper',
  summary: 'A candidate was tested in one laboratory.',
  evidence: { unknown: 'Independent replication is pending.' },
}

test('MCP clients can search and retrieve public discoveries with provenance', async (t) => {
  t.mock.method(globalThis, 'fetch', async (url) => {
    switch (String(url)) {
      case origin + '/api/v1/doi-index.json':
        return Response.json({dois:{'10.1234/lab.5678':'2023-04-laboratory-example','10.1234/split':discovery.id}, additional_ids:{'10.1234/split':['2023-04-laboratory-example']}})
      case origin + '/data/discoveries.json':
        return Response.json([discovery, {
          ...discovery,
          id: '2024-04-example',
          publication_date: '2024-04-11',
        }, {
          ...discovery,
          id: '2023-04-laboratory-example',
          title: 'Laboratory robots run catalyst trials',
          paper_url: 'https://doi.org/10.1234/lab.5678',
          organization: 'Example Lab; Partner University',
          publication_date: '2023-04-11',
        }])
      case origin + '/api/v1/discoveries/' + discovery.id + '.json':
        return Response.json(discovery)
      case origin + '/api/v1/discoveries/2026-10-model--fonc-2026-1.json':
        return Response.json({ ...discovery, id: '2026-10-model--fonc-2026-1' })
      case origin + '/data/vulnerabilities-preview.json':
        return Response.json([vulnerability, { ...vulnerability, id: 'GHSA-aaaa-bbbb-cccc', title: 'SQLite heap overflow',
          products: ['sqlite:sqlite'], category: 'database', priority: 'high', published: '2025-12-01' },
        { ...vulnerability, id: 'CVE-2026-129243', title: null, description: 'GeoServer WMS request allows file read', published: '2024-01-01', priority: 'low' }])
      case 'https://api.osv.dev/v1/vulns/GHSA-big':
        return Response.json({ id: 'GHSA-big', affected: [{ package: { name: 'x' }, ranges: Array.from({ length: 60 }, () => ({ type: 'SEMVER', events: [{ introduced: '0' }] })) }] })
      case 'https://cveawg.mitre.org/api/cve/CVE-2020-0002':
        return Response.json({ cveMetadata: { cveId: 'CVE-2020-0002' }, containers: { cna: { affected: [{ vendor: 'V', product: 'P', versions: Array.from({ length: 60 }, (_, i) => ({ version: String(i), status: 'affected' })) }] } } })
      case 'https://cveawg.mitre.org/api/cve/CVE-2020-0001':
        return Response.json({ cveMetadata: { cveId: 'CVE-2020-0001', state: 'PUBLISHED', datePublished: '2020-01-08', assignerShortName: 'google_android' },
          containers: { cna: { descriptions: [{ lang: 'en', value: 'Privilege escalation in ActivityManager.' }], affected: [{ vendor: 'Google', product: 'Android' }],
            metrics: [{ cvssV3_1: { version: '3.1', baseScore: 7.8, vectorString: 'CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H' } }], references: [{ url: 'https://source.android.com/' }] } } })
      case 'https://cveawg.mitre.org/api/cve/CVE-1999-9999':
        return new Response(null, { status: 404 })
      case origin + '/api/v1/discoveries/unknown.json':
        return new Response(null, { status: 404 })
      default:
        throw new Error('Unexpected upstream URL')
    }
  })

  const client = new Client({ name: 'catalog-test', version: '1.0.0' })
  t.after(() => client.close())
  await client.connect(new StreamableHTTPClientTransport(endpoint, {
    fetch: (url, options) => worker.fetch(new Request(url, options)),
  }))

  const registryVersion = JSON.parse(readFileSync(new URL('./server.json', import.meta.url))).version
  assert.equal(client.getServerVersion().version, registryVersion)
  assert.ok(client.getServerVersion().description?.length <= 200)
  assert.equal(JSON.parse(readFileSync(new URL('../gemini-extension.json', import.meta.url))).version, registryVersion)
  const plugin = JSON.parse(readFileSync(new URL('../plugins/chatgpt-ai-science-tracker/plugin.json', import.meta.url)))
  assert.equal(plugin.version, registryVersion)

  const { tools } = await client.listTools()
  assert.deepEqual(tools.map((tool) => tool.name).sort(), ['get_ai_safety_claim', 'get_discovery', 'get_math_attack_summary', 'get_open_problems_summary', 'get_vulnerability', 'list_fields',
    'search_ai_safety', 'search_discoveries', 'search_math_attack_results', 'search_open_problems', 'search_vulnerabilities'])
  assert.ok(tools.every((tool) => tool.annotations.readOnlyHint))
  const listing = plugin.extensions['com.openai']
  assert.ok(listing.interface.shortDescription.length <= 30)
  const { positive, negative } = listing.review.test_cases
  assert.equal(positive.length, 5)
  assert.equal(negative.length, 3)
  for (const name of positive.flatMap(example => example.tools_triggered.split(', '))) {
    assert.ok(tools.some(tool => tool.name === name), name)
  }
  assert.ok(tools.every((tool) => tool.title && Object.values(tool.inputSchema.properties ?? {}).every((p) => p.description)))

  const search = await client.callTool({
    name: 'search_discoveries',
    arguments: { query: 'AI guided', year: 2025, limit: 1 },
  })
  const { results } = JSON.parse(search.content[0].text)
  assert.deepEqual(results.map((row) => row.id), [discovery.id])
  assert.equal(results[0].source_url, discovery.source_url)
  assert.equal(results[0].summary, discovery.summary)
  assert.equal(results[0].limits, discovery.evidence.unknown)

  const loose = JSON.parse((await client.callTool({
    name: 'search_discoveries', arguments: { query: 'laboratory robots quantum gravity' },
  })).content[0].text)
  assert.ok(loose.partial_match)
  assert.equal(loose.results[0].id, '2023-04-laboratory-example')
  const byDoi = JSON.parse((await client.callTool({
    name: 'search_discoveries', arguments: { query: 'see https://doi.org/10.1234/Lab.5678.' },
  })).content[0].text)
  assert.deepEqual(byDoi.results.map((row) => row.id), ['2023-04-laboratory-example'])
  const symbols = await client.callTool({ name: 'search_discoveries', arguments: { query: '???' } })
  assert.equal(symbols.isError, true)

  const search_ids = async (query) => JSON.parse((await client.callTool({
    name: 'search_discoveries', arguments: { query },
  })).content[0].text).results.map((row) => row.id)
  assert.deepEqual(await search_ids('10.1234/LAB.567'), [])
  assert.deepEqual(await search_ids('https://doi.org/10.1234/SPLIT'), [discovery.id, '2023-04-laboratory-example'])
  // whole-word prefixes: "test" finds "testing"/"tested", "sting" finds nothing
  assert.deepEqual(await search_ids('sting'), [])
  // summary-only matches count, but a title match ranks first
  assert.deepEqual(await search_ids('laboratory'), ['2023-04-laboratory-example', discovery.id, '2024-04-example'])
  const truncated = JSON.parse((await client.callTool({
    name: 'search_discoveries', arguments: { query: 'laboratory', limit: 2 },
  })).content[0].text)
  assert.equal(truncated.truncated, true)
  assert.equal(truncated.results.length, 2)
  assert.equal(truncated.total, 3)

  const byOrg = JSON.parse((await client.callTool({
    name: 'search_discoveries', arguments: { organization: 'Example Lab' },
  })).content[0].text)
  assert.deepEqual(byOrg.results.map((row) => row.id), ['2023-04-laboratory-example'])

  const byField = JSON.parse((await client.callTool({
    name: 'search_discoveries', arguments: { field: 'Materials science research' },
  })).content[0].text)
  assert.equal(byField.total, 3)

  const fields = JSON.parse((await client.callTool({ name: 'list_fields', arguments: {} })).content[0].text)
  assert.deepEqual(fields, { fields: [{ name: 'Materials science', count: 3 }], total: 3 })

  const get = await client.callTool({ name: 'get_discovery', arguments: { id: discovery.id } })
  const record = JSON.parse(get.content[0].text)
  assert.equal(record.evidence.unknown, discovery.evidence.unknown)
  assert.equal(record.catalog_url, origin + '/share/' + discovery.id + '.html')
  assert.equal(record.source_url, discovery.source_url)

  const missing = await client.callTool({ name: 'get_discovery', arguments: { id: 'unknown' } })
  assert.equal(missing.isError, true)
  const doubleHyphen = await client.callTool({ name: 'get_discovery', arguments: { id: '2026-10-model--fonc-2026-1' } })
  assert.equal(doubleHyphen.isError, false)
  assert.equal(doubleHyphen.structuredContent.id, '2026-10-model--fonc-2026-1')
  const page2 = JSON.parse((await client.callTool({
    name: 'search_discoveries', arguments: { query: 'laboratory', limit: 2, offset: 2 },
  })).content[0].text)
  assert.deepEqual(page2.results.map((row) => row.id), ['2024-04-example'])
  assert.equal(page2.truncated, false)
  const vulnSearch = async (args) => JSON.parse((await client.callTool({ name: 'search_vulnerabilities', arguments: args })).content[0].text)
  assert.deepEqual((await vulnSearch({ query: 'see CVE-2026-34197' })).results.map((row) => row.id), ['CVE-2026-34197'])
  assert.deepEqual((await vulnSearch({ query: 'SQLite' })).results.map((row) => row.id), ['GHSA-aaaa-bbbb-cccc'])
  assert.deepEqual((await vulnSearch({ category: 'Database' })).results.map((row) => row.id), ['GHSA-aaaa-bbbb-cccc'])
  assert.deepEqual((await vulnSearch({ query: 'GeoServer' })).results.map((row) => row.id), ['CVE-2026-129243'])
  assert.match((await vulnSearch({ query: 'CVE-2000-0001' })).hint, /get_vulnerability/)
  const bigOsv = (await client.callTool({ name: 'get_vulnerability', arguments: { id: 'GHSA-big' } })).structuredContent
  assert.equal(bigOsv.affected[0].ranges.length, 50)
  assert.equal(bigOsv.affected[0].truncated, true)
  const bigCve = (await client.callTool({ name: 'get_vulnerability', arguments: { id: 'CVE-2020-0002' } })).structuredContent
  assert.equal(bigCve.affected[0].versions.length, 50)
  assert.equal(bigCve.affected[0].truncated, true)
  assert.deepEqual((await vulnSearch({ exploited: true })).results.map((row) => row.id), ['CVE-2026-34197'])
  assert.deepEqual((await vulnSearch({ year: 2026 })).results.map((row) => row.id), ['CVE-2026-34197'])
  const vuln = await client.callTool({ name: 'get_vulnerability', arguments: { id: 'cve-2026-34197' } })
  assert.equal(vuln.structuredContent.in_preview, true)
  assert.equal(vuln.structuredContent.catalog_url, origin + '/security.html?q=CVE-2026-34197')
  const live = await client.callTool({ name: 'get_vulnerability', arguments: { id: 'CVE-2020-0001' } })
  assert.equal(live.isError, false)
  assert.equal(live.structuredContent.in_preview, false)
  assert.equal(live.structuredContent.cvss[0].score, 7.8)
  assert.match(live.structuredContent.source, /CVE List/)
  assert.match(live.structuredContent.note, /does not mean it is unaffected/)
  const unknownCve = await client.callTool({ name: "get_vulnerability", arguments: { id: "CVE-1999-9999" } })
  assert.equal(unknownCve.isError, true)

  const traversal = await client.callTool({ name: 'get_discovery', arguments: { id: '../private' } })
  assert.equal(traversal.isError, true)
})

test('foreign browser origins and unrelated paths cannot call the Worker', async () => {
  const crossOrigin = await worker.fetch(new Request(endpoint, {
    method: 'POST',
    headers: { Origin: 'https://example.org' },
  }))
  assert.equal(crossOrigin.status, 403)
  const home = await worker.fetch(new Request(new URL('/', endpoint)))
  assert.match(await home.text(), /rel="icon"/)
  const other = await worker.fetch(new Request(new URL('/admin', endpoint)))
  assert.equal(other.status, 404)
  const card = await worker.fetch(new Request(new URL('/mcp/server-card', endpoint)))
  assert.equal(card.headers.get('Content-Type'), 'application/mcp-server-card+json')
  const cardBody = await card.json()
  assert.equal(cardBody.remotes[0].url, endpoint.href)
  assert.deepEqual(cardBody, JSON.parse(readFileSync(new URL('../site/.well-known/mcp/server-card.json', import.meta.url))))
  assert.equal(cardBody.$schema, 'https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json')
  for (const method of ['GET', 'DELETE']) {
    const response = await worker.fetch(new Request(endpoint, { method }))
    assert.equal(response.status, 405)
    assert.equal(response.headers.get('Allow'), 'POST')
  }
})

test('a failed catalog refresh keeps serving the previous copy', async (t) => {
  let calls = 0
  t.mock.method(globalThis, 'fetch', async () => {
    calls += 1
    return calls === 1 ? Response.json([discovery]) : new Response(null, { status: 503 })
  })
  t.mock.timers.enable({ apis: ['Date'], now: 1e13 })
  const first = await loadCatalog()
  t.mock.timers.tick(11 * 60 * 1000)
  assert.equal(await loadCatalog(), first)
  assert.equal(calls, 2)
})

test('the Worker answers 429 when the rate limiter refuses a client', async () => {
  const env = { LIMITER: { limit: async () => ({ success: false }) } }
  const response = await worker.fetch(new Request(endpoint, { method: 'POST' }), env)
  assert.equal(response.status, 429)
})

test('the Cloudflare cron starts the Open problems workflow on main', async (t) => {
  const calls = []
  t.mock.method(globalThis, 'fetch', async (url, init) => { calls.push([url, init]); return new Response(null, { status: 204 }) })
  await worker.scheduled({}, {})
  assert.equal(calls.length, 0)
  await worker.scheduled({}, { GITHUB_DISPATCH_TOKEN: 't' })
  assert.match(calls[0][0], /actions\/workflows\/open-problems\.yml\/dispatches$/)
  assert.deepEqual(JSON.parse(calls[0][1].body), { ref: 'main' })
  t.mock.method(globalThis, 'fetch', async () => new Response('Bad credentials', { status: 401 }))
  await assert.rejects(worker.scheduled({}, { GITHUB_DISPATCH_TOKEN: 't' }), /401/)
})

const mathAttack = {
  updated: '2026-11-28', checked_at: '2026-11-28T17:25Z',
  model_families: { claude: 'claude|opus|sonnet|haiku|fable|mythos', gpt: 'gpt|openai|astra|\\bsol\\b', gemini: 'gemini', grok: 'grok', deepseek: 'deepseek' },
  undeclared_model: '^(unknown|undisclosed|unspecified|default|not reported.*)$',
  sources: {
    lefttosolve: { url: 'https://lefttosolve.com', counts: { open_problems: 8592, new_results: 2 } },
    pequalnp: { url: 'https://pequalnp.com', started: '2026-11-22', counts: { checked: 10, refuted: 4 },
      programs: [{ title: 'Proof complexity', goal: 'x', counts: { checked: 3 } }], papers: [] },
  },
  results: [
    { id: 'Erdos142.erdos_142.variants.three', title: 'Erdős Problem 142 — three', outcome: 'open', polarity: 'proof',
      date: '2026-11-28', handle: 'alice', agent: 'claude-code', model: 'claude-opus-5-5', pr: 'https://github.com/a/b/pull/1' },
    { id: 'oeis-a128828', title: 'A128828: regular hexagons', outcome: 'pending', polarity: 'disproof',
      date: '2026-11-27', handle: 'bob', agent: 'codex', model: 'gpt-6', pr: null },
    { id: 'mo-1', title: 'A MathOverflow question', outcome: 'known', polarity: 'proof',
      date: '2026-11-26', handle: 'carol', agent: 'unknown', model: 'unknown', pr: null },
  ],
}

test('MCP clients can read the Math attack tracker', async (t) => {
  t.mock.method(globalThis, 'fetch', async (url) => {
    if (String(url) === origin + '/data/open-problems.json') return Response.json(structuredClone(mathAttack))
    throw new Error('Unexpected upstream URL')
  })
  const client = new Client({ name: 'math-attack-test', version: '1.0.0' })
  t.after(() => client.close())
  await client.connect(new StreamableHTTPClientTransport(endpoint, { fetch: (url, options) => worker.fetch(new Request(url, options)) }))
  const call = async (name, args = {}) => (await client.callTool({ name, arguments: args })).structuredContent

  const summary = await call('get_math_attack_summary')
  assert.equal(summary.page_url, origin + '/open-problems.html')
  assert.equal(summary.p_vs_np.status, 'P versus NP is still open')
  assert.deepEqual(summary.results_per_day.map((d) => d.date), ['2026-11-28', '2026-11-27', '2026-11-26'])
  assert.equal(summary.results_per_day[0].open, 1)
  assert.match(summary.caveat, /does not verify/)

  const ids = async (args) => (await call('search_math_attack_results', args)).results.map((r) => r.problem_id)
  assert.deepEqual(await ids({ query: 'Erdos 142' }), ['Erdos142.erdos_142.variants.three'])
  assert.deepEqual(await ids({ query: 'A128828' }), ['oeis-a128828'])
  assert.deepEqual(await ids({ query: 'bob' }), ['oeis-a128828'])
  assert.deepEqual(await ids({ outcome: 'open' }), ['Erdos142.erdos_142.variants.three'])
  assert.deepEqual(await ids({ model_family: 'gpt' }), ['oeis-a128828'])
  assert.deepEqual(await ids({ model_family: 'undeclared' }), ['mo-1'])
  assert.deepEqual(await ids({ since: '2026-11-27' }), ['Erdos142.erdos_142.variants.three', 'oeis-a128828'])
  const first = (await call('search_math_attack_results', { limit: 1 }))
  assert.equal(first.total, 3)
  assert.equal(first.truncated, true)
  assert.equal(first.results[0].problem_url, 'https://lefttosolve.com/p/Erdos142.erdos_142.variants.three')
  assert.equal((await client.callTool({ name: 'search_math_attack_results', arguments: { query: '???' } })).isError, true)
})

const problemsIndex = {
  name: 'Open problems in science', updated: '2026-11-28', total: 3, license: 'CC BY 4.0', attribution: 'AI Science Tracker',
  by_status: { open: 2, uncited: 1 }, by_kind: { question: 2, validation: 1 },
  status: { open: 'Citing papers read, no answer found', uncited: 'Not screened: no citing papers were read' }, kind: { question: 'Open question', validation: 'Untested extension or validation' },
  downloads: { csv: 'https://example.org/open-problems.csv' },
  fields: ['id', 'question', 'kind', 'category', 'field', 'paper_title', 'doi', 'preprint', 'paper_date', 'status', 'cited_by_count', 'citing_papers_checked', 'added'],
  categories: [{ id: 'medicine', label: 'Medicine and health', count: 2, by_status: { open: 1, uncited: 1 }, by_kind: { question: 1, validation: 1 }, files: ['medicine-1.json'] },
    // Twelve empty files put the dataset past the 12 files one search may read.
    { id: 'biology', label: 'Biology', count: 1, by_status: { open: 1, uncited: 0 }, by_kind: { question: 1, validation: 0 },
      files: ['biology-1.json', ...Array.from({ length: 12 }, (_, i) => `biology-empty-${i}.json`)] }],
}
const problemShards = {
  ...Object.fromEntries(Array.from({ length: 12 }, (_, i) => [`biology-empty-${i}.json`, { rows: [] }])),
  'medicine-1.json': { rows: [
    ['op-aaaaaaaaaaaa', 'Whether the tumour marker predicts relapse in other cohorts remains untested.', 'validation', 'medicine', 'oncology', 'A tumour marker study', '10.1000/abc.1#x?y', false, '2026-11-01', 'open', 3, 3, '2026-11-28'],
    ['op-bbbbbbbbbbbb', 'How sleep loss alters insulin signalling is unclear.', 'question', 'medicine', 'medicine', 'Sleep and insulin', '10.1000/abc.2', true, '2026-10-01', 'uncited', 0, 0, '2026-11-28']] },
  'biology-1.json': { rows: [
    ['op-cccccccccccc', 'Which gene controls wing colour in moths is still open.', 'question', 'biology', 'genetics', 'Moth wings', '10.1000/abc.3', false, '2026-09-01', 'open', 1, 1, '2026-11-28']] },
}

test('MCP clients can search open research questions by field', async (t) => {
  t.mock.method(globalThis, 'fetch', async (url) => {
    const u = String(url)
    if (u === origin + '/data/research-problems/index.json') return Response.json(structuredClone(problemsIndex))
    const file = u.replace(origin + '/data/research-problems/', '')
    if (problemShards[file]) return Response.json(structuredClone(problemShards[file]))
    throw new Error('Unexpected upstream URL')
  })
  const client = new Client({ name: 'open-problems-test', version: '1.0.0' })
  t.after(() => client.close())
  await client.connect(new StreamableHTTPClientTransport(endpoint, { fetch: (url, options) => worker.fetch(new Request(url, options)) }))
  const call = async (name, args = {}) => (await client.callTool({ name, arguments: args })).structuredContent

  const summary = await call('get_open_problems_summary')
  assert.equal(summary.total, 3)
  assert.deepEqual(summary.fields.map((f) => f.id), ['medicine', 'biology'])
  assert.equal(summary.by_status.uncited, 1)
  assert.match(summary.caveat, /CC BY 4.0/)

  const ids = async (args) => (await call('search_open_problems', args)).results.map((r) => r.id)
  assert.deepEqual(await ids({ query: 'tumor' }), ['op-aaaaaaaaaaaa'])
  assert.deepEqual(await ids({ field: 'biology' }), ['op-cccccccccccc'])
  assert.deepEqual(await ids({ status: 'uncited' }), ['op-bbbbbbbbbbbb'])
  assert.deepEqual(await ids({ kind: 'validation' }), ['op-aaaaaaaaaaaa'])
  assert.deepEqual(await ids({ query: 'moths wing' }), ['op-cccccccccccc'])
  // A word in few rows stops after 12 of the 14 files instead of reading the whole dataset.
  const all = await call('search_open_problems', { query: 'moths' })
  assert.deepEqual(all.results.map((r) => r.id), ['op-cccccccccccc'])
  assert.equal(all.total, undefined)
  assert.equal(all.files_read, 12)
  assert.equal(all.files_total, 14)
  assert.equal(all.truncated, true)
  assert.deepEqual(all.next, { skip_files: 12, offset: 0 })
  const rest = await call('search_open_problems', { query: 'moths', skip_files: 12 })
  assert.deepEqual(rest.results, [])
  assert.equal(rest.files_read, undefined)
  assert.equal(rest.next, undefined)
  assert.equal(rest.truncated, false)
  const skipped = await call('search_open_problems', { query: 'moths', skip_files: 1 })
  assert.deepEqual(skipped.results.map((r) => r.id), ['op-cccccccccccc'])
  assert.deepEqual(skipped.next, { skip_files: 13, offset: 0 })
  assert.equal(skipped.results[0].page_url, origin + '/research-problems.html?category=biology&q=op-cccccccccccc')
  const first = await call('search_open_problems', { limit: 1 })
  assert.equal(first.truncated, true)
  assert.equal(first.files_total, 14)
  assert.equal(first.results[0].paper_url, 'https://doi.org/10.1000/abc.1%23x%3Fy')
  assert.equal((await client.callTool({ name: 'search_open_problems', arguments: { query: '???' } })).isError, true)
})

test('2026-07-28 clients use the stateless revision with cacheable tool lists', async (t) => {
  t.mock.method(globalThis, 'fetch', async (url) => {
    const u = String(url)
    if (u === origin + '/data/research-problems/index.json') return Response.json(structuredClone(problemsIndex))
    const file = u.replace(origin + '/data/research-problems/', '')
    if (problemShards[file]) return Response.json(structuredClone(problemShards[file]))
    throw new Error('Unexpected upstream URL')
  })
  const client = new ModernClient({ name: 'modern-test', version: '1.0.0' }, { versionNegotiation: { mode: { pin: '2026-07-28' } } })
  t.after(() => client.close())
  await client.connect(new ModernTransport(endpoint, { fetch: (url, options) => worker.fetch(new Request(url, options)) }))
  assert.equal(client.getProtocolEra(), 'modern')
  const listed = await client.listTools()
  assert.equal(listed.tools.length, 11)
  assert.equal(listed.ttlMs, 3600_000)
  assert.equal(listed.tools.find((tool) => tool.name === 'get_vulnerability').annotations.openWorldHint, true)
  const result = await client.callTool({ name: 'search_open_problems', arguments: { query: 'tumor' } })
  assert.deepEqual(result.structuredContent.results.map((r) => r.id), ['op-aaaaaaaaaaaa'])
})

test('queries keep "series", "bodies" and "cities" searchable', () => {
  const text = tokens('time series of celestial bodies in cities and studies of antibiotics')
  for (const word of ['series', 'bodies', 'cities', 'studies', 'antibiotic']) {
    assert.ok(queryTerms(word, { dropStopwords: false }).every((term) => termMatches(term, text)), word)
  }
})

test('the Math attack tracker reads monthly shards as well as inline results', async (t) => {
  const fields = ['id', 'title', 'outcome', 'polarity', 'date', 'handle', 'agent', 'model', 'pr', 'note']
  const { results, ...summary } = mathAttack
  const shards = {
    'data/open-problems/2026-11.json': { month: '2026-11', fields, rows: [
      ['Erdos142.erdos_142.variants.three', 'Erdős Problem 142 — three', 'open', 'proof', '2026-11-28', 'alice', 'claude-code', 'claude-opus-5-5', null, null],
      ['oeis-a128828', 'A128828: regular hexagons', 'pending', 'disproof', '2026-11-27', 'bob', 'codex', 'gpt-6', null, null]] },
    'data/open-problems/2026-10.json': { month: '2026-10', fields, rows: [
      ['mo-1', 'A MathOverflow question', 'known', 'proof', '2026-10-26', 'carol', 'unknown', 'unknown', null, null]] },
  }
  const requested = []
  t.mock.method(globalThis, 'fetch', async (url) => {
    const u = String(url)
    requested.push(u)
    if (u === origin + '/data/open-problems.json') return Response.json({ ...summary, results_total: 3, result_fields: fields,
      result_files: Object.entries(shards).map(([file, shard]) => ({ month: shard.month, file, count: shard.rows.length })) })
    const shard = shards[u.replace(origin + '/', '')]
    if (shard) return Response.json(shard)
    throw new Error('Unexpected upstream URL')
  })
  t.mock.timers.enable({ apis: ['Date'], now: 2e13 }) // past the 10 minute cache of the inline-format test
  const client = new Client({ name: 'math-shards-test', version: '1.0.0' })
  t.after(() => client.close())
  await client.connect(new StreamableHTTPClientTransport(endpoint, { fetch: (url, options) => worker.fetch(new Request(url, options)) }))
  const call = async (args) => (await client.callTool({ name: 'search_math_attack_results', arguments: args })).structuredContent
  const all = await call({})
  assert.deepEqual(all.results.map((r) => r.problem_id), ['Erdos142.erdos_142.variants.three', 'oeis-a128828', 'mo-1'])
  assert.deepEqual((await call({ query: 'Erdos 142' })).results.map((r) => r.problem_id), ['Erdos142.erdos_142.variants.three'])
  assert.deepEqual((await call({ model_family: 'undeclared' })).results.map((r) => r.problem_id), ['mo-1'])
  assert.equal(requested.filter((u) => u.includes('/data/open-problems/')).length, 2)
})

test('the Math attack loader caps shards and survives one failing shard', async (t) => {
  const fields = ['id', 'title', 'outcome', 'polarity', 'date', 'handle', 'agent', 'model', 'pr', 'note']
  const { results, ...summary } = mathAttack
  const months = Array.from({ length: 26 }, (_, i) => `data/open-problems/m${String(i).padStart(2, '0')}.json`)
  let broken = false
  const requested = []
  t.mock.method(globalThis, 'fetch', async (url) => {
    const u = String(url)
    if (u === origin + '/data/open-problems.json') return Response.json({ ...summary, result_fields: fields, result_files: months.map((file) => ({ file })) })
    const file = u.replace(origin + '/', '')
    requested.push(file)
    if (!months.includes(file) || (broken && file === months[1])) return new Response('', { status: 500 })
    return Response.json({ fields, rows: [[`id-${file}`, 'Row', 'open', 'proof', '2026-11-01', 'h', 'a', 'm', null, null]] })
  })
  const connect = async (mod) => {
    const client = new Client({ name: 'math-fail-test', version: '1.0.0' })
    t.after(() => client.close())
    await client.connect(new StreamableHTTPClientTransport(endpoint, { fetch: (u, o) => mod.default.fetch(new Request(u, o)) }))
    return client
  }
  const search = (client) => client.callTool({ name: 'search_math_attack_results', arguments: {} })
  t.mock.timers.enable({ apis: ['Date'], now: 3e13 })
  const cold = await connect(await import('./worker.js?cold'))
  broken = true
  assert.equal((await search(cold)).isError, true) // cold start: no previous copy
  broken = false
  const ok = (await search(cold)).structuredContent
  assert.equal(new Set(requested).size, 24)
  assert.equal(ok.older_months_not_loaded, 2)
  assert.equal((await cold.callTool({ name: 'get_math_attack_summary', arguments: {} })).structuredContent.older_months_not_loaded, 2)
  assert.match(ok.note, /newest 24/)
  t.mock.timers.tick(11 * 60 * 1000) // cache expired, next refresh fails
  broken = true
  const warm = await search(cold)
  assert.notEqual(warm.isError, true)
  assert.equal(warm.structuredContent.total, 24)
})

test('stems keep "series", "cities", "bodies" and "species" apart from look-alikes', () => {
  const text = tokens('a time series of cities, bodies and copies; spectrum of species; specific')
  const finds = (word, haystack = text) => queryTerms(word, { dropStopwords: false }).every((term) => termMatches(term, haystack))
  for (const [word, base] of [['series', 'series'], ['cities', 'city'], ['bodies', 'body'], ['copies', 'copy']]) {
    assert.ok(finds(word), word)
    assert.ok(finds(word, tokens(`the ${base}`)), `${word} finds ${base}`)
  }
  assert.ok(finds('time series'))
  assert.ok(!finds('species', tokens('a spectrum and a specific case')))
  for (const [word, other] of [['fry', 'friendly'], ['shy', 'shield'], ['rely', 'relief']]) assert.ok(!finds(word, tokens(`an ${other} case`)), `${word} vs ${other}`)
  assert.ok(finds('movies', tokens('the movies')))
})

test('a file with more matches than one page is paged by offset, not skipped', async (t) => {
  const many = Array.from({ length: 30 }, (_, i) => [`op-${String(i).padStart(12, '0')}`, `Why does the zebrafish fin regrow ${i}?`, 'question', 'biology', 'genetics', 'Fins', `10.1000/z.${i}`, false, '2026-09-01', 'open', 0, 0, '2026-11-28'])
  t.mock.timers.enable({ apis: ['Date'], now: 4e13 }) // past the 10 minute index cache of the earlier tests
  const index = { ...problemsIndex, updated: '2099-01-01', categories: [{ id: 'biology', label: 'Biology', count: 30, by_status: { open: 30, uncited: 0 }, by_kind: { question: 30, validation: 0 }, files: ['a.json', 'b.json'] }] }
  t.mock.method(globalThis, 'fetch', async (url) => {
    const u = String(url)
    if (u === origin + '/data/research-problems/index.json') return Response.json(structuredClone(index))
    if (u.endsWith('/a.json')) return Response.json({ rows: many })
    if (u.endsWith('/b.json')) return Response.json({ rows: [] })
    throw new Error('Unexpected upstream URL')
  })
  const client = new Client({ name: 'paging-test', version: '1.0.0' })
  t.after(() => client.close())
  await client.connect(new StreamableHTTPClientTransport(endpoint, { fetch: (url, options) => worker.fetch(new Request(url, options)) }))
  const call = async (args) => (await client.callTool({ name: 'search_open_problems', arguments: { query: 'zebrafish', limit: 10, ...args } })).structuredContent
  const page1 = await call({})
  assert.equal(page1.truncated, true)
  assert.equal(page1.complete, false)
  assert.deepEqual(page1.next, { skip_files: 0, offset: 10 })
  const seen = [...page1.results]
  for (const offset of [10, 20]) seen.push(...(await call({ offset })).results)
  assert.equal(new Set(seen.map((r) => r.id)).size, 30)
  const last = await call({ offset: 20 })
  assert.equal(last.complete, true)
  assert.equal(last.total, 30)
  assert.equal(last.next, undefined)
})

test('a continuation reaches later files when each file holds more hits than the offset cap', async (t) => {
  const rows = (n) => Array.from({ length: 2000 }, (_, i) => [`op-${n}${String(i).padStart(11, '0')}`, `Why does the lamprey fin regrow ${i}?`, 'question', 'medicine', 'x', 'T', `10.1000/l.${n}.${i}`, false, '2026-09-01', 'open', 0, 0, '2026-11-28'])
  t.mock.timers.enable({ apis: ['Date'], now: 5e13 })
  const index = { ...problemsIndex, updated: '2099-02-01', categories: [{ id: 'medicine', label: 'Medicine', count: 6000, by_status: { open: 6000, uncited: 0 }, by_kind: { question: 6000, validation: 0 }, files: ['x.json', 'y.json', 'z.json'] }] }
  t.mock.method(globalThis, 'fetch', async (url) => {
    const u = String(url)
    if (u === origin + '/data/research-problems/index.json') return Response.json(structuredClone(index))
    const n = { 'x.json': 1, 'y.json': 2, 'z.json': 3 }[u.split('/').pop()]
    if (n) return Response.json({ rows: rows(n) })
    throw new Error('Unexpected upstream URL')
  })
  const client = new Client({ name: 'cursor-test', version: '1.0.0' })
  t.after(() => client.close())
  await client.connect(new StreamableHTTPClientTransport(endpoint, { fetch: (url, options) => worker.fetch(new Request(url, options)) }))
  let args = { field: 'medicine', limit: 20 }
  let seen = 0
  let reached = false
  for (let i = 0; i < 400 && !reached; i++) {
    const answer = (await client.callTool({ name: 'search_open_problems', arguments: args })).structuredContent
    seen += answer.results.length
    reached = answer.results.some((r) => r.id.startsWith('op-3'))
    if (!answer.next) break
    assert.ok(answer.next.offset <= 2000)
    args = { field: 'medicine', limit: 20, ...answer.next }
  }
  assert.ok(reached)
  assert.equal(seen, 4020)
})

test('AI Safety search and lookup preserve status, evidence, limits and snapshot provenance', async (t) => {
  const active = {
    claim_id: 'asc-001', revision: 1, title: 'Example tutoring study', paper_id: 'asp-001',
    experiment_id: 'ase-001', topic: 'Education', type: 'Adverse outcome', status: 'active',
    url: 'https://example.org/study', source_locator: 'Table 1', source_support: 'direct',
    statement: 'No measured difference in the test.', limitation: 'One class was tested.',
    setting: 'Controlled human study', comparison: 'Tutoring versus control', outcome: 'Score',
    value: 0, unit_code: 'percentage_point_difference', value_kind: 'estimate',
    finding_url: origin + '/ai-safety.html#asc-001', replication: 'not_established',
  }
  const narrative = { ...active, claim_id: 'asc-002', source_support: 'derived', value: null,
    value_kind: 'narrative', unit_code: null, finding_url: origin + '/ai-safety.html#asc-002' }
  const withdrawn = { ...active, claim_id: 'asc-003', status: 'withdrawn', revision: 2,
    related_claim_ids: [narrative.claim_id], finding_url: null }
  const body = JSON.stringify([active, narrative, withdrawn])
  const file = '/api/v1/ai-safety/claims.json'
  const { createHash } = await import('node:crypto')
  const checksum = createHash('sha256').update(body).digest('hex')
  const snapshot = 'a'.repeat(64)
  let valid = false
  let downloads = 0
  t.mock.method(globalThis, 'fetch', async (url) => {
    if (url === origin + '/api/v1/ai-safety/index.json') {
      return Response.json({ snapshot_sha256: snapshot, files: [{ path: file, sha256: checksum }] })
    }
    assert.equal(url, origin + file)
    downloads++
    return new Response(valid ? body : '[]')
  })
  const client = new Client({ name: 'safety-test', version: '1' })
  t.after(() => client.close())
  await client.connect(new StreamableHTTPClientTransport(endpoint, {
    fetch: (url, options) => worker.fetch(new Request(url, options)),
  }))
  const call = (name, args) => client.callTool({ name, arguments: args })
  const search = (args) => call('search_ai_safety', args)
  const get = (claim_id) => call('get_ai_safety_claim', { claim_id })
  const mismatch = await search({})
  assert.equal(mismatch.isError, true)
  assert.equal(mismatch._meta['org.aisciencetracker/errorCode'], 'UPSTREAM_UNAVAILABLE')
  valid = true
  const page = await search({ query: 'TUTORING score', topic: 'education', type: active.type, limit: 1 })
  assert.deepEqual(JSON.parse(page.content[0].text), page.structuredContent)
  const { results, total, truncated, snapshot_sha256, citation } = page.structuredContent
  assert.deepEqual(results, [{ ...active, citation_url: active.finding_url }])
  assert.equal(total, 2)
  assert.equal(truncated, true)
  assert.equal(snapshot_sha256, snapshot)
  assert.match(citation, /original study.*AI Science Tracker/)
  assert.equal((await search({ offset: 1 })).structuredContent.results[0].claim_id, narrative.claim_id)
  assert.deepEqual((await search({ query: 'nomatch' })).structuredContent.results, [])
  assert.equal((await search({ source_support: 'derived' })).structuredContent.total, 1)
  assert.equal((await get(narrative.claim_id)).structuredContent.value, null)
  const historical = (await get(withdrawn.claim_id)).structuredContent
  assert.deepEqual(historical, { ...withdrawn, citation_url: origin + '/api/v1/ai-safety/claims/asc-003.json',
    snapshot_sha256: snapshot, citation })
  assert.equal((await search({ status: 'withdrawn' })).structuredContent.total, 1)
  assert.equal((await get('asc-999'))._meta['org.aisciencetracker/errorCode'], 'NOT_FOUND')
  for (const result of [await get('../asc-001'), await search({ limit: 21 }), await search({ offset: -1 })]) {
    assert.equal(result.isError, true)
  }
  assert.equal(downloads, 2)
})
