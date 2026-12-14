from __future__ import annotations

import re
from contextlib import AsyncExitStack
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Self

from mcp import Client
from mcp.server import MCPServer
from mcp.types import CallToolResult

ServerTarget = str | MCPServer


@dataclass(frozen=True, slots=True)
class DiscoveredTool:
    """Application-level representation of an MCP tool."""

    qualified_name: str
    server_name: str
    name: str
    title: str | None
    description: str | None
    input_schema: dict[str, Any]


class MCPClientManager:
    """Manage connections and tool execution across MCP servers."""

    def __init__(self, servers: dict[str, ServerTarget]) -> None:
        if not servers:
            raise ValueError("At least one MCP server must be configured.")

        for name in servers:
            if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", name):
                raise ValueError(f"Invalid MCP server name: {name!r}")

        self._servers = dict(servers)
        self._stack: AsyncExitStack | None = None
        self._clients: dict[str, Client] = {}
        self._registry: dict[str, DiscoveredTool] = {}

    @property
    def is_connected(self) -> bool:
        """Indicate whether the manager is active."""
        return self._stack is not None

    @property
    def connected_servers(self) -> tuple[str, ...]:
        """Return names of currently connected servers."""
        return tuple(self._clients)

    async def __aenter__(self) -> Self:
        """Connect to every configured MCP server."""
        if self._stack is not None:
            raise RuntimeError("MCPClientManager is already active.")

        stack = AsyncExitStack()
        await stack.__aenter__()
        self._stack = stack

        try:
            for server_name, target in self._servers.items():
                client = await stack.enter_async_context(Client(target))
                self._clients[server_name] = client

            await self.refresh_tools()

        except BaseException as exc:
            await stack.__aexit__(type(exc), exc, exc.__traceback__)
            self._stack = None
            self._clients.clear()
            self._registry.clear()
            raise

        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        """Close all server connections."""
        if self._stack is None:
            return False

        stack = self._stack

        try:
            return await stack.__aexit__(exc_type, exc_value, traceback)
        finally:
            self._stack = None
            self._clients.clear()
            self._registry.clear()

    def _require_connected(self) -> None:
        if self._stack is None:
            raise RuntimeError(
                "MCPClientManager must be used inside an async with block."
            )

    async def refresh_tools(self) -> list[DiscoveredTool]:
        """Discover tools from every connected server, including all pages."""
        self._require_connected()

        updated_registry: dict[str, DiscoveredTool] = {}

        for server_name, client in self._clients.items():
            cursor: str | None = None

            while True:
                page = await client.list_tools(cursor=cursor)

                for tool in page.tools:
                    qualified_name = f"{server_name}__{tool.name}"

                    if qualified_name in updated_registry:
                        raise ValueError(
                            f"Duplicate qualified tool name: {qualified_name}"
                        )

                    updated_registry[qualified_name] = DiscoveredTool(
                        qualified_name=qualified_name,
                        server_name=server_name,
                        name=tool.name,
                        title=tool.title,
                        description=tool.description,
                        input_schema=tool.input_schema,
                    )

                if page.next_cursor is None:
                    break

                cursor = page.next_cursor

        # Replace the registry only after successful discovery.
        self._registry = updated_registry

        return self.list_tools()

    def list_tools(self) -> list[DiscoveredTool]:
        """Return all currently discovered tools."""
        self._require_connected()

        return [self._registry[name] for name in sorted(self._registry)]

    def tool_definitions(self) -> list[dict[str, Any]]:
        """Return provider-neutral tool definitions."""
        return [
            {
                "name": tool.qualified_name,
                "description": tool.description or "",
                "input_schema": tool.input_schema,
            }
            for tool in self.list_tools()
        ]

    async def call_tool(
        self,
        qualified_name: str,
        arguments: dict[str, Any],
    ) -> CallToolResult:
        """Execute a discovered tool on its owning MCP server."""
        self._require_connected()

        tool = self._registry.get(qualified_name)

        if tool is None:
            raise KeyError(f"Tool is not registered: {qualified_name}")

        client = self._clients[tool.server_name]

        return await client.call_tool(
            tool.name,
            arguments,
        )
