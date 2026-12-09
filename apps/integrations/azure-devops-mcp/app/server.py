from fastmcp import FastMCP

from app.tools.project_tools import list_projects

mcp = FastMCP("azure-devops-work-items")


@mcp.tool()
async def azure_list_projects() -> dict:
    """List projects in the configured Azure DevOps organization."""
    return await list_projects()


@mcp.tool()
def server_status() -> dict[str, str]:
    """Return Azure DevOps MCP server status."""
    return {
        "status": "ready",
        "message": "Azure DevOps MCP server is running.",
    }


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8002)
