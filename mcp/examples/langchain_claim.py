# /// script
# requires-python = ">=3.11"
# dependencies = ["langchain[mcp]==1.7.1"]
# ///
"""Discover LangChain tools and use a search result to retrieve its evidence."""
import asyncio
import json
import sys

from langchain.mcp import MCPAdapter


async def main(endpoint):
    async with MCPAdapter(endpoint) as adapter:
        tools = {tool.name: tool for tool in await adapter.list_tools()}
        result = await tools["search_ai_safety"].ainvoke({"topic": "Education", "limit": 1})
        page = json.loads(result[0]["text"])
        claim_id = page["results"][0]["claim_id"]
        result = await tools["get_ai_safety_claim"].ainvoke({"claim_id": claim_id})
        print(result[0]["text"])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
