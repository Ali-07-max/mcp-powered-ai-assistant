import asyncio

from mcp import Client

from enterprise_mcp_assistant.integrations.crm.server import mcp


def test_crm_tool_discovery() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.list_tools()

            assert {tool.name for tool in result.tools} == {
                "search_customers",
                "get_customer_details",
                "list_open_opportunities",
                "get_customer_interactions",
            }

    asyncio.run(run())


def test_search_customers() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "search_customers",
                {
                    "query": "retail",
                    "region": "North",
                },
            )

            assert not result.is_error

            customers = result.structured_content["result"]

            assert len(customers) == 1
            assert customers[0]["customer_name"] == "Aster Retail"

    asyncio.run(run())


def test_get_customer_details() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_customer_details",
                {"customer_id": 1},
            )

            assert not result.is_error
            assert result.structured_content["customer_name"] == "Aster Retail"

    asyncio.run(run())


def test_list_open_opportunities() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "list_open_opportunities",
                {},
            )

            assert not result.is_error

            opportunities = result.structured_content["result"]

            assert len(opportunities) == 3
            assert all(
                item["stage"] not in {"closed_won", "closed_lost"}
                for item in opportunities
            )

    asyncio.run(run())


def test_customer_interactions() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_customer_interactions",
                {"customer_id": 1},
            )

            assert not result.is_error

            interactions = result.structured_content["result"]

            assert len(interactions) == 2
            assert interactions[0]["date"] >= interactions[1]["date"]

    asyncio.run(run())


def test_unknown_customer_is_rejected() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_customer_details",
                {"customer_id": 999},
            )

            assert result.is_error

    asyncio.run(run())
