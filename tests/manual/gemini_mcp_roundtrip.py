import asyncio

from enterprise_mcp_assistant.llm.agent import MCPToolCallingAgent
from enterprise_mcp_assistant.llm.providers.gemini import GeminiProvider
from enterprise_mcp_assistant.mcp.manager import MCPClientManager

SERVERS = {
    "demo": "http://127.0.0.1:8001/mcp",
    "postgres": "http://127.0.0.1:8002/mcp",
    "crm": "http://127.0.0.1:8003/mcp",
    "google_sheets": "http://127.0.0.1:8004/mcp",
    "slack": "http://127.0.0.1:8005/mcp",
}

ALLOWED_TOOLS = {
    "postgres__get_sales_summary",
}

SYSTEM_INSTRUCTION = """
You are an enterprise sales analysis assistant.

You must use the available PostgreSQL tool to retrieve the November 2026
sales summary before answering.

Do not invent or assume business metrics.
Use only the data returned by the tool.
Distinguish realized revenue from pending transactions.
After receiving the result, provide a concise business analysis.
"""


async def main() -> None:
    async with MCPClientManager(SERVERS) as manager:
        print("Connected servers:", manager.connected_servers)

        agent = MCPToolCallingAgent(
            provider=GeminiProvider(),
            mcp_manager=manager,
            allowed_tools=ALLOWED_TOOLS,
            max_tool_rounds=3,
            system_instruction=SYSTEM_INSTRUCTION,
        )

        result = await agent.run(
            "Analyze sales performance for November 2026. "
            "Retrieve the actual sales summary before answering."
        )

        print("\n========== FINAL RESPONSE ==========")
        print(result.final_turn.text or "(No text response returned)")

        print("\n========== EXECUTION METADATA ==========")
        print("Provider:", result.final_turn.provider)
        print("Tool rounds:", result.tool_rounds)
        print("Executed tools:", result.executed_tools)


if __name__ == "__main__":
    asyncio.run(main())
