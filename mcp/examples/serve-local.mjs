// Exercise the real Worker and the checked-out AI Safety export over loopback HTTP.
import { readFile } from 'node:fs/promises'
import { createServer } from 'node:http'
import { Readable } from 'node:stream'
import worker from '../worker.js'

const origin = 'http://127.0.0.1:8787'
const files = new Map(['index', 'claims'].map(name => [
  `https://aisciencetracker.org/api/v1/ai-safety/${name}.json`,
  new URL(`../../api/v1/ai-safety/${name}.json`, import.meta.url),
]))
globalThis.fetch = async url => {
  const file = files.get(String(url))
  if (!file) throw new Error('Only local AI Safety data is available')
  return new Response(await readFile(file), { headers: { 'Content-Type': 'application/json' } })
}

createServer(async (req, res) => {
  try {
    const options = { method: req.method, headers: req.headers }
    if (req.method === 'POST') Object.assign(options, { body: Readable.toWeb(req), duplex: 'half' })
    const response = await worker.fetch(new Request(origin + req.url, options))
    res.writeHead(response.status, Object.fromEntries(response.headers))
    if (response.body) Readable.fromWeb(response.body).pipe(res)
    else res.end()
  } catch {
    res.writeHead(500).end()
  }
}).listen(8787, '127.0.0.1', () => console.log(`Listening on ${origin}/mcp`))
