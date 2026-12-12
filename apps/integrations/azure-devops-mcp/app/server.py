from fastmcp import FastMCP

from app.tools.project_tools import (
    list_projects,
    list_teams,
    list_iterations,
    get_work_item_types,
)
from app.tools.work_item_tools import (
    search_work_items as search_azure_work_items,
    create_work_item as create_azure_work_item,
    get_work_item as get_azure_work_item,
    update_work_item as update_azure_work_item,
    delete_work_item as delete_azure_work_item,
    bulk_delete_work_items as bulk_delete_azure_work_items,
    get_work_item_states as get_azure_work_item_states,
    find_work_items_by_title as find_azure_work_items_by_title,
    find_work_item_ids_by_tag as find_azure_work_item_ids_by_tag,
    get_work_item_counts as get_azure_work_item_counts,
)
from app.tools.user_tools import (
    list_users as list_azure_users,
    search_users as search_azure_users,
    resolve_user as resolve_azure_user,
)

mcp = FastMCP("azure-devops-work-items")


@mcp.tool()
async def azure_list_projects() -> dict:
    """List projects in the configured Azure DevOps organization."""
    return await list_projects()


@mcp.tool()
async def azure_list_teams(project_id: str | None = None) -> dict:
    """List teams in the configured Azure DevOps project."""
    return await list_teams(project_id)


@mcp.tool()
async def azure_list_iterations() -> dict:
    """List iteration paths for the configured Azure DevOps project."""
    return await list_iterations()


@mcp.tool()
async def azure_get_work_item_types() -> dict:
    """Get work item types configured in the Azure DevOps project."""
    return await get_work_item_types()


@mcp.tool()
async def azure_search_work_items(
    work_item_type: str | None = None,
    state: str | None = None,
    assigned_to: str | None = None,
    search_text: str | None = None,
    priority: int | None = None,
    is_assigned: bool | None = None,
    page: int = 1,
    page_size: int = 20,
    sort_by: str = "id",
    sort_order: str = "DESC",
) -> dict:
    """Search Azure DevOps work items with filtering and pagination."""

    return await search_azure_work_items(
        work_item_type=work_item_type,
        state=state,
        assigned_to=assigned_to,
        search_text=search_text,
        priority=priority,
        is_assigned=is_assigned,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@mcp.tool()
async def azure_get_work_item(work_item_id: int) -> dict:
    """Retrieve complete details of a specific Azure DevOps work item by ID."""
    return await get_azure_work_item(work_item_id=work_item_id)


@mcp.tool()
async def azure_create_work_item(
    work_item_type: str,
    title: str,
    description: str | None = None,
    acceptance_criteria: str | None = None,
    assigned_to: str | None = None,
    area_path: str | None = None,
    iteration_path: str | None = None,
    parent_work_item_id: int | None = None,
    tags: str | None = None,
    priority: str | None = None,
) -> dict:
    """Create an Azure DevOps work item with optional parent relationship,
    acceptance criteria, tags, and priority.
    """

    return await create_azure_work_item(
        work_item_type=work_item_type,
        title=title,
        description=description,
        acceptance_criteria=acceptance_criteria,
        assigned_to=assigned_to,
        area_path=area_path,
        iteration_path=iteration_path,
        parent_work_item_id=parent_work_item_id,
        tags=tags,
        priority=priority,
    )


@mcp.tool()
async def azure_update_work_item(
    work_item_id: int,
    title: str | None = None,
    description: str | None = None,
    acceptance_criteria: str | None = None,
    state: str | None = None,
    assigned_to: str | None = None,
    priority: int | str | None = None,
) -> dict:
    """Update fields on an existing Azure DevOps work item."""

    # Convert Azure DevOps numeric priorities into business labels.
    priority_map = {
        1: "Critical",
        2: "High",
        3: "Medium",
        4: "Low",
    }

    if isinstance(priority, int) and not isinstance(priority, bool):
        priority = priority_map.get(priority)

        if priority is None:
            raise ValueError("Invalid priority. Allowed numeric values: 1, 2, 3, 4.")

    return await update_azure_work_item(
        work_item_id=work_item_id,
        title=title,
        description=description,
        acceptance_criteria=acceptance_criteria,
        state=state,
        assigned_to=assigned_to,
        priority=priority,
    )


@mcp.tool()
async def azure_delete_work_item(
    work_item_id: int,
    confirm: bool = False,
) -> dict:
    """Delete one Azure DevOps work item after human confirmation."""

    return await delete_azure_work_item(
        work_item_id=work_item_id,
        confirm=confirm,
    )


@mcp.tool()
async def azure_bulk_delete_work_items(
    work_item_ids: list[int],
    confirm: bool = False,
) -> dict:
    """Delete multiple Azure DevOps work items after human confirmation."""

    return await bulk_delete_azure_work_items(
        work_item_ids=work_item_ids,
        confirm=confirm,
    )


@mcp.tool()
async def azure_search_users(query: str) -> dict:
    """Search Azure DevOps users by display name, email or principal name."""
    return await search_azure_users(query=query)


@mcp.tool()
async def azure_resolve_user(query: str) -> dict:
    """Resolve an Azure DevOps user. Rejects missing or ambiguous matches."""
    return await resolve_azure_user(query=query)


@mcp.tool()
async def azure_get_work_item_states(work_item_type: str) -> dict:
    """Get available states for an Azure DevOps work-item type."""
    return await get_azure_work_item_states(work_item_type=work_item_type)


@mcp.tool()
async def azure_find_work_items_by_title(title: str) -> dict:
    """Find work items by exact title."""
    return await find_azure_work_items_by_title(title=title)


@mcp.tool()
async def azure_find_work_item_ids_by_tag(
    tag: str,
    work_item_type: str = "Epic",
) -> dict:
    """Find work-item IDs by tag and work-item type."""
    return await find_azure_work_item_ids_by_tag(
        tag=tag,
        work_item_type=work_item_type,
    )


@mcp.tool()
async def azure_get_work_item_counts() -> dict:
    """Get work-item counts grouped by state."""
    return await get_azure_work_item_counts()


@mcp.tool()
async def azure_list_users() -> dict:
    """List all Azure DevOps users."""
    return await list_azure_users()


@mcp.tool()
def server_status() -> dict[str, str]:
    """Return Azure DevOps MCP server status."""
    return {
        "status": "ready",
        "message": "Azure DevOps MCP server is running.",
    }


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8002)
