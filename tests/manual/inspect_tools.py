import asyncio
import json

from enterprise_mcp_assistant.mcp.manager import MCPClientManager

SERVERS = {
    "demo": "http://127.0.0.1:8001/mcp",
    "postgres": "http://127.0.0.1:8002/mcp",
    "crm": "http://127.0.0.1:8003/mcp",
    "google_sheets": "http://127.0.0.1:8004/mcp",
    "slack": "http://127.0.0.1:8005/mcp",
}


async def main():
    async with MCPClientManager(SERVERS) as manager:
        for tool in manager.tool_definitions():
            print(f"\n{'=' * 60}")
            print("TOOL:", tool["name"])
            print("DESCRIPTION:", tool.get("description"))
            print("INPUT SCHEMA:")
            print(json.dumps(tool.get("input_schema"), indent=2))


if __name__ == "__main__":
    asyncio.run(main())
