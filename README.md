# Enterprise MCP-Powered AI Assistant

An AI-powered business intelligence assistant that connects multiple enterprise systems through the Model Context Protocol (MCP).

## Features

- Multi-provider LLM architecture using Gemini and OpenAI.
- Automatic fallback routing for rate limits, timeouts and provider availability failures.
- Five independent MCP servers.
- Controlled AI tool calling with explicit tool allowlisting.
- PostgreSQL read-only sales analytics.
- CRM customer and opportunity intelligence.
- Google Sheets integration.
- Slack channel history and message search.
- SQLite conversation persistence.
- React and TypeScript chat dashboard.
- Single-command application startup.

## Architecture

```text
React + TypeScript (5173)
          |
          v
     FastAPI (8000)
          |
    MCP Client Manager
          |
   +------+------+------+----------+
   |      |      |      |          |
 Demo  PostgreSQL CRM  Sheets     Slack
 8001    8002    8003  8004       8005
          |
   Tool-Calling Agent
          |
   Fallback LLM Router
       /       \
   Gemini     OpenAI
          |
   SQLite Database

















