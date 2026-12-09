from app.azure_devops.client import AzureDevOpsClient


async def list_projects() -> dict:
    """List projects in the configured Azure DevOps organization."""

    client = AzureDevOpsClient()

    try:
        result = await client.get(
            "/_apis/projects",
            {
                "api-version": "7.1",
                "$top": 100,
            },
        )

        projects = result.get("value", [])

        return {
            "count": len(projects),
            "projects": [
                {
                    "id": project.get("id"),
                    "name": project.get("name"),
                    "state": project.get("state"),
                    "description": project.get("description"),
                }
                for project in projects
            ],
        }
    finally:
        await client.close()
