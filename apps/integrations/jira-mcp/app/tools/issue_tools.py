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
) -> dict:
    """Create a Jira issue."""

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
        )

        return {
            "success": True,
            "id": result.get("id"),
            "key": result.get("key"),
            "url": result.get("self"),
        }

    finally:
        await client.close()
