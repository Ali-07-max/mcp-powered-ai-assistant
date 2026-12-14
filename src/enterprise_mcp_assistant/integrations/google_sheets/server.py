from typing import Any

from mcp.server import MCPServer

from enterprise_mcp_assistant.integrations.google_sheets.repository import (
    GoogleSheetsRepository,
)


def create_google_sheets_mcp_server(
    repository: GoogleSheetsRepository | None = None,
) -> MCPServer:
    """Create a read-only Google Sheets MCP server."""

    sheets_repository = repository or GoogleSheetsRepository()

    server = MCPServer(
        "Enterprise Google Sheets MCP Server",
        instructions=(
            "Read-only access to explicitly allowlisted Google "
            "spreadsheets. Spreadsheet IDs are restricted by "
            "application configuration. Only bounded cell ranges "
            "can be read."
        ),
    )

    @server.tool(title="List configured spreadsheets")
    def list_spreadsheets() -> list[dict[str, str]]:
        """List spreadsheet IDs explicitly authorized by configuration."""
        return sheets_repository.list_spreadsheets()

    @server.tool(title="Get spreadsheet metadata")
    def get_spreadsheet_metadata(
        spreadsheet_id: str,
    ) -> dict[str, Any]:
        """Retrieve metadata and worksheet information."""
        return sheets_repository.get_spreadsheet_metadata(spreadsheet_id)

    @server.tool(title="Read spreadsheet range")
    def read_sheet_range(
        spreadsheet_id: str,
        range_name: str,
    ) -> dict[str, Any]:
        """Read values from a bounded A1 cell range."""
        return sheets_repository.read_sheet_range(
            spreadsheet_id,
            range_name,
        )

    return server


mcp = create_google_sheets_mcp_server()


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8004,
    )
