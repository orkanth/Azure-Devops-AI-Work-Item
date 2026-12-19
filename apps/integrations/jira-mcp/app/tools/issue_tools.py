from app.jira.client import JiraClient


async def search_issues(
    jql: str,
    max_results: int = 20,
    next_page_token: str | None = None,
) -> dict:
    """Search Jira issues using JQL."""

    if not jql or not jql.strip():
        raise ValueError("JQL query is required.")

    if not 1 <= max_results <= 100:
        raise ValueError("max_results must be between 1 and 100.")

    client = JiraClient()

    try:
        result = await client.search_issues(
            jql=jql,
            max_results=max_results,
            next_page_token=next_page_token,
        )

        issues = result.get("issues", [])

        return {
            "count": len(issues),
            "is_last": result.get("isLast", True),
            "next_page_token": result.get("nextPageToken"),
            "issues": [
                {
                    "id": issue.get("id"),
                    "key": issue.get("key"),
                    "summary": issue.get("fields", {}).get("summary"),
                    "issue_type": issue.get("fields", {})
                    .get("issuetype", {})
                    .get("name"),
                    "status": issue.get("fields", {}).get("status", {}).get("name"),
                    "assignee": (
                        {
                            "account_id": issue.get("fields", {})
                            .get("assignee", {})
                            .get("accountId"),
                            "display_name": issue.get("fields", {})
                            .get("assignee", {})
                            .get("displayName"),
                        }
                        if issue.get("fields", {}).get("assignee")
                        else None
                    ),
                    "priority": issue.get("fields", {}).get("priority", {}).get("name"),
                }
                for issue in issues
            ],
        }

    finally:
        await client.close()


async def get_issue(issue_key: str) -> dict:
    """Retrieve a Jira issue by its key."""

    if not issue_key or not issue_key.strip():
        raise ValueError("Issue key is required.")

    client = JiraClient()

    try:
        issue = await client.get_issue(issue_key.strip().upper())

        return {
            "id": issue.get("id"),
            "key": issue.get("key"),
            "self": issue.get("self"),
            "fields": issue.get("fields", {}),
        }
    finally:
        await client.close()


async def create_issue(
    project_key: str,
    summary: str,
    issue_type: str = "Task",
    description: str | None = None,
    parent_key: str | None = None,
) -> dict:
    """Create a Jira issue, optionally under a parent issue."""

    if not project_key or not project_key.strip():
        raise ValueError("Project key is required.")

    if not summary or not summary.strip():
        raise ValueError("Issue summary is required.")

    if not issue_type or not issue_type.strip():
        raise ValueError("Issue type is required.")

    client = JiraClient()

    try:
        result = await client.create_issue(
            project_key=project_key.strip().upper(),
            summary=summary.strip(),
            issue_type=issue_type.strip(),
            description=description.strip() if description else None,
            parent_key=parent_key.strip().upper() if parent_key else None,
        )

        return {
            "success": True,
            "id": result.get("id"),
            "key": result.get("key"),
            "url": result.get("self"),
            "parent_key": parent_key.strip().upper() if parent_key else None,
        }

    finally:
        await client.close()


async def update_issue(
    issue_key: str,
    summary: str | None = None,
    description: str | None = None,
    priority: str | None = None,
    assignee_account_id: str | None = None,
    labels: list[str] | None = None,
    status: str | None = None,
) -> dict:

    issue_key = issue_key.strip().upper()

    if not issue_key:
        raise ValueError("Issue key is required.")

    fields = {}

    if summary is not None:
        if not summary.strip():
            raise ValueError("Summary cannot be empty.")
        fields["summary"] = summary.strip()

    if description is not None:
        fields["description"] = {
            "type": "doc",
            "version": 1,
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {
                            "type": "text",
                            "text": description,
                        }
                    ],
                }
            ],
        }

    if priority is not None:
        if not priority.strip():
            raise ValueError("Priority cannot be empty.")
        fields["priority"] = {"name": priority.strip()}

    if assignee_account_id is not None:
        if not assignee_account_id.strip():
            raise ValueError("Assignee account ID cannot be empty.")
        fields["assignee"] = {"accountId": assignee_account_id.strip()}

    if labels is not None:
        fields["labels"] = [label.strip() for label in labels if label.strip()]

    if status is not None and not status.strip():
        raise ValueError("Status cannot be empty.")

    if not fields and status is None:
        raise ValueError("At least one field must be provided for updating.")

    client = JiraClient()

    try:
        # 1. Resolve the requested status to a valid Jira transition.
        selected_transition = None

        if status is not None:
            transitions_result = await client.get_issue_transitions(issue_key)

            available_transitions = transitions_result.get("transitions", [])

            selected_transition = next(
                (
                    transition
                    for transition in available_transitions
                    if transition.get("to", {}).get("name", "").casefold()
                    == status.strip().casefold()
                ),
                None,
            )

            if selected_transition is None:
                available_statuses = [
                    transition.get("to", {}).get("name")
                    for transition in available_transitions
                ]

                available_statuses = [name for name in available_statuses if name]

                raise ValueError(
                    f"Cannot move {issue_key} to '{status}'. "
                    f"Available destination statuses: "
                    f"{', '.join(available_statuses) or 'None'}"
                )

        # 2. Update normal issue fields.
        if fields:
            await client.update_issue(issue_key, fields)

        # 3. Execute the workflow transition.
        if selected_transition:
            await client.transition_issue(
                issue_key,
                selected_transition["id"],
            )

        updated_fields = list(fields.keys())

        if selected_transition:
            updated_fields.append("status")

        return {
            "success": True,
            "issue_key": issue_key,
            "updated_fields": updated_fields,
            "status": (
                selected_transition.get("to", {}).get("name")
                if selected_transition
                else None
            ),
            "message": f"Jira issue {issue_key} updated successfully.",
        }

    finally:
        await client.close()


