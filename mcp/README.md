# AI Science Tracker MCP

Why the tracker exists: [read the manifesto](https://aisciencetracker.org/manifesto.html).

This read-only Streamable HTTP Worker serves the stateless 2026-07-28 MCP revision and, for 2025-era clients, the same tools without sessions (`@modelcontextprotocol/server` `createMcpHandler`). It reads the public catalog files and per-record API at `aisciencetracker.org`; `get_vulnerability` also reads the CVE Program and OSV.dev live for IDs outside the preview (flagged `openWorldHint`). 2026 clients may cache the tool list for an hour. The catalog remains maintained and hosted by the existing GitHub Pages workflow.

The configured production endpoint is `https://mcp.aisciencetracker.org/mcp`. An MCP client connects directly to that URL. It does not need a token.

```sh
codex mcp add ai-science-tracker --url https://mcp.aisciencetracker.org/mcp
amp mcp add ai-science-tracker https://mcp.aisciencetracker.org/mcp
opencode mcp add ai-science-tracker --url https://mcp.aisciencetracker.org/mcp
```

Tools: `search_discoveries`, `get_discovery`, `list_fields`, `search_vulnerabilities`, `get_vulnerability`, `get_math_attack_summary`, `search_math_attack_results`, `get_open_problems_summary`, `search_open_problems`, `search_ai_safety` and `get_ai_safety_claim`.

Search AI Safety by terms, exact topic, finding type, source support or status. Active claims are the default. Every hit includes the published comparison, evidence, source locator and limitation. Fetch a hit by `claim_id`, cite the study and link to `citation_url` with ID, revision and `snapshot_sha256`. The two tools use the flat export checked against its index digest. See the [client examples](examples/README.md) and [release checklist](release.md).

The two Math attack tools read `data/open-problems.json` and the monthly result files it lists in `data/open-problems/` (the page `open-problems.html`): the summary gives Left to Solve and P versus NP counts, programs, papers and results per day; the search filters Left to Solve results by words in the title, problem id or GitHub handle, outcome, model family and date.

Search supports optional terms, publication year, field, organization, result limit and offset, and reports the total number of matches. Each result carries a stable ID, a short summary, the original source and the catalog link. Each term must match the start of a word in the title, field, organization, AI technology or summary (so `whale` finds `whales`, but `ants` does not find `variants`); terms of three letters or fewer must match a whole word (`ml` does not find `mlp`). Query words are cut to a short stem, so inflections and derived forms match (`antibiotics` finds `antibiotic`, `archaeology` finds `archaeological`, `deciphered` finds `deciphering`); hyphenated model names stay one term (`GPT-5` does not match every record with `GPT` and a 5), and common filler words (`how`, `new`, `for`) and `AI` itself, which every record shares, are ignored. When no record matches every term of a query with three or more terms, the records matching most of them are returned and flagged `partial_match`. Matching ignores accents and British/American spelling (`tumour`/`tumor`, `optimisation`/`optimization`) while keeping the original spelling, expands common abbreviations (`LLM`, `ML`, `RL`, `GNN`, `CNN`, `MRI`, `CT`) and recognizes listed variants (`Nasca`/`Nazca`, `Herculaneum`/`Ercolano`). Add new variants to `synonymGroups` in `worker.js`. Exact DOI lookup uses the public DOI index, including source links and OpenAlex citation aliases. A citation DOI may refer to another version. Shared DOIs return all linked records. Each record retains its reviewed source and publication date. The field filter accepts a field name or part of one (`bio`, `materials science`). Organization filters keep every word. Title matches rank first. `get_discovery` answers from the warm catalog when it has one and otherwise reads the per-record API. Look up a discovery by the ID returned by search to get its original source and full evidence notes. Tool results are returned both as JSON text and as structured content.

The Worker keeps the parsed, indexed catalog for up to 10 minutes per warm isolate; concurrent requests share one download, and a failed refresh keeps serving the previous copy. It is stateless: only `POST /mcp` is accepted (`GET` and `DELETE` return 405). Each client IP is limited to 300 requests per minute through the Workers rate-limiting binding in `wrangler.toml`.

From this directory, use Node.js 22.12 or later (Wrangler refuses older versions).

```sh
npm ci
npm test
npm run dev
```

With a Cloudflare account authorized for the project's zone, run `npm run deploy` to deploy the Worker and its custom subdomain. Apply any pending D1 migrations first with `npx wrangler d1 migrations apply ai-science-tracker-mcp-metrics --remote`.

## Daily MCP counters

Open **Cloudflare → D1 → ai-science-tracker-mcp-metrics → Console** and run this query. Days are UTC and collection starts when the Worker with the binding is deployed.

```sql
SELECT * FROM mcp_daily ORDER BY day DESC LIMIT 30;
```

The Worker counts `initialize`, `server/discover` and `tools/list` as discovery. A `tools/call` succeeds when its matching JSON-RPC reply contains tool content and no MCP error flag. HTTP rejections handled by the MCP transport and JSON-RPC or tool errors count as failures. A missing or unreadable terminal reply counts as unclassified. Malformed inputs without an identifiable RPC request, other methods and requests rejected by the Worker's origin or rate-limit checks are outside these counters. Requests from recognized monitor and directory user agents, and VerifyMCP probe calls to its made-up `__verifymcp_*__` tools, enter only the monitor counter, once per POST. Client-reported user agents leave unidentified monitoring traffic possible. Each measured request increments one daily D1 row atomically. D1 write errors appear in Workers Logs. The current UTC day is partial.

In Workers Logs, filter for `event = "mcp_tool_failure"` to inspect measured failures. Each event includes the registered tool name (or `unknown`) and an error code. Codes are numeric JSON-RPC errors, `NO_SEARCHABLE_TERMS`, `NOT_FOUND`, `UPSTREAM_UNAVAILABLE`, `TOOL_ERROR` for an uncoded tool error, or `HTTP_<status>` when the transport gives no numeric code.

The same D1 database stores daily tool outcomes by client family:

```sql
SELECT day, client_family, tool, succeeded, failed, unclassified
FROM mcp_tool_daily
ORDER BY day DESC, client_family, succeeded DESC, tool;
```

The Worker maps self-reported HTTP user agents to `claude` (Claude-User), `codex` (codex-mcp-client), `openai`, `pi_desktop`, or `other` before writing to D1. Client families describe reported software and can be wrong or missing. Tool names are limited to registered tools and the `unknown` bucket. Discovery and recognized monitor requests do not enter these rows. The totals and the per-tool counts for each measured request are written in one transaction. The breakdown starts at deployment and captures tool names rather than query topics or unique users.

## MCP Registry listing

`server.json` describes this remote server for the official MCP Registry (namespace `io.github.marcello-pichini`, verified through GitHub sign-in). Bump `version` (also in `gemini-extension.json` and `plugins/chatgpt-ai-science-tracker/plugin.json`) when the Worker changes. On `main`, `.github/workflows/mcp-registry.yml` publishes a changed `server.json` with GitHub OIDC; to publish by hand from this directory:

```sh
mcp-publisher login github
mcp-publisher publish
```

## Privacy

The tools expose read-only public data. The service has no accounts or cookies. Cloudflare Workers receives each request and uses the client IP address for its rate limiter. Workers Logs keeps Cloudflare's invocation records for its short retention period. D1 stores UTC dates, fixed client and tool labels, and numeric counters. The Worker uses the user agent in memory to recognize known monitors and client families. The D1 counters and the application fields in failure events contain no arguments, replies, request IDs, IP addresses or raw user agents. Questions or objections: [open an issue](https://github.com/marcello-pichini/ai-science-tracker/issues).
