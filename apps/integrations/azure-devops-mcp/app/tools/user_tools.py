from urllib.parse import urlparse
from app.auth.config import get_azure_devops_settings

from app.azure_devops.client import AzureDevOpsClient

GRAPH_API_VERSION = "7.1-preview.1"


def _normalise(value: str | None) -> str:
    return (value or "").strip().casefold()


def _map_user(user: dict, matched_by: str | None = None) -> dict:
    result = {
        "display_name": user.get("displayName"),
        "email": user.get("mailAddress"),
        "principal_name": user.get("principalName"),
        "descriptor": user.get("descriptor"),
        "origin": user.get("origin"),
        "origin_id": user.get("originId"),
    }

    if matched_by:
        result["matched_by"] = matched_by

    return result


async def search_users(query: str) -> dict:
    """
    Search Azure DevOps users by display name, email or principal name.
    Exact matches are prioritised over partial matches.
    """
    query = query.strip()

    if not query:
        raise ValueError("User search query cannot be empty.")

    settings = get_azure_devops_settings()
    organization = get_organization_name(settings)

    url = f"https://vssps.dev.azure.com/{organization}" "/_apis/graph/users"

    client = AzureDevOpsClient()

    try:
        response = await client.get(
            url,
            params={"api-version": GRAPH_API_VERSION},
        )
    finally:
        await client.close()

    users = response.get("value", [])
    search_term = _normalise(query)

    searchable_fields = (
        ("display_name", "displayName"),
        ("email", "mailAddress"),
        ("principal_name", "principalName"),
    )

    exact_matches = []
    partial_matches = []

    for user in users:
        matched_by = None
        exact = False

        for field_name, api_field in searchable_fields:
            value = _normalise(user.get(api_field))

            if not value:
                continue

            if value == search_term:
                matched_by = field_name
                exact = True
                break

            if search_term in value:
                matched_by = field_name

        if exact:
            exact_matches.append(_map_user(user, matched_by))
        elif matched_by:
            partial_matches.append(_map_user(user, matched_by))

    matches = exact_matches if exact_matches else partial_matches

    return {
        "query": query,
        "match_type": (
            "exact" if exact_matches else ("partial" if partial_matches else "none")
        ),
        "count": len(matches),
        "users": matches,
    }


async def list_users() -> dict:
    """
    List all Azure DevOps users.
    Used to resolve user email addresses and principal names
    into display names.
    """
    settings = get_azure_devops_settings()

    # Extract the normalized organization URL.
    # Example: https://dev.azure.com/Koundeep -> Koundeep
    organization = get_organization_name(settings)

    url = f"https://vssps.dev.azure.com/{organization}" "/_apis/graph/users"

    client = AzureDevOpsClient()

    try:
        response = await client.get(
            url,
            params={"api-version": GRAPH_API_VERSION},
        )
    finally:
        await client.close()

    users = response.get("value", [])

    return {
        "count": len(users),
        "users": [_map_user(user) for user in users],
    }


async def resolve_user(query: str) -> dict:
    """
    Resolve a user only when there is exactly one match.
    Reject missing or ambiguous identities.
    """
    result = await search_users(query)
    users = result["users"]

    if not users:
        raise ValueError(f"No Azure DevOps user found matching '{query}'.")

    if len(users) > 1:
        candidates = [
            {
                "display_name": user["display_name"],
                "email": user["email"],
                "principal_name": user["principal_name"],
            }
            for user in users
        ]

        raise ValueError(
            f"Ambiguous user '{query}'. "
            f"Please select one of these users: {candidates}"
        )

    return users[0]


def get_organization_name(settings) -> str:
    """
    Extract the Azure DevOps organization name from configuration.
    Supports both a full URL and a plain organization name.
    """
    value = settings.base_url.strip().rstrip("/")

    if value.startswith(("https://", "http://")):
        return urlparse(value).path.strip("/").split("/")[0]

    return value
