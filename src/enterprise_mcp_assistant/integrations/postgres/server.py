from datetime import date
from typing import Any

from mcp.server import MCPServer

from enterprise_mcp_assistant.integrations.postgres.repository import (
    PostgresSalesRepository,
)


def create_postgres_mcp_server(
    repository: PostgresSalesRepository | None = None,
) -> MCPServer:
    """Create an MCP server exposing read-only sales tools."""

    sales_repository = repository or PostgresSalesRepository()

    server = MCPServer(
        "Enterprise PostgreSQL MCP Server",
        instructions=(
            "Read-only access to enterprise sales and customer data. "
            "The end_date argument is exclusive for date-range tools."
        ),
    )

    @server.tool(title="List sales datasets")
    def list_sales_datasets() -> list[dict[str, str]]:
        """List the available sales and customer datasets."""
        return sales_repository.list_sales_datasets()

    @server.tool(title="Get sales summary")
    def get_sales_summary(
        start_date: date,
        end_date: date,
    ) -> dict[str, Any]:
        """Calculate sales metrics for a date range.

        start_date is inclusive and end_date is exclusive.
        Revenue includes completed transactions only.
        """
        return sales_repository.get_sales_summary(
            start_date,
            end_date,
        )

    @server.tool(title="Get sales by date range")
    def get_sales_by_date_range(
        start_date: date,
        end_date: date,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Retrieve sales transactions for a date range.

        start_date is inclusive and end_date is exclusive.
        The result is limited to at most 500 records.
        """
        return sales_repository.get_sales_by_date_range(
            start_date,
            end_date,
            limit,
        )

    @server.tool(title="Get sales by region")
    def get_sales_by_region(
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]]:
        """Calculate completed revenue and transaction counts by region.

        start_date is inclusive and end_date is exclusive.
        """
        return sales_repository.get_sales_by_region(
            start_date,
            end_date,
        )

    return server


mcp = create_postgres_mcp_server()


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8002,
    )