async def bulk_delete_issues(
    issue_keys: list[str],
    confirm: bool = False,
    send_notification: bool = False,
) -> dict:

    if not confirm:
        raise ValueError(
            "Bulk deletion requires explicit confirmation. "
            "Set confirm=True to proceed."
        )

    if not issue_keys:
        raise ValueError("At least one issue key is required.")

    normalized_keys = list(
        dict.fromkeys(key.strip().upper() for key in issue_keys if key and key.strip())
    )

    if not normalized_keys:
        raise ValueError("No valid issue keys provided.")

    if len(normalized_keys) > 1000:
        raise ValueError("A maximum of 1000 issues can be deleted per request.")

    client = JiraClient()

    try:
        result = await client.bulk_delete_issues(
            issue_keys=normalized_keys,
            send_notification=send_notification,
        )

        return {
            "success": True,
            "operation": "bulk_delete",
            "issue_keys": normalized_keys,
            "total_issues": len(normalized_keys),
            "task_id": result.get("taskId"),
            "status": "SUBMITTED",
            "message": (
                f"Bulk deletion submitted for " f"{len(normalized_keys)} Jira issues."
            ),
        }

    finally:
        await client.close()


async def get_bulk_operation_status(task_id: str) -> dict:
    if not task_id or not task_id.strip():
        raise ValueError("Task ID is required.")

    client = JiraClient()

    try:
        result = await client.get_bulk_operation_status(task_id.strip())

        return {
            "success": True,
            "task_id": task_id,
            "operation_status": result,
        }
    finally:
        await client.close()


async def delete_issue(
    issue_key: str,
    confirm: bool = False,
) -> dict:

    issue_key = issue_key.strip().upper()

    if not issue_key:
        raise ValueError("Issue key is required.")

    if not confirm:
        raise ValueError(
            "Issue deletion requires explicit confirmation. "
            "Set confirm=True to proceed."
        )

    client = JiraClient()

    try:
        await client.delete_issue(issue_key)

        return {
            "success": True,
            "operation": "delete",
            "issue_key": issue_key,
            "message": f"Jira issue {issue_key} deleted successfully.",
        }

    finally:
        await client.close()


async def add_comment(
    issue_key: str,
    comment: str,
) -> dict:
    issue_key = issue_key.strip().upper()

    if not issue_key:
        raise ValueError("Issue key is required.")

    if not comment or not comment.strip():
        raise ValueError("Comment cannot be empty.")

    client = JiraClient()

    try:
        result = await client.add_comment(
            issue_key=issue_key,
            comment=comment.strip(),
        )

        return {
            "success": True,
            "issue_key": issue_key,
            "comment_id": result.get("id"),
            "author": result.get("author", {}).get("displayName"),
            "created": result.get("created"),
            "message": f"Comment added successfully to {issue_key}.",
        }

    finally:
        await client.close()


async def get_comments(
    issue_key: str,
    start_at: int = 0,
    max_results: int = 50,
) -> dict:
    issue_key = issue_key.strip().upper()

    if not issue_key:
        raise ValueError("Issue key is required.")

    if start_at < 0:
        raise ValueError("start_at cannot be negative.")

    if not 1 <= max_results <= 100:
        raise ValueError("max_results must be between 1 and 100.")

    client = JiraClient()

    try:
        result = await client.get_comments(
            issue_key=issue_key,
            start_at=start_at,
            max_results=max_results,
        )

        comments = [
            {
                "id": item.get("id"),
                "body": item.get("body"),
                "author": item.get("author", {}).get("displayName"),
                "created": item.get("created"),
                "updated": item.get("updated"),
            }
            for item in result.get("comments", [])
        ]

        return {
            "success": True,
            "issue_key": issue_key,
            "total": result.get("total", 0),
            "start_at": result.get("startAt", start_at),
            "max_results": result.get("maxResults", max_results),
            "comments": comments,
        }

    finally:
        await client.close()


async def get_project_issue_types(project_key: str) -> dict:
    """Retrieve issue types available in a Jira project."""

    if not project_key or not project_key.strip():
        raise ValueError("Project key is required.")

    client = JiraClient()

    try:
        issue_types = await client.get_project_issue_types(project_key.strip().upper())

        return {
            "project_key": project_key.strip().upper(),
            "count": len(issue_types),
            "issue_types": [
                {
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "description": item.get("description"),
                    "subtask": item.get("subtask", False),
                    "hierarchy_level": item.get("hierarchyLevel"),
                }
                for item in issue_types
            ],
        }
    finally:
        await client.close()
