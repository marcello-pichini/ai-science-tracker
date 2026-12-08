import assert from 'node:assert/strict'
import test from 'node:test'
import { Client as ModernClient, StreamableHTTPClientTransport as ModernTransport } from '@modelcontextprotocol/client'
import { serveMeasuredMcp } from './telemetry.js'
import worker from './worker.js'

const endpoint = 'https://mcp.aisciencetracker.org/mcp'
const privateArgument = 'private-argument-marker'

function metrics() {
  const points = []
  const toolPoints = []
  const batches = []
  const pending = []
  const db = {
    prepare: (sql) => ({ bind: (day, ...values) => ({
      run: async () => {
        assert.match(day, /^\d{4}-\d\d-\d\d$/)
        if (sql.includes('INSERT INTO mcp_tool_daily ')) {
          assert.match(sql, /ON CONFLICT\(day, client_family, tool\) DO UPDATE/)
          toolPoints.push(values)
        } else {
          assert.match(sql, /ON CONFLICT\(day\) DO UPDATE/)
          points.push(values)
        }
      },
    }) }),
    batch: async (statements) => {
      batches.push(statements.length)
      for (const statement of statements) await statement.run()
    },
  }
  const ctx = { waitUntil: (task) => pending.push(task) }
  return { points, toolPoints, batches, pending, db, ctx, fetch: (request) => worker.fetch(request, { MCP_METRICS: db }, ctx) }
}

function rpc(id, method, params) {
  return { jsonrpc: '2.0', id, method, params }
}

function post(body, userAgent = 'test-client') {
  return new Request(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream', 'User-Agent': userAgent },
    body: JSON.stringify(body),
  })
}

test('legacy MCP reports results, discovery and known monitor traffic in separate counters', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => Response.json([]))
  const warning = t.mock.method(console, 'warn', () => {})
  const { points, toolPoints, batches, pending, fetch } = metrics()
  const success = rpc(1, 'tools/call', { name: 'list_fields', arguments: {} })
  const failure = rpc(2, 'tools/call', { name: privateArgument, arguments: {} })
  const discovery = rpc(3, 'tools/list')

  const mixed = await fetch(post([success, failure, discovery], 'Claude-User'))
  const body = await mixed.text()
  assert.equal(mixed.status, 200)
  assert.match(body, /"isError":false/)
  assert.match(body, /"error"|"isError":true/)
  await (await fetch(post(success, 'SentinelOracle/1.0'))).text()
  await (await fetch(post(discovery, 'test-client mcpbeat/1.0'))).text()
  await (await fetch(post(discovery, 'test-client mcpbeat-compatible'))).text()
  await Promise.all(pending)
  assert.deepEqual(points.sort((a, b) => a.join().localeCompare(b.join())), [
    [0, 0, 0, 1, 0],
    [0, 0, 0, 1, 0],
    [0, 0, 1, 0, 0],
    [1, 1, 1, 0, 0],
  ])
  assert.ok(!JSON.stringify(points).includes(privateArgument))
  assert.deepEqual(toolPoints.sort((a, b) => a[1].localeCompare(b[1])), [
    ['claude', 'list_fields', 1, 0, 0],
    ['claude', 'unknown', 0, 1, 0],
  ])
  assert.deepEqual(batches, [3])
  assert.deepEqual(warning.mock.calls.map(({ arguments: args }) => args), [
    [{ event: 'mcp_tool_failure', tool: 'unknown', error_code: -32602, requested_tool: privateArgument, message: `Tool ${privateArgument} not found` }],
  ])
})

test('directory probes that call made-up tools count as monitor traffic, not failures', async (t) => {
  const warning = t.mock.method(console, 'warn', () => {})
  const { points, toolPoints, pending, fetch } = metrics()
  await (await fetch(post(rpc(1, 'tools/call', { name: '__mcpcheckup_probe_nonexistent_tool__', arguments: {} }), 'MCPCheckup-Probe/1.0 (+https://mcpcheckup.com/probe)'))).text()
  await (await fetch(post(rpc(2, 'tools/call', { name: '__verifymcp_auth_probe_e334f2ed9da8d55a__', arguments: {} }), 'Go-http-client/2.0'))).text()
  await Promise.all(pending)
  assert.deepEqual(points, [[0, 0, 0, 1, 0], [0, 0, 0, 1, 0]])
  assert.deepEqual(toolPoints, [])
  assert.equal(warning.mock.calls.length, 0)
})

