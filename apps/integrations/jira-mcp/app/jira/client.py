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

    async def search_issues(
        self,
        jql: str,
        max_results: int = 20,
        next_page_token: str | None = None,
    ) -> dict:
        params = {
            "jql": jql,
            "maxResults": max_results,
            "fields": [
                "summary",
                "issuetype",
                "status",
                "assignee",
                "priority",
            ],
        }

        if next_page_token:
            params["nextPageToken"] = next_page_token

        response = await self.client.get(
            "/rest/api/3/search/jql",
            params=params,
        )
        response.raise_for_status()
        return response.json()

    async def get_issue(self, issue_key: str) -> dict:
        response = await self.client.get(f"/rest/api/3/issue/{issue_key}")
        response.raise_for_status()
        return response.json()

    async def create_issue(
        self,
        project_key: str,
        summary: str,
        issue_type: str = "Task",
        description: str | None = None,
    ) -> dict:
        fields = {
            "project": {"key": project_key},
            "summary": summary,
            "issuetype": {"name": issue_type},
        }

        if description:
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

        response = await self.client.post(
            "/rest/api/3/issue",
            json={"fields": fields},
        )
        response.raise_for_status()
        return response.json()

    async def update_issue(
        self,
        issue_key: str,
        fields: dict,
    ) -> None:
        response = await self.client.put(
            f"/rest/api/3/issue/{issue_key}",
            json={"fields": fields},
        )
        response.raise_for_status()

    async def get_issue_transitions(self, issue_key: str) -> dict:
        response = await self.client.get(f"/rest/api/3/issue/{issue_key}/transitions")
        response.raise_for_status()
        return response.json()

    async def transition_issue(
        self,
        issue_key: str,
        transition_id: str,
    ) -> None:
        response = await self.client.post(
            f"/rest/api/3/issue/{issue_key}/transitions",
            json={"transition": {"id": transition_id}},
        )
        response.raise_for_status()

    async def bulk_delete_issues(
        self,
        issue_keys: list[str],
        send_notification: bool = False,
    ) -> dict:
        response = await self.client.post(
            "/rest/api/3/bulk/issues/delete",
            json={
                "selectedIssueIdsOrKeys": issue_keys,
                "sendBulkNotification": send_notification,
            },
        )

        response.raise_for_status()
        return response.json()

    async def get_bulk_operation_status(self, task_id: str) -> dict:
        response = await self.client.get(f"/rest/api/3/bulk/queue/{task_id}")
        response.raise_for_status()
        return response.json()

    async def delete_issue(self, issue_key: str) -> None:
        response = await self.client.delete(f"/rest/api/3/issue/{issue_key}")
        response.raise_for_status()

    async def close(self):
        await self.client.aclose()
