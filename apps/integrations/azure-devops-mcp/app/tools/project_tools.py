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


async def list_teams(project_id: str | None = None) -> dict:
    """List teams in the configured Azure DevOps organization."""

    from app.auth.config import get_azure_devops_settings

    settings = get_azure_devops_settings()
    client = AzureDevOpsClient()

    try:
        if project_id:
            path = f"/_apis/projects/{project_id}/teams"
        else:
            path = f"/_apis/projects/{settings.project}/teams"

        result = await client.get(
            path,
            {
                "api-version": "7.1",
                "$top": 100,
            },
        )

        teams = result.get("value", [])

        return {
            "count": len(teams),
            "teams": [
                {
                    "id": team.get("id"),
                    "name": team.get("name"),
                    "description": team.get("description"),
                    "url": team.get("url"),
                }
                for team in teams
            ],
        }
    finally:
        await client.close()


async def list_iterations() -> dict:
    """List iteration paths for the configured Azure DevOps project."""

    from app.auth.config import get_azure_devops_settings

    settings = get_azure_devops_settings()
    client = AzureDevOpsClient()

    try:
        result = await client.get(
            f"/{settings.project}/_apis/work/teamsettings/iterations",
            {"api-version": "7.1"},
        )

        iterations = result.get("value", [])

        return {
            "count": len(iterations),
            "iterations": [
                {
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "path": item.get("path"),
                    "start_date": item.get("attributes", {}).get("startDate"),
                    "finish_date": item.get("attributes", {}).get("finishDate"),
                    "time_frame": item.get("attributes", {}).get("timeFrame"),
                }
                for item in iterations
            ],
        }
    finally:
        await client.close()


async def get_work_item_types() -> dict:
    """Get work item types, states and transitions."""

    from urllib.parse import quote

    from app.azure_devops.client import AzureDevOpsClient

    client = AzureDevOpsClient()

    try:
        data = await client.get(
            "/_apis/wit/workitemtypes",
            params={"api-version": "7.1"},
        )

        work_item_types = []

        for item in data.get("value", []):
            name = item.get("name")

            if not name:
                continue

            encoded_type = quote(name, safe="")

            details = await client.get(
                f"/_apis/wit/workitemtypes/{encoded_type}",
                params={"api-version": "7.1"},
            )

            work_item_types.append(
                {
                    "name": name,
                    "description": item.get("description"),
                    "color": item.get("color"),
                    "is_disabled": item.get("isDisabled", False),
                    "states": details.get("states", []),
                    "transitions": details.get("transitions", {}),
                    "url": details.get("url"),
                }
            )

        return {
            "count": len(work_item_types),
            "work_item_types": work_item_types,
        }

    finally:
        await client.close()
