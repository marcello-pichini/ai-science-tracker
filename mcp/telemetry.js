import { isJsonContentType, readRequestBody } from '@modelcontextprotocol/server'

// VerifyMCP probes call a made-up tool from a generic Go user agent, so they are recognized by tool name.
const probeToolName = /^__verifymcp_[a-z0-9_]*__$/i
const discoveryMethods = new Set(['initialize', 'server/discover', 'tools/list'])
const monitorUserAgent = /(?:^|[\s;(])(?:sentineloracle|mcpbeat|ainet[ -]probe|alalanet[ -]prober|toolpulse|hostedmcpbot|histor|ai-science-tracker-monitor|mcptry\.com|mcpcheckup-probe)(?=$|[/\s;)])/i
const clientFamilies = [
  ['claude', /^claude-user(?:$|[/\s;(])/i],
  ['codex', /^codex-mcp-client(?:$|[/\s;(])/i],
  ['openai', /^openai-mcp(?:$|[/\s;(])/i],
  ['pi_desktop', /(?:^|[\s;(])pi-desktop(?:$|[/\s;)])/i],
]
export const toolErrorCodeKey = 'org.aisciencetracker/errorCode'
const applicationErrorCodes = new Set(['NO_SEARCHABLE_TERMS', 'NOT_FOUND', 'UPSTREAM_UNAVAILABLE'])
const incrementCounters = `
  INSERT INTO mcp_daily (day, tools_succeeded, tools_failed, discovery_messages, known_monitor_requests, tools_unclassified)
  VALUES (?, ?, ?, ?, ?, ?)
  ON CONFLICT(day) DO UPDATE SET
    tools_succeeded = tools_succeeded + excluded.tools_succeeded,
    tools_failed = tools_failed + excluded.tools_failed,
    discovery_messages = discovery_messages + excluded.discovery_messages,
    known_monitor_requests = known_monitor_requests + excluded.known_monitor_requests,
    tools_unclassified = tools_unclassified + excluded.tools_unclassified`
const incrementToolCounters = `
  INSERT INTO mcp_tool_daily (day, client_family, tool, succeeded, failed, unclassified)
  VALUES (?, ?, ?, ?, ?, ?)
  ON CONFLICT(day, client_family, tool) DO UPDATE SET
    succeeded = succeeded + excluded.succeeded,
    failed = failed + excluded.failed,
    unclassified = unclassified + excluded.unclassified`

async function record(metrics, day, { discovery = 0, monitors = 0, client, tools }) {
  try {
    let succeeded = 0
    let failed = 0
    let unclassified = 0
    const toolWrites = []
    if (tools?.size) {
      const incrementTool = metrics.prepare(incrementToolCounters)
      for (const [tool, counts] of tools) {
        succeeded += counts.succeeded
        failed += counts.failed
        unclassified += counts.unclassified
        toolWrites.push(incrementTool.bind(day, client, tool, counts.succeeded, counts.failed, counts.unclassified))
      }
    }
    const daily = metrics.prepare(incrementCounters).bind(day, succeeded, failed, discovery, monitors, unclassified)
    if (toolWrites.length) await metrics.batch([daily, ...toolWrites])
    else await daily.run()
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

// Diagnostics only: short, single-line, never the arguments.
const clip = (text) => (typeof text === 'string' ? text.replace(/\s+/g, ' ').slice(0, 200) : undefined)

function logToolFailure(tool, errorCode, requested, message) {
  const detail = { requested_tool: clip(requested), message: clip(message) }
  console.warn({ event: 'mcp_tool_failure', tool, error_code: errorCode, ...Object.fromEntries(Object.entries(detail).filter(([, v]) => v)) })
}

function countToolOutcome(tools, tool, outcome, count = 1) {
  const counts = tools.get(tool) ?? { succeeded: 0, failed: 0, unclassified: 0 }
  counts[outcome] += count
  tools.set(tool, counts)
}

async function toolOutcomes(response, pending, remaining) {
  const tools = new Map()
  if (!response.ok) {
    const reply = await response.json().catch(() => null)
    const code = reply?.error?.code
    const errorCode = Number.isSafeInteger(code) ? code : `HTTP_${response.status}`
    for (const { tool, count, requested } of pending.values()) {
      for (let i = 0; i < count; i++) logToolFailure(tool, errorCode, requested, reply?.error?.message)
      countToolOutcome(tools, tool, 'failed', count)
    }
    return tools
  }
  try {
    for await (const message of responseMessages(response)) {
      const call = pending.get(message?.id)
      if (!call?.count || message.jsonrpc !== '2.0') continue
      if (message.error || message.result?.isError === true) {
        const code = message.error?.code
        const applicationCode = message.result?._meta?.[toolErrorCodeKey]
        const errorCode = Number.isSafeInteger(code) ? code
          : applicationErrorCodes.has(applicationCode) ? applicationCode : 'TOOL_ERROR'
        logToolFailure(call.tool, errorCode, call.requested, message.error?.message ?? message.result?.content?.[0]?.text)
        countToolOutcome(tools, call.tool, 'failed')
      } else if (Array.isArray(message.result?.content)) {
        countToolOutcome(tools, call.tool, 'succeeded')
      } else continue
      call.count--
      if (--remaining === 0) break
    }
  } catch {
    // An unreadable reply leaves its outstanding calls unclassified.
  }
  for (const { tool, count } of pending.values()) {
    if (count) countToolOutcome(tools, tool, 'unclassified', count)
  }
  return tools
}

export async function serveMeasuredMcp(handler, request, metrics, ctx, maxBytes, registeredTools) {
  if (!metrics) return handler.fetch(request)
  const day = new Date().toISOString().slice(0, 10)
  const userAgent = request.headers.get('User-Agent') ?? ''
  if (monitorUserAgent.test(userAgent)) {
    const measurement = record(metrics, day, { monitors: 1 })
    if (ctx) ctx.waitUntil(measurement)
    else await measurement
    return handler.fetch(request)
  }

  const parsedBody = await readMetricsBody(request, maxBytes)
  const pending = new Map()
  let calls = 0
  let discovery = 0
  let probes = 0
  for (const message of [parsedBody].flat()) {
    if (message?.jsonrpc !== '2.0' || !['number', 'string'].includes(typeof message.id)) continue
    if (message.method === 'tools/call') {
      const name = message.params?.name
      if (typeof name === 'string' && probeToolName.test(name)) { probes++; continue }
      const tool = registeredTools.has(name) ? name : 'unknown'
      const previous = pending.get(message.id)
      pending.set(message.id, {
        tool: !previous || previous.tool === tool ? tool : 'unknown',
        count: (previous?.count ?? 0) + 1,
        requested: previous?.requested ?? (tool === 'unknown' ? name : undefined),
      })
      calls++
    } else if (discoveryMethods.has(message.method)) discovery++
  }

  const response = await handler.fetch(request, { parsedBody })
  if (calls === 0 && discovery === 0 && probes === 0) return response
  const monitors = probes ? 1 : 0
  const measurement = calls === 0
    ? record(metrics, day, { discovery, monitors })
    : toolOutcomes(response.clone(), pending, calls).then((tools) => {
      const client = clientFamilies.find(([, pattern]) => pattern.test(userAgent))?.[0] ?? 'other'
      return record(metrics, day, { discovery, monitors, client, tools })
    })
  if (ctx) ctx.waitUntil(measurement)
  else await measurement
  return response
}
