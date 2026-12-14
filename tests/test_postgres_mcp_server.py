import asyncio
import os

import pytest
from mcp import Client

from enterprise_mcp_assistant.integrations.postgres.server import mcp

RUN_POSTGRES_TESTS = os.getenv("RUN_POSTGRES_INTEGRATION_TESTS") == "1"


def test_postgres_mcp_tool_discovery() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.list_tools()

            discovered = {tool.name for tool in result.tools}

            assert discovered == {
                "list_sales_datasets",
                "get_sales_summary",
                "get_sales_by_date_range",
                "get_sales_by_region",
            }

            summary_tool = next(
                tool for tool in result.tools if tool.name == "get_sales_summary"
            )

            assert summary_tool.input_schema["required"] == [
                "start_date",
                "end_date",
            ]

    asyncio.run(run())


@pytest.mark.skipif(
    not RUN_POSTGRES_TESTS,
    reason="PostgreSQL integration tests are not enabled.",
)
def test_mcp_sales_summary() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_sales_summary",
                {
                    "start_date": "2026-11-01",
                    "end_date": "2026-12-01",
                },
            )

            assert not result.is_error
            assert result.structured_content == {
                "start_date": "2026-11-01",
                "end_date_exclusive": "2026-12-01",
                "total_transactions": 6,
                "completed_transactions": 5,
                "completed_revenue": "54550.00",
                "pending_transactions": 1,
                "cancelled_transactions": 0,
            }

    asyncio.run(run())


@pytest.mark.skipif(
    not RUN_POSTGRES_TESTS,
    reason="PostgreSQL integration tests are not enabled.",
)
def test_mcp_datasets() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "list_sales_datasets",
                {},
            )

            assert not result.is_error

            datasets = result.structured_content["result"]

            assert {item["name"] for item in datasets} == {
                "customers",
                "sales",
            }

    asyncio.run(run())


@pytest.mark.skipif(
    not RUN_POSTGRES_TESTS,
    reason="PostgreSQL integration tests are not enabled.",
)
def test_mcp_sales_by_region() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_sales_by_region",
                {
                    "start_date": "2026-11-01",
                    "end_date": "2026-12-01",
                },
            )

            assert not result.is_error

            regions = result.structured_content["result"]

            revenue_by_region = {
                item["region"]: item["completed_revenue"] for item in regions
            }

            assert revenue_by_region == {
                "East": "15750.00",
                "North": "18700.00",
                "South": "8900.00",
                "West": "11200.00",
            }

    asyncio.run(run())