test('modern MCP counts application errors even when HTTP succeeds', async (t) => {
  const warning = t.mock.method(console, 'warn', () => {})
  const { points, toolPoints, batches, pending, fetch } = metrics()
  const statuses = []
  const client = new ModernClient({ name: 'modern-test', version: '1.0.0' }, { versionNegotiation: { mode: { pin: '2026-07-28' } } })
  t.after(() => client.close())
  await client.connect(new ModernTransport(new URL(endpoint), { fetch: async (url, options) => {
    const request = new Request(url, options)
    request.headers.set('User-Agent', 'codex-mcp-client/1.0')
    const response = await fetch(request)
    statuses.push(response.status)
    return response
  } }))
  assert.equal(client.getProtocolEra(), 'modern')
  assert.equal((await client.callTool({ name: 'search_discoveries', arguments: { query: '???' } })).isError, true)
  await Promise.all(pending)
  assert.equal(statuses.at(-1), 200)
  assert.ok(points.some((point) => point[2] === 1))
  assert.deepEqual(points.at(-1), [0, 1, 0, 0, 0])
  assert.deepEqual(toolPoints, [['codex', 'search_discoveries', 0, 1, 0]])
  assert.deepEqual(batches, [2])
  assert.deepEqual(warning.mock.calls.map(({ arguments: args }) => args), [
    [{ event: 'mcp_tool_failure', tool: 'search_discoveries', error_code: 'NO_SEARCHABLE_TERMS', message: '{"error":"The query has no searchable words."}' }],
  ])
})

test('MCP transport rejections log the numeric code, registered tool name and server message, never arguments', async (t) => {
  const warning = t.mock.method(console, 'warn', () => {})
  const { points, toolPoints, pending, fetch } = metrics()
  const request = post(rpc(1, 'tools/call', { name: 'get_discovery', arguments: { id: privateArgument } }), privateArgument)
  request.headers.set('Accept', 'text/plain')

  const response = await fetch(request)
  assert.equal(response.status, 406)
  assert.equal((await response.json()).error.code, -32000)
  await Promise.all(pending)

  assert.deepEqual(points, [[0, 1, 0, 0, 0]])
  assert.deepEqual(toolPoints, [['other', 'get_discovery', 0, 1, 0]])
  assert.deepEqual(warning.mock.calls.map(({ arguments: args }) => args), [
    [{ event: 'mcp_tool_failure', tool: 'get_discovery', error_code: -32000, message: 'Not Acceptable: Client must accept both application/json and text/event-stream' }],
  ])
})

test('tool counts reconcile when a batch includes a missing terminal reply', async () => {
  const { points, toolPoints, batches, pending, db, ctx } = metrics()
  const request = post([
    rpc(1, 'tools/call', { name: 'list_fields', arguments: {} }),
    rpc(2, 'tools/call', { name: 'list_fields', arguments: {} }),
    rpc(3, 'tools/call', { name: 'list_fields', arguments: {} }),
  ], 'OpenAI-MCP/1.0')
  const handler = { fetch: async () => Response.json([
    { jsonrpc: '2.0', id: 2 },
    { jsonrpc: '2.0', id: 3, result: { content: [] } },
    { jsonrpc: '2.0', id: 1, result: { content: [] } },
  ]) }
  const response = await serveMeasuredMcp(handler, request, db, ctx, 16 * 1024, new Set(['list_fields']))
  await response.text()
  await Promise.all(pending)

  assert.deepEqual(points, [[2, 0, 0, 0, 1]])
  assert.deepEqual(toolPoints, [['openai', 'list_fields', 2, 0, 1]])
  assert.deepEqual(batches, [2])
})
