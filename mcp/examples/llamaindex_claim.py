# /// script
# requires-python = ">=3.11"
# dependencies = ["llama-index-tools-mcp==0.7.0"]
# ///
"""Expose just the two AI Safety tools to a LlamaIndex application."""
import asyncio
import json
import sys

from llama_index.tools.mcp import BasicMCPClient, McpToolSpec


async def main(endpoint):
    spec = McpToolSpec(client=BasicMCPClient(endpoint),
                       allowed_tools=["search_ai_safety", "get_ai_safety_claim"])
    tools = {tool.metadata.name: tool for tool in await spec.to_tool_list_async()}
    search = await tools["search_ai_safety"].acall(topic="Education", limit=1)
    page = json.loads(search.raw_output.content[0].text)
    claim_id = page["results"][0]["claim_id"]
    result = await tools["get_ai_safety_claim"].acall(claim_id=claim_id)
    print(result.raw_output.content[0].text)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
