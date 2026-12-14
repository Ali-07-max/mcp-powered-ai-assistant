import asyncio
import json
from typing import Any

from enterprise_mcp_assistant.mcp.manager import MCPClientManager

SERVERS = {
    "demo": "http://127.0.0.1:8001/mcp",
    "postgres": "http://127.0.0.1:8002/mcp",
    "crm": "http://127.0.0.1:8003/mcp",
    "google_sheets": "http://127.0.0.1:8004/mcp",
    "slack": "http://127.0.0.1:8005/mcp",
}


def unwrap(result: Any) -> Any:
    if result.is_error:
        messages = [item.text for item in result.content if hasattr(item, "text")]
        raise RuntimeError("\n".join(messages) or "MCP tool failed")

    payload = result.structured_content

    if isinstance(payload, dict) and set(payload) == {"result"}:
        return payload["result"]

    return payload


async def execute(manager, name, arguments):
    result = await manager.call_tool(name, arguments)
    payload = unwrap(result)

    print(f"\n========== {name} ==========")
    print(json.dumps(payload, indent=2, default=str))

    return payload


async def main():
    async with MCPClientManager(SERVERS) as manager:
        tools = manager.list_tools()

        print("CONNECTED SERVERS:", manager.connected_servers)
        print("TOTAL DISCOVERED TOOLS:", len(tools))

        for tool in tools:
            print("-", tool.qualified_name)

        # PostgreSQL
        await execute(
            manager,
            "postgres__get_sales_summary",
            {
                "start_date": "2026-11-01",
                "end_date": "2026-12-01",
            },
        )

        # CRM
        customers = await execute(
            manager,
            "crm__search_customers",
            {"query": "Aster Retail"},
        )

        if customers:
            customer_id = customers[0]["customer_id"]

            await execute(
                manager,
                "crm__get_customer_interactions",
                {"customer_id": customer_id},
            )

        # Google Sheets
        spreadsheets = await execute(
            manager,
            "google_sheets__list_spreadsheets",
            {},
        )

        if spreadsheets:
            spreadsheet_id = spreadsheets[0]["spreadsheet_id"]

            metadata = await execute(
                manager,
                "google_sheets__get_spreadsheet_metadata",
                {"spreadsheet_id": spreadsheet_id},
            )

            if metadata["sheets"]:
                sheet = metadata["sheets"][0]["title"]
                sheet = sheet.replace("'", "''")

                await execute(
                    manager,
                    "google_sheets__read_sheet_range",
                    {
                        "spreadsheet_id": spreadsheet_id,
                        "range_name": f"'{sheet}'!A1:J20",
                    },
                )

        # Slack
        channels = await execute(
            manager,
            "slack__list_channels",
            {},
        )

        test_channel = next(
            (
                channel
                for channel in channels
                if channel["name"] == "mcp-test" and channel["is_member"]
            ),
            None,
        )

        if test_channel:
            channel_id = test_channel["channel_id"]

            await execute(
                manager,
                "slack__get_channel_history",
                {"channel_id": channel_id, "limit": 20},
            )

            await execute(
                manager,
                "slack__search_messages",
                {
                    "query": "MCP-SLACK-TEST",
                    "channel_id": channel_id,
                    "limit": 10,
                },
            )

    print("\nAll enterprise integrations completed successfully.")


if __name__ == "__main__":
    asyncio.run(main())
