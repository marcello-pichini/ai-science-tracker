# AI Science Tracker MCP

This read-only Streamable HTTP Worker serves the stateless 2026-07-28 MCP revision and, for 2025-era clients, the same tools without sessions (`@modelcontextprotocol/server` `createMcpHandler`). It reads the public catalog files and per-record API at `aisciencetracker.org`; `get_vulnerability` also reads the CVE Program and OSV.dev live for IDs outside the preview (flagged `openWorldHint`). 2026 clients may cache the tool list for an hour. The catalog remains maintained and hosted by the existing GitHub Pages workflow.

The configured production endpoint is `https://mcp.aisciencetracker.org/mcp`. An MCP client connects directly to that URL. It does not need a token.

```sh
codex mcp add ai-science-tracker --url https://mcp.aisciencetracker.org/mcp
amp mcp add ai-science-tracker https://mcp.aisciencetracker.org/mcp
opencode mcp add ai-science-tracker --url https://mcp.aisciencetracker.org/mcp
```

Tools: `search_discoveries`, `get_discovery`, `list_fields`, `search_vulnerabilities`, `get_vulnerability`, `get_math_attack_summary`, `search_math_attack_results`, `get_open_problems_summary` and `search_open_problems`.

The two Math attack tools read `data/open-problems.json` and the monthly result files it lists in `data/open-problems/` (the page `open-problems.html`): the summary gives Left to Solve and P versus NP counts, programs, papers and results per day; the search filters Left to Solve results by words in the title, problem id or GitHub handle, outcome, model family and date.

Search supports optional terms, publication year, field, organization, result limit and offset, and reports the total number of matches. Each result carries a stable ID, a short summary, the original source and the catalog link. Each term must match the start of a word in the title, field, organization, AI technology or summary (so `whale` finds `whales`, but `ants` does not find `variants`); terms of three letters or fewer must match a whole word (`ml` does not find `mlp`). Query words are cut to a short stem, so inflections and derived forms match (`antibiotics` finds `antibiotic`, `archaeology` finds `archaeological`, `deciphered` finds `deciphering`); hyphenated model names stay one term (`GPT-5` does not match every record with `GPT` and a 5), and common filler words (`how`, `new`, `for`) and `AI` itself, which every record shares, are ignored. When no record matches every term of a query with three or more terms, the records matching most of them are returned and flagged `partial_match`. Matching ignores accents and British/American spelling (`tumour`/`tumor`, `optimisation`/`optimization`) while keeping the original spelling, expands common abbreviations (`LLM`, `ML`, `RL`, `GNN`, `CNN`, `MRI`, `CT`) and recognizes listed variants (`Nasca`/`Nazca`, `Herculaneum`/`Ercolano`). Add new variants to `synonymGroups` in `worker.js`. Exact DOI lookup uses the public DOI index, including source links and OpenAlex citation aliases. A citation DOI may refer to another version. Shared DOIs return all linked records. Each record retains its reviewed source and publication date. The field filter accepts a field name or part of one (`bio`, `materials science`). Organization filters keep every word. Title matches rank first. `get_discovery` answers from the warm catalog when it has one and otherwise reads the per-record API. Look up a discovery by the ID returned by search to get its original source and full evidence notes. Tool results are returned both as JSON text and as structured content.

The Worker keeps the parsed, indexed catalog for up to 10 minutes per warm isolate; concurrent requests share one download, and a failed refresh keeps serving the previous copy. It is stateless: only `POST /mcp` is accepted (`GET` and `DELETE` return 405). Each client IP is limited to 300 requests per minute through the Workers rate-limiting binding in `wrangler.toml`.

From this directory, use Node.js 22.12 or later (Wrangler refuses older versions).

```sh
npm ci
npm test
npm run dev
```

With a Cloudflare account authorized for the project's zone and using Workers Free, run `npm run deploy` to deploy the Worker and its custom subdomain. The Worker has no storage bindings, model calls or paid feature dependencies.

## MCP Registry listing

`server.json` describes this remote server for the official MCP Registry (namespace `io.github.marcello-pichini`, verified through GitHub sign-in). Bump `version` (also in `gemini-extension.json` and `plugins/chatgpt-ai-science-tracker/plugin.json`) when the Worker changes. On `main`, `.github/workflows/mcp-registry.yml` publishes a changed `server.json` with GitHub OIDC; to publish by hand from this directory:

```sh
mcp-publisher login github
mcp-publisher publish
```

## Privacy

The server is read-only and has no accounts, cookies or storage. It runs on Cloudflare Workers, which receives each request; the client IP address is used only by Cloudflare's rate limiter, to cap requests per client per minute. The project does not log tool arguments or keep IP addresses itself. Workers Logs (`[observability]` in `wrangler.toml`) keeps Cloudflare's invocation records (time, status, errors, request metadata) for Cloudflare's short retention period, used only to diagnose failures; nothing is sent to third parties other than Cloudflare as hosting processor. Tool calls read only the public catalog files on aisciencetracker.org. The website's own privacy note is in the footer of every page. Questions or objections: [open an issue](https://github.com/marcello-pichini/ai-science-tracker/issues).
