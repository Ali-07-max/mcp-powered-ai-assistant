import asyncio
import json

from enterprise_mcp_assistant.mcp.manager import MCPClientManager

SERVER_URL = "http://127.0.0.1:8001/mcp"


async def main() -> None:
    print(f"Connecting to MCP server: {SERVER_URL}")

    async with MCPClientManager({"demo": SERVER_URL}) as manager:
        print("\nConnected servers:", manager.connected_servers)

        tools = manager.list_tools()

        print("\n========== DISCOVERED TOOLS ==========")

        for tool in tools:
            print(f"\nTool: {tool.qualified_name}")
            print(f"Description: {tool.description}")
            print(json.dumps(tool.input_schema, indent=2))

        operations = [
            ("demo__add_numbers", {"a": 12.5, "b": 30.5}),
            ("demo__roll_dice", {"sides": 6}),
            ("demo__get_server_info", {}),
        ]

        print("\n========== TOOL EXECUTION ==========")

        for tool_name, arguments in operations:
            result = await manager.call_tool(tool_name, arguments)

            print(f"\n{tool_name}")

            if result.is_error:
                raise RuntimeError(f"Tool execution failed: {tool_name}")

            if result.structured_content is not None:
                print(json.dumps(result.structured_content, indent=2))
            else:
                for item in result.content:
                    if hasattr(item, "text"):
                        print(item.text)

    print("\nMCP Client Manager execution completed.")


if __name__ == "__main__":
    asyncio.run(main())
