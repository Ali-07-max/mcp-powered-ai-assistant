import asyncio
import json

from enterprise_mcp_assistant.mcp.manager import MCPClientManager

SERVER_URL = "http://127.0.0.1:8005/mcp"


async def main() -> None:
    async with MCPClientManager({"slack": SERVER_URL}) as manager:
        print("CONNECTED:", manager.connected_servers)

        print("\n========== DISCOVERED TOOLS ==========")

        for tool in manager.list_tools():
            print(tool.qualified_name)

        result = await manager.call_tool(
            "slack__list_channels",
            {},
        )

        if result.is_error:
            raise RuntimeError("Unable to retrieve Slack channels.")

        payload = result.structured_content
        channels = payload.get("result", []) if set(payload) == {"result"} else payload

        print("\n========== CHANNELS ==========")
        print(json.dumps(channels, indent=2))

        joined_channels = [channel for channel in channels if channel["is_member"]]

        if not joined_channels:
            print("No joined public channels found.")
            return

        channel_id = joined_channels[0]["channel_id"]

        result = await manager.call_tool(
            "slack__get_channel_history",
            {
                "channel_id": channel_id,
                "limit": 20,
            },
        )

        if result.is_error:
            raise RuntimeError("Unable to retrieve channel history.")

        print("\n========== CHANNEL HISTORY ==========")
        print(json.dumps(result.structured_content, indent=2))

        result = await manager.call_tool(
            "slack__search_messages",
            {
                "query": "sales",
                "channel_id": channel_id,
                "limit": 10,
            },
        )

        if result.is_error:
            raise RuntimeError("Slack message search failed.")

        print("\n========== MESSAGE SEARCH ==========")
        print(json.dumps(result.structured_content, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
