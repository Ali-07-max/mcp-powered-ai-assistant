from random import randint

from mcp.server import MCPServer

mcp = MCPServer(
    "Enterprise Demo MCP Server",
    instructions="Demonstration MCP server exposing basic utility tools.",
)


@mcp.tool(title="Add two numbers")
def add_numbers(a: float, b: float) -> float:
    """Add two numbers and return their sum."""
    return a + b


@mcp.tool(title="Roll a dice")
def roll_dice(sides: int = 6) -> int:
    """Roll a dice with the specified number of sides."""
    if sides < 2:
        raise ValueError("A dice must have at least two sides.")

    return randint(1, sides)


@mcp.tool(title="Get server information")
def get_server_info() -> str:
    """Return information about this MCP server."""
    return "Enterprise Demo MCP Server v0.1.0"


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8001,
    )
