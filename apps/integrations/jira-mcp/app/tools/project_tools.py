from app.config import get_jira_settings
from app.jira.client import JiraClient


async def get_current_user() -> dict:
    """Retrieve the currently authenticated Jira user."""
    client = JiraClient()

    try:
        user = await client.get_current_user()

        return {
            "account_id": user.get("accountId"),
            "display_name": user.get("displayName"),
            "email": user.get("emailAddress"),
            "active": user.get("active"),
        }
    finally:
        await client.close()


async def get_project(project_key: str | None = None) -> dict:
    """Retrieve Jira project details."""
    settings = get_jira_settings()
    key = (project_key or settings.jira_project_key).strip().upper()

    if not key:
        raise ValueError("Jira project key is required.")

    client = JiraClient()

    try:
        project = await client.get_project(key)

        return {
            "id": project.get("id"),
            "key": project.get("key"),
            "name": project.get("name"),
            "project_type_key": project.get("projectTypeKey"),
            "description": project.get("description"),
            "url": project.get("self"),
        }
    finally:
        await client.close()


async def list_projects() -> dict:
    """List Jira projects accessible to the authenticated user."""

    client = JiraClient()

    try:
        projects = await client.list_projects()

        return {
            "success": True,
            "count": len(projects),
            "projects": projects,
        }
    finally:
        await client.close()
