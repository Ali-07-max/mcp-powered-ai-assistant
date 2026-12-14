import asyncio
import json

from enterprise_mcp_assistant.mcp.manager import MCPClientManager

SERVERS = {
    "demo": "http://127.0.0.1:8001/mcp",
    "postgres": "http://127.0.0.1:8002/mcp",
    "crm": "http://127.0.0.1:8003/mcp",
}


async def execute_tool(manager, name, arguments):
    print(f"\n========== {name} ==========")

    result = await manager.call_tool(name, arguments)

    if result.is_error:
        raise RuntimeError(f"Tool execution failed: {name}")

    print(json.dumps(result.structured_content, indent=2))


async def main():
    async with MCPClientManager(SERVERS) as manager:
        print("CONNECTED SERVERS:", manager.connected_servers)

        print("\n========== DISCOVERED TOOLS ==========")

        for tool in manager.list_tools():
            print(f"{tool.qualified_name}: {tool.description}")

        operations = [
            (
                "demo__add_numbers",
                {"a": 100, "b": 250},
            ),
            (
                "postgres__get_sales_summary",
                {
                    "start_date": "2026-11-01",
                    "end_date": "2026-12-01",
                },
            ),
            (
                "crm__search_customers",
                {"query": "Aster Retail"},
            ),
            (
                "crm__get_customer_details",
                {"customer_id": 1},
            ),
            (
                "crm__get_customer_interactions",
                {"customer_id": 1},
            ),
            (
                "crm__list_open_opportunities",
                {},
            ),
        ]

        print("\n========== CROSS-SYSTEM EXECUTION ==========")

        for name, arguments in operations:
            await execute_tool(manager, name, arguments)

    print("\nAll three MCP servers completed successfully.")


if __name__ == "__main__":
    asyncio.run(main())
