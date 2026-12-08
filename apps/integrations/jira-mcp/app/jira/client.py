import httpx

from app.config import get_jira_settings


class JiraClient:
    """HTTP client for Jira Cloud REST API."""

    def __init__(self):
        settings = get_jira_settings()

        self.base_url = settings.jira_base_url
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            auth=(settings.jira_email, settings.jira_api_token),
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )

    async def get_current_user(self) -> dict:
        response = await self.client.get("/rest/api/3/myself")
        response.raise_for_status()
        return response.json()

    async def get_project(self, project_key: str) -> dict:
        response = await self.client.get(f"/rest/api/3/project/{project_key}")
        response.raise_for_status()
        return response.json()

    async def close(self):
        await self.client.aclose()
