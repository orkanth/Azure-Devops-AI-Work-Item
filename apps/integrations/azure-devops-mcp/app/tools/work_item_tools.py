import asyncio
from app.auth.config import get_azure_devops_settings
from app.azure_devops.client import AzureDevOpsClient
from urllib.parse import quote


def _escape_wiql(value: str) -> str:
    """Escape a string value for use in a WIQL string literal."""
    return value.replace("'", "''")


async def search_work_items(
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
    """
    Search Azure DevOps work items with filtering, sorting and pagination.

    Supports:
    - Work item type
    - State
    - Assigned user
    - Search text
    - Priority (1-4)
    - Assigned / unassigned filter
    - Pagination
    - Sorting
    """

    # --------------------------------------------------
    # 1. Validate pagination
    # --------------------------------------------------
    if page < 1:
        raise ValueError("Page must be greater than or equal to 1.")

    if page_size < 1 or page_size > 200:
        raise ValueError("Page size must be between 1 and 200.")

    # --------------------------------------------------
    # 2. Validate priority
    # --------------------------------------------------
    if priority is not None:
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise ValueError("Priority must be an integer between 1 and 4.")

        if priority not in (1, 2, 3, 4):
            raise ValueError("Priority must be between 1 and 4.")

    # --------------------------------------------------
    # 3. Validate assignment filter
    # --------------------------------------------------
    if is_assigned is not None and not isinstance(is_assigned, bool):
        raise ValueError("is_assigned must be a boolean.")

    if is_assigned is False and assigned_to:
        raise ValueError("Cannot combine is_assigned=False with assigned_to.")

    # --------------------------------------------------
    # 4. Validate sorting
    # --------------------------------------------------
    allowed_sort_fields = {
        "id": "System.Id",
        "title": "System.Title",
        "state": "System.State",
        "type": "System.WorkItemType",
        "created_date": "System.CreatedDate",
        "changed_date": "System.ChangedDate",
        "priority": "Microsoft.VSTS.Common.Priority",
    }

    sort_field = sort_by.lower()

    if sort_field not in allowed_sort_fields:
        raise ValueError(
            f"Invalid sort field. Allowed fields: "
            f"{', '.join(allowed_sort_fields.keys())}"
        )

    order = sort_order.upper()

    if order not in ("ASC", "DESC"):
        raise ValueError("sort_order must be ASC or DESC.")

    order_by = allowed_sort_fields[sort_field]

    # --------------------------------------------------
    # 5. Build WIQL conditions
    # --------------------------------------------------
    conditions = []

    if work_item_type:
        conditions.append(f"[System.WorkItemType] = '{_escape_wiql(work_item_type)}'")

    if state:
        conditions.append(f"[System.State] = '{_escape_wiql(state)}'")

    if assigned_to:
        conditions.append(
            f"[System.AssignedTo] CONTAINS " f"'{_escape_wiql(assigned_to)}'"
        )

    # Priority filter
    if priority is not None:
        conditions.append(f"[Microsoft.VSTS.Common.Priority] = {priority}")

    # Assigned / unassigned filter
    if is_assigned is True:
        conditions.append("[System.AssignedTo] <> ''")
    elif is_assigned is False:
        conditions.append("[System.AssignedTo] = ''")

    # Search text
    if search_text:
        escaped_search = _escape_wiql(search_text)
        conditions.append(f"[System.Title] CONTAINS '{escaped_search}'")

    # --------------------------------------------------
    # 6. Build WIQL query
    # --------------------------------------------------
    where_clause = " AND ".join(conditions) if conditions else "[System.Id] > 0"

    wiql = f"""
        SELECT [System.Id]
        FROM WorkItems
        WHERE {where_clause}
        ORDER BY {order_by} {order}
    """

    # --------------------------------------------------
    # 7. Execute WIQL query
    # --------------------------------------------------
    client = AzureDevOpsClient()

    try:
        query_response = await client.post(
            "_apis/wit/wiql",
            json={"query": wiql},
            params={"api-version": "7.1"},
        )

        work_item_refs = query_response.get("workItems", [])
        total_count = len(work_item_refs)

        if not work_item_refs:
            return {
                "items": [],
                "total": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 0,
            }

        # --------------------------------------------------
        # 8. Apply pagination
        # --------------------------------------------------
        total_pages = (total_count + page_size - 1) // page_size

        start_index = (page - 1) * page_size
        end_index = start_index + page_size

        paginated_refs = work_item_refs[start_index:end_index]

        if not paginated_refs:
            return {
                "items": [],
                "total": total_count,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
            }

        # --------------------------------------------------
        # 9. Retrieve work item details
        # --------------------------------------------------
        ids = ",".join(str(item["id"]) for item in paginated_refs)

        details_response = await client.get(
            "_apis/wit/workitems",
            params={
                "ids": ids,
                "fields": (
                    "System.Id,System.Title,System.WorkItemType,"
                    "System.State,System.AssignedTo,System.ChangedDate,"
                    "Microsoft.VSTS.Common.Priority"
                ),
                "api-version": "7.1",
            },
        )

        work_items = details_response.get("value", [])

        # --------------------------------------------------
        # 10. Map response
        # --------------------------------------------------
        results = []

        for item in work_items:
            fields = item.get("fields", {})
            assigned_to_field = fields.get("System.AssignedTo")

            results.append(
                {
                    "id": item.get("id"),
                    "title": fields.get("System.Title"),
                    "work_item_type": fields.get("System.WorkItemType"),
                    "state": fields.get("System.State"),
                    "assigned_to": (
                        assigned_to_field.get("displayName")
                        if isinstance(assigned_to_field, dict)
                        else assigned_to_field
                    ),
                    "priority": fields.get("Microsoft.VSTS.Common.Priority"),
                    "changed_date": fields.get("System.ChangedDate"),
                    "url": item.get("url"),
                }
            )

        return {
            "items": results,
            "total": total_count,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    finally:
        await client.close()


async def create_work_item(
    work_item_type: str,
    title: str,
    description: str | None = None,
    assigned_to: str | None = None,
    area_path: str | None = None,
    iteration_path: str | None = None,
    parent_work_item_id: int | None = None,
    acceptance_criteria: str | None = None,
    tags: str | None = None,
    priority: str | None = None,
) -> dict:
    """Create an Azure DevOps work item with optional fields and parent."""

    # --------------------------------------------------
    # 1. Validate required fields
    # --------------------------------------------------
    if not work_item_type or not work_item_type.strip():
        raise ValueError("work_item_type is required")

    if not title or not title.strip():
        raise ValueError("title is required")

    work_item_type = work_item_type.strip()

    if not all(char.isalnum() or char in " _-" for char in work_item_type):
        raise ValueError("Invalid work_item_type")

    # --------------------------------------------------
    # 2. Validate parent ID
    # --------------------------------------------------
    if parent_work_item_id is not None:
        if (
            isinstance(parent_work_item_id, bool)
            or not isinstance(parent_work_item_id, int)
            or parent_work_item_id <= 0
        ):
            raise ValueError("parent_work_item_id must be a positive integer")

    # --------------------------------------------------
    # 3. Validate priority
    # --------------------------------------------------
    priority_map = {
        "Critical": 1,
        "High": 2,
        "Medium": 3,
        "Low": 4,
    }

    priority_value = None

    if priority is not None:
        priority = priority.strip()

        if priority not in priority_map:
            raise ValueError(
                "Invalid priority. Allowed values: " "Critical, High, Medium, Low"
            )

        priority_value = priority_map[priority]

    # --------------------------------------------------
    # 4. Validate acceptance criteria
    # --------------------------------------------------
    if (
        acceptance_criteria
        and acceptance_criteria.strip()
        and work_item_type not in ("User Story", "Bug")
    ):
        raise ValueError("Acceptance criteria can only be added to User Story or Bug.")

    settings = get_azure_devops_settings()
    client = AzureDevOpsClient()

    try:
        # --------------------------------------------------
        # 5. Build work item patch document
        # --------------------------------------------------
        patch_document = [
            {
                "op": "add",
                "path": "/fields/System.Title",
                "value": title.strip(),
            }
        ]

        optional_fields = {
            "System.Description": description,
            "System.AssignedTo": assigned_to,
            "System.AreaPath": area_path,
            "System.IterationPath": iteration_path,
        }

        for field, value in optional_fields.items():
            if value and value.strip():
                patch_document.append(
                    {
                        "op": "add",
                        "path": f"/fields/{field}",
                        "value": value.strip(),
                    }
                )

        # --------------------------------------------------
        # 6. Acceptance criteria
        # --------------------------------------------------
        if acceptance_criteria and acceptance_criteria.strip():
            patch_document.append(
                {
                    "op": "add",
                    "path": ("/fields/" "Microsoft.VSTS.Common.AcceptanceCriteria"),
                    "value": acceptance_criteria.strip(),
                }
            )

        # --------------------------------------------------
        # 7. Tags
        # --------------------------------------------------
        if tags and tags.strip():
            patch_document.append(
                {
                    "op": "add",
                    "path": "/fields/System.Tags",
                    "value": tags.strip(),
                }
            )

        # --------------------------------------------------
        # 8. Priority
        # --------------------------------------------------
        if priority_value is not None:
            patch_document.append(
                {
                    "op": "add",
                    "path": "/fields/Microsoft.VSTS.Common.Priority",
                    "value": priority_value,
                }
            )

        # --------------------------------------------------
        # 9. Parent-child relationship
        # --------------------------------------------------
        if parent_work_item_id is not None:
            parent = await client.get(
                f"/_apis/wit/workitems/{parent_work_item_id}",
                params={"api-version": "7.1"},
            )

            parent_url = parent.get("url")

            if not parent_url:
                raise ValueError(
                    f"Could not retrieve URL for parent work item "
                    f"{parent_work_item_id}"
                )

            patch_document.append(
                {
                    "op": "add",
                    "path": "/relations/-",
                    "value": {
                        "rel": "System.LinkTypes.Hierarchy-Reverse",
                        "url": parent_url,
                    },
                }
            )

        # --------------------------------------------------
        # 10. Create work item
        # --------------------------------------------------
        project = quote(settings.project, safe="")
        encoded_type = quote(work_item_type, safe="")

        result = await client.patch(
            f"/{project}/_apis/wit/workitems/${encoded_type}",
            json=patch_document,
            params={"api-version": "7.1"},
        )

        # --------------------------------------------------
        # 11. Return response
        # --------------------------------------------------
        fields = result.get("fields", {})

        return {
            "success": True,
            "id": result.get("id"),
            "work_item_type": fields.get("System.WorkItemType"),
            "title": fields.get("System.Title"),
            "state": fields.get("System.State"),
            "priority": fields.get("Microsoft.VSTS.Common.Priority"),
            "tags": fields.get("System.Tags"),
            "url": result.get("url"),
            "parent_work_item_id": parent_work_item_id,
            "work_item": result,
        }

    finally:
        await client.close()


async def get_work_item(work_item_id: int) -> dict:
    """
    Retrieve a single Azure DevOps work item by ID.

    Includes fields and relationships such as parent and child links.
    """

    # 1. Validate work item ID
    if (
        isinstance(work_item_id, bool)
        or not isinstance(work_item_id, int)
        or work_item_id <= 0
    ):
        raise ValueError("work_item_id must be a positive integer.")

    client = AzureDevOpsClient()

    try:
        # 2. Retrieve work item with all fields and relations
        result = await client.get(
            f"/_apis/wit/workitems/{work_item_id}",
            params={
                "$expand": "all",
                "api-version": "7.1",
            },
        )
        print("DEBUG: Azure client base URL:", client.client.base_url)
        print("DEBUG: Azure returned URL:", result.get("url"))
        print("DEBUG: Azure returned ID:", result.get("id"))

        # 3. Extract fields
        fields = result.get("fields", {})

        assigned_to = fields.get("System.AssignedTo")

        if isinstance(assigned_to, dict):
            assigned_to = assigned_to.get("displayName")

        # 4. Return normalized response
        return {
            "success": True,
            "id": result.get("id"),
            "revision": result.get("rev"),
            "work_item_type": fields.get("System.WorkItemType"),
            "title": fields.get("System.Title"),
            "state": fields.get("System.State"),
            "description": fields.get("System.Description"),
            "acceptance_criteria": fields.get(
                "Microsoft.VSTS.Common.AcceptanceCriteria"
            ),
            "assigned_to": assigned_to,
            "priority": fields.get("Microsoft.VSTS.Common.Priority"),
            "tags": fields.get("System.Tags"),
            "area_path": fields.get("System.AreaPath"),
            "iteration_path": fields.get("System.IterationPath"),
            "created_date": fields.get("System.CreatedDate"),
            "changed_date": fields.get("System.ChangedDate"),
            "relations": result.get("relations", []),
            "url": result.get("url"),
            "work_item": result,
        }

    finally:
        await client.close()


async def update_work_item(
    work_item_id: int,
    title: str | None = None,
    description: str | None = None,
    acceptance_criteria: str | None = None,
    state: str | None = None,
    assigned_to: str | None = None,
    priority: str | None = None,
) -> dict:
    """
    Update an existing Azure DevOps work item.

    Supported fields:
    - title
    - description
    - acceptance_criteria
    - state
    - assigned_to
    - priority

    State changes are validated against the allowed states
    for the existing work-item type.
    """

    # 1. Validate work item ID.
    if (
        isinstance(work_item_id, bool)
        or not isinstance(work_item_id, int)
        or work_item_id <= 0
    ):
        raise ValueError("work_item_id must be a positive integer.")

    # 2. Validate that at least one field was supplied.
    updates = {
        "title": title,
        "description": description,
        "acceptance_criteria": acceptance_criteria,
        "state": state,
        "assigned_to": assigned_to,
        "priority": priority,
    }

    if all(value is None for value in updates.values()):
        raise ValueError("At least one field must be provided for update.")

    if title is not None:
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title cannot be empty.")

    # 3. Validate priority.
    priority_map = {
        "Critical": 1,
        "High": 2,
        "Medium": 3,
        "Low": 4,
    }

    priority_value = None

    if priority is not None:
        if not isinstance(priority, str):
            raise ValueError(
                "Invalid priority. Allowed values: Critical, High, Medium, Low."
            )

        priority = priority.strip()

        if priority not in priority_map:
            raise ValueError(
                "Invalid priority. Allowed values: Critical, High, Medium, Low."
            )

        priority_value = priority_map[priority]

    settings = get_azure_devops_settings()
    client = AzureDevOpsClient()

    try:
        # 4. Retrieve the existing item when state validation is required.
        matched_state = None

        if state is not None:
            if not isinstance(state, str) or not state.strip():
                raise ValueError("state cannot be empty.")

            existing_item = await client.get(
                f"/_apis/wit/workitems/{work_item_id}",
                params={"api-version": "7.1"},
            )

            existing_fields = existing_item.get("fields", {})
            work_item_type = existing_fields.get("System.WorkItemType")

            if not isinstance(work_item_type, str) or not work_item_type.strip():
                raise ValueError(
                    f"Unable to determine the type of work item {work_item_id}."
                )

            # 5. Retrieve valid states for this work-item type.
            project = quote(settings.project, safe="")
            encoded_type = quote(work_item_type, safe="")

            states_response = await client.get(
                f"/{project}/_apis/wit/workitemtypes/" f"{encoded_type}/states",
                params={"api-version": "7.1-preview.1"},
            )

            allowed_states = [
                item.get("name")
                for item in states_response.get("value", [])
                if item.get("name")
            ]

            requested_state = state.strip()

            matched_state = next(
                (
                    allowed
                    for allowed in allowed_states
                    if allowed.lower() == requested_state.lower()
                ),
                None,
            )

            if matched_state is None:
                raise ValueError(
                    f"State '{requested_state}' is invalid for "
                    f"{work_item_type}. Allowed states: "
                    f"{', '.join(allowed_states)}."
                )

        # 6. Build the Azure DevOps JSON Patch document.
        patch_document = []

        field_updates = [
            ("title", "/fields/System.Title", title),
            ("description", "/fields/System.Description", description),
            (
                "acceptance_criteria",
                "/fields/Microsoft.VSTS.Common.AcceptanceCriteria",
                acceptance_criteria,
            ),
            ("state", "/fields/System.State", matched_state),
            ("assigned_to", "/fields/System.AssignedTo", assigned_to),
        ]

        for field_name, path, value in field_updates:
            if value is not None:
                patch_document.append(
                    {
                        "op": "add",
                        "path": path,
                        "value": (
                            value.strip()
                            if isinstance(value, str)
                            and field_name
                            in (
                                "title",
                                "state",
                                "assigned_to",
                            )
                            else value
                        ),
                    }
                )

        if priority_value is not None:
            patch_document.append(
                {
                    "op": "add",
                    "path": "/fields/Microsoft.VSTS.Common.Priority",
                    "value": priority_value,
                }
            )

        if not patch_document:
            raise ValueError("No valid fields provided for update.")

        # 7. Execute the update.
        result = await client.patch(
            f"/_apis/wit/workitems/{work_item_id}",
            json=patch_document,
            params={
                "api-version": "7.1",
                "$expand": "relations",
            },
        )

        # 8. Return the updated work item.
        fields = result.get("fields", {})
        assigned_to_field = fields.get("System.AssignedTo")

        if isinstance(assigned_to_field, dict):
            assigned_to_field = assigned_to_field.get("displayName")

        return {
            "success": True,
            "id": result.get("id"),
            "revision": result.get("rev"),
            "work_item_type": fields.get("System.WorkItemType"),
            "title": fields.get("System.Title"),
            "state": fields.get("System.State"),
            "description": fields.get("System.Description"),
            "acceptance_criteria": fields.get(
                "Microsoft.VSTS.Common.AcceptanceCriteria"
            ),
            "assigned_to": assigned_to_field,
            "priority": fields.get("Microsoft.VSTS.Common.Priority"),
            "tags": fields.get("System.Tags"),
            "changed_date": fields.get("System.ChangedDate"),
            "relations": result.get("relations", []),
            "url": result.get("url"),
            "work_item": result,
        }

    finally:
        await client.close()


async def _delete_work_item_from_azure(work_item_id: int) -> dict:
    """Internal helper to delete one Azure DevOps work item."""

    settings = get_azure_devops_settings()
    client = AzureDevOpsClient()

    try:
        result = await client.delete(
            f"/{settings.project}/_apis/wit/workitems/{work_item_id}",
            params={"api-version": "7.1"},
        )

        return {
            "work_item_id": work_item_id,
            "success": True,
            "status_code": result.get("status_code"),
        }

    finally:
        await client.close()


async def delete_work_item(
    work_item_id: int,
    confirm: bool = False,
) -> dict:
    """Delete one work item after explicit human confirmation."""

    if isinstance(work_item_id, bool) or not isinstance(work_item_id, int):
        raise ValueError("work_item_id must be an integer")

    if work_item_id <= 0:
        raise ValueError("work_item_id must be greater than zero")

    if confirm is not True:
        raise ValueError(
            "Deletion requires explicit human confirmation. "
            "Set confirm=True only after the user approves this exact work item."
        )

    result = await _delete_work_item_from_azure(work_item_id)

    return {
        "success": True,
        "operation": "single_delete",
        "deleted_count": 1,
        "results": [result],
    }


async def bulk_delete_work_items(
    work_item_ids: list[int],
    confirm: bool = False,
) -> dict:
    """Delete multiple work items after explicit human confirmation."""

    if not isinstance(work_item_ids, list) or not work_item_ids:
        raise ValueError("work_item_ids must be a non-empty list")

    if any(
        isinstance(work_item_id, bool)
        or not isinstance(work_item_id, int)
        or work_item_id <= 0
        for work_item_id in work_item_ids
    ):
        raise ValueError("Every work item ID must be a positive integer")

    if len(work_item_ids) != len(set(work_item_ids)):
        raise ValueError("Duplicate work item IDs are not allowed")

    if confirm is not True:
        raise ValueError(
            "Bulk deletion requires explicit human confirmation "
            "for the complete list of work item IDs."
        )

    results = []

    for work_item_id in work_item_ids:
        try:
            result = await _delete_work_item_from_azure(work_item_id)
            results.append(result)

        except Exception as exc:
            results.append(
                {
                    "work_item_id": work_item_id,
                    "success": False,
                    "error": str(exc),
                }
            )

    deleted_count = sum(1 for result in results if result["success"])

    failed_count = len(results) - deleted_count

    return {
        "success": failed_count == 0,
        "operation": "bulk_delete",
        "requested_count": len(work_item_ids),
        "deleted_count": deleted_count,
        "failed_count": failed_count,
        "results": results,
    }


async def get_work_item_states(work_item_type: str) -> dict:
    """Get valid states for an Azure DevOps work-item type."""

    if not isinstance(work_item_type, str) or not work_item_type.strip():
        raise ValueError("work_item_type is required.")

    work_item_type = work_item_type.strip()

    settings = get_azure_devops_settings()
    project = quote(settings.project, safe="")
    encoded_type = quote(work_item_type, safe="")

    client = AzureDevOpsClient()

    try:
        response = await client.get(
            f"/{project}/_apis/wit/workitemtypes/{encoded_type}/states",
            params={"api-version": "7.1-preview.1"},
        )

        states = [
            {
                "name": item["name"],
                "category": item.get("category"),
                "color": item.get("color"),
            }
            for item in response.get("value", [])
            if item.get("name")
        ]

        return {
            "success": True,
            "work_item_type": work_item_type,
            "count": len(states),
            "states": states,
        }

    finally:
        await client.close()


async def find_work_items_by_title(title: str) -> dict:
    """Find Azure DevOps work items using an exact title match."""

    if not isinstance(title, str) or not title.strip():
        raise ValueError("Title cannot be empty.")

    settings = get_azure_devops_settings()
    project = quote(settings.project, safe="")
    escaped_title = _escape_wiql(title.strip())

    wiql = f"""
        SELECT [System.Id]
        FROM WorkItems
        WHERE [System.TeamProject] = @project
          AND [System.Title] = '{escaped_title}'
        ORDER BY [System.Id] DESC
    """

    client = AzureDevOpsClient()

    try:
        result = await client.post(
            f"/{project}/_apis/wit/wiql",
            json={"query": wiql},
            params={"api-version": "7.1"},
        )

        ids = [
            item["id"]
            for item in result.get("workItems", [])
            if isinstance(item.get("id"), int) and item["id"] > 0
        ]

        if not ids:
            return {
                "success": True,
                "title": title.strip(),
                "count": 0,
                "items": [],
            }

        details = await client.get(
            "/_apis/wit/workitems",
            params={
                "ids": ",".join(map(str, ids)),
                "$expand": "relations",
                "api-version": "7.1",
            },
        )

        return {
            "success": True,
            "title": title.strip(),
            "count": len(details.get("value", [])),
            "items": details.get("value", []),
        }

    finally:
        await client.close()


async def find_work_item_ids_by_tag(
    tag: str,
    work_item_type: str = "Epic",
) -> dict:
    """Find Azure DevOps work-item IDs by tag and work-item type."""

    if not isinstance(tag, str) or not tag.strip():
        raise ValueError("Tag cannot be empty.")

    if not isinstance(work_item_type, str) or not work_item_type.strip():
        raise ValueError("work_item_type cannot be empty.")

    tag = tag.strip()
    work_item_type = work_item_type.strip()

    settings = get_azure_devops_settings()

    escaped_tag = _escape_wiql(tag)
    escaped_type = _escape_wiql(work_item_type)

    wiql = f"""
        SELECT [System.Id]
        FROM WorkItems
        WHERE [System.TeamProject] = @project
          AND [System.WorkItemType] = '{escaped_type}'
          AND [System.Tags] CONTAINS '{escaped_tag}'
        ORDER BY [System.Id] DESC
    """

    client = AzureDevOpsClient()

    try:
        result = await client.post(
            f"{settings.base_url}/_apis/wit/wiql",
            json={"query": wiql},
            params={"api-version": "7.1"},
        )

        ids = [
            item["id"]
            for item in result.get("workItems", [])
            if isinstance(item.get("id"), int) and item["id"] > 0
        ]

        return {
            "success": True,
            "tag": tag,
            "work_item_type": work_item_type,
            "count": len(ids),
            "ids": ids,
        }

    finally:
        await client.close()


async def get_work_item_counts() -> dict:
    """Get work-item counts by state for the configured Azure DevOps project."""

    settings = get_azure_devops_settings()
    project = quote(settings.project, safe="")

    client = AzureDevOpsClient()

    async def get_count(state: str | None = None) -> int:
        conditions = ["[System.TeamProject] = @project"]

        if state:
            escaped_state = _escape_wiql(state)
            conditions.append(f"[System.State] = '{escaped_state}'")

        wiql = f"""
            SELECT [System.Id]
            FROM WorkItems
            WHERE {" AND ".join(conditions)}
        """

        result = await client.post(
            f"/{project}/_apis/wit/wiql",
            json={"query": wiql},
            params={"api-version": "7.1"},
        )

        return len(result.get("workItems", []))

    try:
        total, active, new_items, resolved, closed = await asyncio.gather(
            get_count(),
            get_count("Active"),
            get_count("New"),
            get_count("Resolved"),
            get_count("Closed"),
        )

        return {
            "total": total,
            "active": active,
            "newItems": new_items,
            "completed": resolved + closed,
        }

    finally:
        await client.close()
