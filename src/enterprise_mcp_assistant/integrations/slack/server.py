from typing import Any

from mcp.server import MCPServer

from enterprise_mcp_assistant.integrations.slack.repository import (
    SlackRepository,
)


def create_slack_mcp_server(
    repository: SlackRepository | None = None,
) -> MCPServer:
    """Create a read-only Slack MCP server."""

    slack_repository = repository or SlackRepository()

    server = MCPServer(
        "Enterprise Slack MCP Server",
        instructions=(
            "Read-only Slack integration. Lists public channels, "
            "retrieves accessible channel history, and searches "
            "recent messages within a specified channel. "
            "Message sending is not currently exposed."
        ),
    )

    @server.tool(title="List Slack channels")
    def list_channels() -> list[dict[str, Any]]:
        """List available public Slack channels."""
        return slack_repository.list_channels()

    @server.tool(title="Search Slack messages")
    def search_messages(
        query: str,
        channel_id: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Search recent messages within a specified channel."""
        return slack_repository.search_messages(
            query,
            channel_id,
            limit,
        )

    @server.tool(title="Get channel history")
    def get_channel_history(
        channel_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Retrieve recent messages from a specified channel."""
        return slack_repository.get_channel_history(
            channel_id,
            limit,
        )

    return server


mcp = create_slack_mcp_server()


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8005,
    )
