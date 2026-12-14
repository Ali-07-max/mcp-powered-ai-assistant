from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from enterprise_mcp_assistant.core.config import Settings, get_settings
from enterprise_mcp_assistant.llm.agent import MCPToolCallingAgent
from enterprise_mcp_assistant.llm.base import ModelProvider
from enterprise_mcp_assistant.llm.errors import ProviderError
from enterprise_mcp_assistant.llm.provider_factory import create_model_provider
from enterprise_mcp_assistant.mcp.manager import MCPClientManager
from enterprise_mcp_assistant.persistence.database import Database

APPROVED_TOOLS = {
    "demo__add_numbers",
    "demo__roll_dice",
    "demo__get_server_info",
    "postgres__list_sales_datasets",
    "postgres__get_sales_summary",
    "postgres__get_sales_by_date_range",
    "postgres__get_sales_by_region",
    "crm__search_customers",
    "crm__get_customer_details",
    "crm__list_open_opportunities",
    "crm__get_customer_interactions",
    "google_sheets__list_spreadsheets",
    "google_sheets__get_spreadsheet_metadata",
    "google_sheets__read_sheet_range",
    "slack__list_channels",
    "slack__search_messages",
    "slack__get_channel_history",
}


MCP_SERVERS = {
    "demo": "http://127.0.0.1:8001/mcp",
    "postgres": "http://127.0.0.1:8002/mcp",
    "crm": "http://127.0.0.1:8003/mcp",
    "google_sheets": "http://127.0.0.1:8004/mcp",
    "slack": "http://127.0.0.1:8005/mcp",
}


SYSTEM_INSTRUCTION = """
You are an enterprise business intelligence assistant.

You can use approved MCP tools to retrieve information from sales,
CRM, Google Sheets, Slack, and demonstration systems.

Rules:
- Use tools when current business data is required.
- Never invent figures, customers, transactions, or messages.
- Distinguish completed, pending, and cancelled transactions.
- Respect exclusive end dates when querying date ranges.
- Explain which sources and tools support your findings.
- Never claim that a write or external action was performed.
- All currently exposed business integrations are read-only.
- Present financial figures clearly and include the reporting period.
"""


class ChatRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=10_000)
    conversation_id: str | None = None


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    mcp_manager: MCPClientManager | None = None,
    provider: ModelProvider | None = None,
    connect_integrations: bool = True,
) -> FastAPI:
    """Create the FastAPI application and manage its runtime resources."""
    app_settings = settings or get_settings()
    app_database = database or Database(app_settings.database_path)
    manager = mcp_manager or (
        MCPClientManager(MCP_SERVERS) if connect_integrations else None
    )
    model_provider = provider or create_model_provider(app_settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        app_database.initialize()
        application.state.database = app_database
        application.state.mcp_manager = manager
        application.state.provider = model_provider

        if connect_integrations and manager is not None:
            await manager.__aenter__()

        try:
            yield
        finally:
            if connect_integrations and manager is not None and manager.is_connected:
                await manager.__aexit__(None, None, None)

    application = FastAPI(
        title=app_settings.app_name,
        description="An enterprise AI assistant powered by MCP integrations.",
        version=app_settings.app_version,
        debug=app_settings.debug,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        return {"status": "healthy"}

    @application.get("/api/status", tags=["Application"])
    async def application_status(request: Request) -> dict[str, Any]:
        active_manager = request.app.state.mcp_manager
        active_provider = request.app.state.provider

        return {
            "status": "healthy",
            "mcp_connected": (
                active_manager.is_connected if active_manager is not None else False
            ),
            "connected_servers": (
                list(active_manager.connected_servers)
                if active_manager is not None
                else []
            ),
            "provider_configured": active_provider is not None,
            "available_providers": (
                list(active_provider.provider_names)
                if hasattr(active_provider, "provider_names")
                else ([active_provider.name] if active_provider is not None else [])
            ),
        }

    @application.get("/api/tools", tags=["MCP"])
    async def list_tools(request: Request) -> list[dict[str, Any]]:
        active_manager = request.app.state.mcp_manager

        if active_manager is None or not active_manager.is_connected:
            raise HTTPException(
                status_code=503,
                detail="MCP integrations are not connected.",
            )

        return [
            {
                "name": tool.qualified_name,
                "server": tool.server_name,
                "description": tool.description or "",
                "input_schema": tool.input_schema,
            }
            for tool in active_manager.list_tools()
        ]

    @application.get("/api/conversations", tags=["Conversations"])
    async def list_conversations(
        request: Request,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        try:
            return request.app.state.database.list_conversations(limit)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/api/conversations", tags=["Conversations"])
    async def create_conversation(request: Request) -> dict[str, str]:
        database = request.app.state.database
        conversation_id = database.create_conversation()

        return {"conversation_id": conversation_id}

    @application.get(
        "/api/conversations/{conversation_id}",
        tags=["Conversations"],
    )
    async def get_conversation(
        conversation_id: str,
        request: Request,
    ) -> dict[str, Any]:
        conversation = request.app.state.database.get_conversation(conversation_id)

        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")

        return conversation

    @application.post("/api/chat", tags=["Chat"])
    async def chat(payload: ChatRequest, request: Request) -> dict[str, Any]:
        prompt = payload.prompt.strip()

        if not prompt:
            raise HTTPException(status_code=422, detail="Prompt cannot be empty.")

        database = request.app.state.database
        manager = request.app.state.mcp_manager
        model_provider = request.app.state.provider

        if model_provider is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "No LLM provider is configured. Add OPENAI_API_KEY "
                    "or GEMINI_API_KEY to your .env file."
                ),
            )

        if manager is None or not manager.is_connected:
            raise HTTPException(
                status_code=503,
                detail="MCP integrations are not connected.",
            )

        if payload.conversation_id is None:
            conversation_id = database.create_conversation(title=prompt[:80])
            previous_messages: list[dict[str, Any]] = []
        else:
            conversation_id = payload.conversation_id
            conversation = database.get_conversation(conversation_id)

            if conversation is None:
                raise HTTPException(
                    status_code=404,
                    detail="Conversation not found.",
                )

            previous_messages = conversation["messages"][-12:]

        history = "\n".join(
            f"{message['role'].capitalize()}: {message['content']}"
            for message in previous_messages
            if message["role"] in ("user", "assistant")
        )

        agent_prompt = (
            f"Previous conversation:\n{history}\n\nCurrent user message: {prompt}"
            if history
            else prompt
        )

        database.add_message(conversation_id, "user", prompt)

        discovered_names = {tool.qualified_name for tool in manager.list_tools()}
        allowed_tools = APPROVED_TOOLS.intersection(discovered_names)

        if not allowed_tools:
            raise HTTPException(
                status_code=503,
                detail="No approved MCP tools were discovered.",
            )

        agent = MCPToolCallingAgent(
            provider=model_provider,
            mcp_manager=manager,
            allowed_tools=allowed_tools,
            max_tool_rounds=5,
            system_instruction=SYSTEM_INSTRUCTION,
        )

        try:
            result = await agent.run(agent_prompt)
        except ProviderError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"LLM provider '{exc.provider}' failed.",
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail="Assistant execution failed. Check the server logs.",
            ) from exc

        answer = result.final_turn.text or (
            "The model completed without returning a text response."
        )

        database.add_message(conversation_id, "assistant", answer)

        return {
            "conversation_id": conversation_id,
            "response": answer,
            "provider": result.final_turn.provider,
            "tool_rounds": result.tool_rounds,
            "executed_tools": list(result.executed_tools),
        }

    return application


app = create_app()
