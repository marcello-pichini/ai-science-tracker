# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["crewai-tools[mcp]==1.15.56"]
# ///
"""Call the same tools available to a CrewAI agent without running an LLM."""
import json
import sys

from crewai_tools import MCPServerAdapter


def main(endpoint):
    with MCPServerAdapter({"url": endpoint, "transport": "streamable-http"}) as tools:
        search = tools["search_ai_safety"].run(topic="Education", limit=1)
        claim_id = json.loads(search)["results"][0]["claim_id"]
        print(tools["get_ai_safety_claim"].run(claim_id=claim_id))


if __name__ == "__main__":
    main(sys.argv[1])
