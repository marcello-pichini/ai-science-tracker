# Use AI Safety evidence from an agent

Each Python example discovers tools, searches for an Education finding and opens the returned claim ID through a framework tool. The example prints the original study, comparison, limitation, tracker link, revision and snapshot in one JSON object. No language model or provider key is needed. The same tool objects can be passed to an agent in that framework.

## Run locally

With Node.js 22.12+ and the MCP dependencies installed, start this server from the repository root. It runs the Worker on loopback with the checked-out AI Safety export. There is no D1 binding or external data fetch.

```sh
npm ci --prefix mcp
node mcp/examples/serve-local.mjs
```

In a second terminal, run any example with Python 3.12 and uv. Each script declares its own dependencies. LlamaIndex and CrewAI use different MCP SDK major versions.

```sh
uv run --python 3.12 mcp/examples/langchain_claim.py http://127.0.0.1:8787/mcp
uv run --python 3.12 mcp/examples/llamaindex_claim.py http://127.0.0.1:8787/mcp
uv run --python 3.12 mcp/examples/crewai_claim.py http://127.0.0.1:8787/mcp
```

For normal use after the Worker release, supply `https://mcp.aisciencetracker.org/mcp` as the argument. Use loopback or staging for synthetic tests. A claim's `url` points to the original study. Report its `source_locator`, comparison and limitation. Credit AI Science Tracker with `citation_url`, `claim_id`, `revision` and `snapshot_sha256`.

| Framework | Adapter used |
| --- | --- |
| LangChain | Open `MCPAdapter`, await `list_tools()`, then call `ainvoke()` on the selected tool. The adapter is currently in beta. [LangChain MCP](https://docs.langchain.com/oss/python/langchain/mcp) |
| LlamaIndex | Limit `McpToolSpec` to the two requested names and call the resulting `FunctionTool` objects. [LlamaIndex MCP tools](https://github.com/run-llama/llama_index/tree/main/llama-index-integrations/tools/llama-index-tools-mcp) |
| CrewAI | Open the Streamable HTTP adapter in a context manager and call its named tools. [CrewAI Streamable HTTP](https://docs.crewai.com/en/mcp/streamable-http) |

## SciLink

An existing SciLink installation can opt in for a single analysis session with the supplied configuration. Run this from the repository root after the Worker release. For staging, use a copy of the JSON with the local or staging URL.

```sh
scilink analyze --mcp mcp/examples/scilink.json
```

For example, ask the orchestrator to find a claim on AI tutoring and compare the reported assisted outcome with its study limitation. The option registers the server's tools for the session. SciLink orchestration uses the model configured in that installation. The specified upstream repository is archived. This configuration uses its existing external MCP client and requires no upstream change. [SciLink repository](https://github.com/ziatdinovmax/SciLink) · [Client and CLI configuration at the tested revision](https://github.com/ziatdinovmax/SciLink/blob/2d5b544fb25c624ad7981af0eb5d9e0776448bac/docs/mcp_client_integration.md)

## LangChain package and documentation eligibility

LangChain's adapter already exposes both Tracker tools. A separate package would need a distinct maintained interface, such as a retriever with defined document semantics. These examples use the existing adapter directly.

If such an interface is developed, maintain its implementation and tests in an independent repository, build and publish a distribution to PyPI, and provide user documentation. The documented PyPI token flow requires a verified account and two-factor authentication. After publication, file an **Integration listing** issue in the LangChain docs repository with the display name, language, component, package name, documentation URL and short provider description. A maintainer can trigger the listing automation. The default listing links to the provider's docs. A hosted guide requires at least 50,000 monthly downloads or maintainer selection as featured. [Official publication and listing procedure](https://docs.langchain.com/oss/python/contributing/publish-langchain)
