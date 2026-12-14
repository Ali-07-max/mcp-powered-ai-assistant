import asyncio

import pytest
from mcp.server import MCPServer

from enterprise_mcp_assistant.integrations.demo_server import mcp
from enterprise_mcp_assistant.mcp.manager import MCPClientManager


def create_secondary_server() -> MCPServer:
    """Create another independent in-memory MCP server."""
    secondary = MCPServer("Secondary Utility Server")

    @secondary.tool()
    def multiply_numbers(a: int, b: int) -> int:
        """Multiply two numbers."""
        return a * b

    return secondary


def test_manager_discovers_multiple_servers() -> None:
    async def run() -> None:
        secondary = create_secondary_server()

        async with MCPClientManager(
            {
                "demo": mcp,
                "secondary": secondary,
            }
        ) as manager:
            assert manager.is_connected
            assert set(manager.connected_servers) == {
                "demo",
                "secondary",
            }

            discovered = manager.list_tools()
            names = {tool.qualified_name for tool in discovered}

            assert names == {
                "demo__add_numbers",
                "demo__roll_dice",
                "demo__get_server_info",
                "secondary__multiply_numbers",
            }

    asyncio.run(run())


def test_manager_routes_tools_to_correct_servers() -> None:
    async def run() -> None:
        secondary = create_secondary_server()

        async with MCPClientManager(
            {
                "demo": mcp,
                "secondary": secondary,
            }
        ) as manager:
            addition = await manager.call_tool(
                "demo__add_numbers",
                {"a": 10, "b": 20},
            )

            multiplication = await manager.call_tool(
                "secondary__multiply_numbers",
                {"a": 6, "b": 7},
            )

            assert not addition.is_error
            assert not multiplication.is_error

            assert addition.structured_content == {"result": 30.0}
            assert multiplication.structured_content == {"result": 42}

    asyncio.run(run())


def test_manager_rejects_unknown_tools() -> None:
    async def run() -> None:
        async with MCPClientManager({"demo": mcp}) as manager:
            with pytest.raises(KeyError):
                await manager.call_tool(
                    "demo__unknown_tool",
                    {},
                )

    asyncio.run(run())


def test_manager_requires_active_connection() -> None:
    async def run() -> None:
        manager = MCPClientManager({"demo": mcp})

        with pytest.raises(RuntimeError):
            manager.list_tools()

        with pytest.raises(RuntimeError):
            await manager.call_tool("demo__add_numbers", {})

    asyncio.run(run())


def test_manager_rejects_invalid_server_names() -> None:
    with pytest.raises(ValueError):
        MCPClientManager({"invalid server name": "http://localhost:8001/mcp"})
