import asyncio
import json

from enterprise_mcp_assistant.mcp.manager import MCPClientManager

SERVER_URL = "http://127.0.0.1:8004/mcp"


def extract_result(result):
    if result.is_error:
        messages = [item.text for item in result.content if hasattr(item, "text")]
        raise RuntimeError("\n".join(messages) or "MCP tool failed")

    payload = result.structured_content

    if isinstance(payload, dict) and set(payload) == {"result"}:
        return payload["result"]

    return payload


async def main() -> None:
    async with MCPClientManager({"google_sheets": SERVER_URL}) as manager:
        print("CONNECTED:", manager.connected_servers)

        print("\n========== DISCOVERED TOOLS ==========")

        for tool in manager.list_tools():
            print(f"{tool.qualified_name}: {tool.description}")

        print("\n========== CONFIGURED SPREADSHEETS ==========")

        result = await manager.call_tool(
            "google_sheets__list_spreadsheets",
            {},
        )

        spreadsheets = extract_result(result)
        print(json.dumps(spreadsheets, indent=2))

        for spreadsheet in spreadsheets:
            spreadsheet_id = spreadsheet["spreadsheet_id"]

            print("\n========== SPREADSHEET METADATA ==========")

            result = await manager.call_tool(
                "google_sheets__get_spreadsheet_metadata",
                {"spreadsheet_id": spreadsheet_id},
            )

            metadata = extract_result(result)
            print(json.dumps(metadata, indent=2))

            sheets = metadata.get("sheets", [])

            if not sheets:
                print("No worksheets found.")
                continue

            sheet_title = sheets[0]["title"]
            safe_title = sheet_title.replace("'", "''")
            range_name = f"'{safe_title}'!A1:J20"

            print(f"\n========== READING {range_name} ==========")

            result = await manager.call_tool(
                "google_sheets__read_sheet_range",
                {
                    "spreadsheet_id": spreadsheet_id,
                    "range_name": range_name,
                },
            )

            print(json.dumps(extract_result(result), indent=2))

    print("\nGoogle Sheets integration completed.")


if __name__ == "__main__":
    asyncio.run(main())
