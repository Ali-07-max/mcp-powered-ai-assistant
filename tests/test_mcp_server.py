import asyncio

from mcp import Client

from enterprise_mcp_assistant.integrations.demo_server import mcp


def test_mcp_tool_discovery() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.list_tools()

            tool_names = {tool.name for tool in result.tools}

            assert tool_names == {
                "add_numbers",
                "roll_dice",
                "get_server_info",
            }

    asyncio.run(run())


def test_add_numbers_tool() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "add_numbers",
                {"a": 12.5, "b": 30.5},
            )

            assert not result.is_error
            assert result.structured_content == {"result": 43.0}

    asyncio.run(run())


def test_roll_dice_tool() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "roll_dice",
                {"sides": 6},
            )

            assert not result.is_error

            dice_value = result.structured_content["result"]

            assert isinstance(dice_value, int)
            assert 1 <= dice_value <= 6

    asyncio.run(run())


def test_roll_dice_rejects_invalid_sides() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "roll_dice",
                {"sides": 1},
            )

            assert result.is_error

    asyncio.run(run())
