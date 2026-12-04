import assert from 'node:assert/strict'
import test from 'node:test'
import { Client as ModernClient, StreamableHTTPClientTransport as ModernTransport } from '@modelcontextprotocol/client'
import worker from './worker.js'

const endpoint = 'https://mcp.aisciencetracker.org/mcp'
const privateArgument = 'private-argument-marker'

function metrics() {
  const points = []
  const pending = []
  const env = { MCP_METRICS: { prepare: (sql) => ({ bind: (day, ...counters) => ({
    run: async () => {
      assert.match(sql, /ON CONFLICT\(day\) DO UPDATE/)
      assert.match(day, /^\d{4}-\d\d-\d\d$/)
      points.push(counters)
    },
  }) }) } }
  const ctx = { waitUntil: (task) => pending.push(task) }
  return { points, pending, fetch: (request) => worker.fetch(request, env, ctx) }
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
  const { points, pending, fetch } = metrics()
  const success = rpc(1, 'tools/call', { name: 'list_fields', arguments: {} })
  const failure = rpc(2, 'tools/call', { name: privateArgument, arguments: {} })
  const discovery = rpc(3, 'tools/list')

  const mixed = await fetch(post([success, failure, discovery]))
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
})

test('modern MCP counts application errors even when HTTP succeeds', async (t) => {
  const { points, pending, fetch } = metrics()
  const statuses = []
  const client = new ModernClient({ name: 'modern-test', version: '1.0.0' }, { versionNegotiation: { mode: { pin: '2026-07-28' } } })
  t.after(() => client.close())
  await client.connect(new ModernTransport(new URL(endpoint), { fetch: async (url, options) => {
    const response = await fetch(new Request(url, options))
    statuses.push(response.status)
    return response
  } }))
  assert.equal(client.getProtocolEra(), 'modern')
  assert.equal((await client.callTool({ name: 'search_discoveries', arguments: { query: '???' } })).isError, true)
  await Promise.all(pending)
  assert.equal(statuses.at(-1), 200)
  assert.ok(points.some((point) => point[2] === 1))
  assert.deepEqual(points.at(-1), [0, 1, 0, 0, 0])
})
