import { isJsonContentType, readRequestBody } from '@modelcontextprotocol/server'

const discoveryMethods = new Set(['initialize', 'server/discover', 'tools/list'])
const monitorUserAgent = /(?:^|[\s;(])(?:sentineloracle|mcpbeat|ainet[ -]probe|alalanet[ -]prober|toolpulse|hostedmcpbot|histor|ai-science-tracker-monitor|mcptry\.com)(?=$|[/\s;)])/i
const incrementCounters = `
  INSERT INTO mcp_daily (day, tools_succeeded, tools_failed, discovery_messages, known_monitor_requests, tools_unclassified)
  VALUES (?, ?, ?, ?, ?, ?)
  ON CONFLICT(day) DO UPDATE SET
    tools_succeeded = tools_succeeded + excluded.tools_succeeded,
    tools_failed = tools_failed + excluded.tools_failed,
    discovery_messages = discovery_messages + excluded.discovery_messages,
    known_monitor_requests = known_monitor_requests + excluded.known_monitor_requests,
    tools_unclassified = tools_unclassified + excluded.tools_unclassified`

async function record(metrics, day, counters) {
  if (!counters.some(Boolean)) return
  try {
    await metrics.prepare(incrementCounters).bind(day, ...counters).run()
  } catch {
    console.warn('Unable to write MCP analytics counters')
  }
}

async function readMetricsBody(request, maxBytes) {
  if (!isJsonContentType(request.headers.get('Content-Type'))) return
  try {
    const body = await readRequestBody(request.clone(), maxBytes)
    if (!body.tooLarge) return JSON.parse(body.text)
  } catch {
    // The MCP handler still handles malformed or unreadable requests normally.
  }
}

async function* responseMessages(response) {
  if (isJsonContentType(response.headers.get('Content-Type'))) {
    yield* [await response.json()].flat()
    return
  }
  if (!response.headers.get('Content-Type')?.startsWith('text/event-stream') || !response.body) return
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      buffer += value
      const events = buffer.split(/\r?\n\r?\n/)
      buffer = events.pop()
      for (const event of events) {
        const data = event.split(/\r?\n/).filter((line) => line.startsWith('data:')).map((line) => line.slice(5)).join('\n')
        if (data) yield JSON.parse(data)
      }
    }
  } finally {
    // Cancelling the cloned branch can wait for the client's branch to finish.
    void reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

async function toolOutcomes(response, pending, remaining) {
  if (!response.ok) return [0, remaining, 0]
  let succeeded = 0
  let failed = 0
  try {
    for await (const message of responseMessages(response)) {
      const count = pending.get(message?.id)
      if (!count || message.jsonrpc !== '2.0') continue
      if (message.error || message.result?.isError === true) failed++
      else if (Array.isArray(message.result?.content)) succeeded++
      else continue
      pending.set(message.id, count - 1)
      if (--remaining === 0) break
    }
  } catch {
    // An unreadable reply leaves its outstanding calls unclassified.
  }
  return [succeeded, failed, remaining]
}

export async function serveMeasuredMcp(handler, request, metrics, ctx, maxBytes) {
  if (!metrics) return handler.fetch(request)
  const day = new Date().toISOString().slice(0, 10)
  if (monitorUserAgent.test(request.headers.get('User-Agent') ?? '')) {
    const measurement = record(metrics, day, [0, 0, 0, 1, 0])
    if (ctx) ctx.waitUntil(measurement)
    else await measurement
    return handler.fetch(request)
  }

  const parsedBody = await readMetricsBody(request, maxBytes)
  const pending = new Map()
  let calls = 0
  let discovery = 0
  for (const message of [parsedBody].flat()) {
    if (message?.jsonrpc !== '2.0' || !['number', 'string'].includes(typeof message.id)) continue
    if (message.method === 'tools/call') {
      pending.set(message.id, (pending.get(message.id) ?? 0) + 1)
      calls++
    } else if (discoveryMethods.has(message.method)) discovery++
  }

  const response = await handler.fetch(request, { parsedBody })
  if (calls === 0 && discovery === 0) return response
  const measurement = calls === 0
    ? record(metrics, day, [0, 0, discovery, 0, 0])
    : toolOutcomes(response.clone(), pending, calls).then(([succeeded, failed, unclassified]) =>
      record(metrics, day, [succeeded, failed, discovery, 0, unclassified]))
  if (ctx) ctx.waitUntil(measurement)
  else await measurement
  return response
}
