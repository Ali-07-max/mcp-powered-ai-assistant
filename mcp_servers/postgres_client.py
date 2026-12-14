import asyncio
import json

from enterprise_mcp_assistant.mcp.manager import MCPClientManager


async def main() -> None:
    servers = {
        "postgres": "http://127.0.0.1:8002/mcp",
    }

    async with MCPClientManager(servers) as manager:
        print("Connected:", manager.connected_servers)

        print("\n========== DISCOVERED TOOLS ==========")

        for tool in manager.list_tools():
            print(f"{tool.qualified_name}: {tool.description}")

        operations = [
            (
                "postgres__list_sales_datasets",
                {},
            ),
            (
                "postgres__get_sales_summary",
                {
                    "start_date": "2026-11-01",
                    "end_date": "2026-12-01",
                },
            ),
            (
                "postgres__get_sales_by_region",
                {
                    "start_date": "2026-11-01",
                    "end_date": "2026-12-01",
                },
            ),
        ]

        for tool_name, arguments in operations:
            print(f"\n========== {tool_name} ==========")

            result = await manager.call_tool(tool_name, arguments)

            if result.is_error:
                raise RuntimeError(f"Execution failed: {tool_name}")

            print(
                json.dumps(
                    result.structured_content,
                    indent=2,
                )
            )


if __name__ == "__main__":
    asyncio.run(main())
