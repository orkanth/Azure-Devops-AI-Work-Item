from fastmcp import FastMCP

from app.tools.project_tools import (
    get_current_user,
    get_project,
    list_projects,
)
from app.tools.user_tools import search_users
from app.tools.issue_tools import (
    add_comment,
    bulk_delete_issues,
    delete_issue,
    get_bulk_operation_status,
    get_comments,
    search_issues,
    get_issue,
    create_issue,
    update_issue,
    get_project_issue_types,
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


@mcp.tool()
async def jira_list_projects() -> dict:
    """List Jira projects accessible to the authenticated user."""
    return await list_projects()


@mcp.tool()
async def jira_search_issues(
    jql: str,
    max_results: int = 20,
    next_page_token: str | None = None,
) -> dict:
    """Search Jira issues using JQL."""
    return await search_issues(
        jql,
        max_results,
        next_page_token,
    )


@mcp.tool()
async def jira_get_issue(issue_key: str) -> dict:
    """Retrieve a Jira issue by its key."""
    return await get_issue(issue_key)


@mcp.tool()
async def jira_create_issue(
    project_key: str,
    summary: str,
    issue_type: str = "Task",
    description: str | None = None,
    parent_key: str | None = None,
) -> dict:
    """Create a Jira issue."""
    return await create_issue(
        project_key=project_key,
        summary=summary,
        issue_type=issue_type,
        description=description,
        parent_key=parent_key,
    )


@mcp.tool()
async def jira_update_issue(
    issue_key: str,
    summary: str | None = None,
    description: str | None = None,
    priority: str | None = None,
    assignee_account_id: str | None = None,
    labels: list[str] | None = None,
    status: str | None = None,
) -> dict:
    """Update an existing Jira issue."""
    return await update_issue(
        issue_key=issue_key,
        summary=summary,
        description=description,
        priority=priority,
        assignee_account_id=assignee_account_id,
        labels=labels,
        status=status,
    )


@mcp.tool()
async def jira_bulk_delete_issues(
    issue_keys: list[str],
    confirm: bool = False,
    send_notification: bool = False,
) -> dict:
    """Permanently delete multiple Jira issues by explicit issue keys.

    Requires confirm=True because deletion is irreversible.
    """
    return await bulk_delete_issues(
        issue_keys=issue_keys,
        confirm=confirm,
        send_notification=send_notification,
    )


@mcp.tool()
async def jira_get_bulk_operation_status(task_id: str) -> dict:
    """Check the status of a Jira bulk operation."""
    return await get_bulk_operation_status(task_id)


@mcp.tool()
async def jira_delete_issue(
    issue_key: str,
    confirm: bool = False,
) -> dict:
    """Permanently delete a single Jira issue."""
    return await delete_issue(
        issue_key=issue_key,
        confirm=confirm,
    )


@mcp.tool()
async def jira_add_comment(
    issue_key: str,
    comment: str,
) -> dict:
    """Add a comment to a Jira issue."""
    return await add_comment(
        issue_key=issue_key,
        comment=comment,
    )


@mcp.tool()
async def jira_get_comments(
    issue_key: str,
    start_at: int = 0,
    max_results: int = 50,
) -> dict:
    """Retrieve comments from a Jira issue."""
    return await get_comments(
        issue_key=issue_key,
        start_at=start_at,
        max_results=max_results,
    )


@mcp.tool()
async def jira_get_issue_types(project_key: str) -> dict:
    """Get issue types available in a Jira project."""
    return await get_project_issue_types(project_key)


@mcp.tool()
async def jira_search_users(
    query: str,
    max_results: int = 50,
) -> dict:
    """Search Jira users by display name or email."""
    return await search_users(
        query=query,
        max_results=max_results,
    )


if __name__ == "__main__":
    mcp.run(
        transport="http",
        host="127.0.0.1",
        port=8001,
    )
