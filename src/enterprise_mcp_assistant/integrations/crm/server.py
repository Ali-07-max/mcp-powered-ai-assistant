from typing import Any

from mcp.server import MCPServer

from enterprise_mcp_assistant.integrations.crm.repository import (
    CRMRepository,
)


def create_crm_mcp_server(
    repository: CRMRepository | None = None,
) -> MCPServer:
    """Create the vendor-neutral CRM MCP server."""

    crm_repository = repository or CRMRepository()

    server = MCPServer(
        "Enterprise CRM MCP Server",
        instructions=(
            "Vendor-neutral CRM demonstration server. "
            "Provides read-only access to customer records, "
            "opportunities and interaction history."
        ),
    )

    @server.tool(title="Search customers")
    def search_customers(
        query: str,
        region: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Search customers by name, industry, contact or account owner."""
        return crm_repository.search_customers(
            query,
            region,
            limit,
        )

    @server.tool(title="Get customer details")
    def get_customer_details(
        customer_id: int,
    ) -> dict[str, Any]:
        """Retrieve a customer's complete CRM profile by customer ID."""
        return crm_repository.get_customer_details(customer_id)

    @server.tool(title="List open opportunities")
    def list_open_opportunities(
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Retrieve active sales opportunities, excluding closed deals."""
        return crm_repository.list_open_opportunities(limit)

    @server.tool(title="Get customer interactions")
    def get_customer_interactions(
        customer_id: int,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Retrieve the interaction history for a customer."""
        return crm_repository.get_customer_interactions(
            customer_id,
            limit,
        )

    return server


mcp = create_crm_mcp_server()


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8003,
    )
