from fastmcp import FastMCP

from app.tools.project_tools import (
    get_current_user,
    get_project,
)

mcp = FastMCP("jira-work-items")


@mcp.tool()
async def jira_get_current_user() -> dict:
    """Get the currently authenticated Jira user."""
    return await get_current_user()


@mcp.tool()
async def jira_get_project(project_key: str | None = None) -> dict:
    """Get Jira project details by project key."""
    return await get_project(project_key)
