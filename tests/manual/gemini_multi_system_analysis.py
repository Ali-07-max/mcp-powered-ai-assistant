import asyncio

from enterprise_mcp_assistant.llm.agent import (
    AgentExecutionError,
    MCPToolCallingAgent,
)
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
    # PostgreSQL
    "postgres__get_sales_summary",
    "postgres__get_sales_by_region",
    "postgres__get_sales_by_date_range",
    "postgres__list_sales_datasets",
    # CRM
    "crm__search_customers",
    "crm__get_customer_details",
    "crm__get_customer_interactions",
    "crm__list_open_opportunities",
    # Google Sheets
    "google_sheets__list_spreadsheets",
    "google_sheets__get_spreadsheet_metadata",
    "google_sheets__read_sheet_range",
    # Slack
    "slack__list_channels",
    "slack__get_channel_history",
    "slack__search_messages",
}


SYSTEM_INSTRUCTION = """
You are an enterprise sales intelligence analyst.

Your objective is to produce a reliable November 2026 sales
intelligence report using PostgreSQL, CRM, Google Sheets and Slack.

INVESTIGATION PLAN

1. POSTGRESQL
   - Retrieve the November sales summary.
   - Retrieve sales performance by region.
   - Retrieve individual November transactions only if needed.
   - Date range: 2026-11-01 inclusive to 2026-12-01 exclusive.
   - Do not retrieve the same dataset repeatedly.

2. CRM
   - Retrieve open sales opportunities once.
   - Use customer IDs actually returned by CRM results.
   - Never guess, invent, increment or enumerate customer IDs.
   - Inspect details and interactions for at most THREE relevant
     customers.
   - Prioritize customers connected to November transactions
     or significant open opportunities.
   - Do not investigate unrelated customers.

3. GOOGLE SHEETS
   - List available spreadsheets once.
   - Identify the relevant authorized spreadsheet.
   - Retrieve its metadata and reporting data.
   - Do not repeatedly read the same spreadsheet or range.

4. SLACK
   - List channels once.
   - Investigate only channels relevant to sales reporting.
   - Search for November sales discussions.
   - Do not repeatedly retrieve channel history.
   - If channel access fails, report the limitation and continue.

STRICT EXECUTION RULES

- Maximum SIX tool-calling rounds.
- Prefer multiple independent tool calls in the same round.
- Never repeat a successful tool call with identical arguments.
- Never invent identifiers or tool arguments.
- If a tool returns an error, do not repeatedly retry it.
- Do not investigate every customer or every available channel.
- Once sufficient evidence has been collected, stop calling tools
  and produce the report.
- Missing information must be reported honestly.
- Do not claim a source was investigated unless its data was
  successfully retrieved.
- All tools are read-only. Never attempt write operations.

REPORT STRUCTURE

1. Executive Summary
2. November Sales Performance
3. Regional Performance
4. CRM Pipeline and Customer Insights
5. Google Sheets Reconciliation
6. Slack Business Intelligence
7. Discrepancies and Data Limitations
8. Recommendations

DATA INTEGRITY

- Distinguish completed revenue from pending transactions.
- Do not include pending revenue in realized revenue.
- Distinguish verified facts from interpretations.
- Attribute findings to their source systems.
- Never fabricate missing values, customer information or
  business discussions.
- Clearly explain any unavailable source data.
"""


async def main() -> None:
    async with MCPClientManager(SERVERS) as manager:
        print("Connected servers:", manager.connected_servers)

        agent = MCPToolCallingAgent(
            provider=GeminiProvider(),
            mcp_manager=manager,
            allowed_tools=ALLOWED_TOOLS,
            max_tool_rounds=6,
            system_instruction=SYSTEM_INSTRUCTION,
        )

        try:
            result = await agent.run(
                "Prepare a comprehensive November 2026 sales "
                "intelligence report. Investigate PostgreSQL, CRM, "
                "Google Sheets and Slack. Cross-check the figures "
                "and explain the important business findings."
            )
        except AgentExecutionError as exc:
            print("\n========== AGENT EXECUTION FAILED ==========")
            print("Error:", exc)
            print("Completed rounds:", exc.tool_rounds)

            print("\n========== TOOLS EXECUTED ==========")
            for record in exc.execution_records:
                print(record)

            return

        print("\n========== MULTI-SYSTEM REPORT ==========")
        print(result.final_turn.text or "(No text response returned)")

        print("\n========== EXECUTION METADATA ==========")
        print("Provider:", result.final_turn.provider)
        print("Tool rounds:", result.tool_rounds)
        print("Number of tool executions:", len(result.executed_tools))

        for tool in result.executed_tools:
            print(" -", tool)


if __name__ == "__main__":
    asyncio.run(main())
