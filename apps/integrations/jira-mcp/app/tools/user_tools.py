from app.jira.client import JiraClient


async def search_users(
    query: str,
    max_results: int = 50,
) -> dict:
    """Search Jira users by name or email."""

    client = JiraClient()

    try:
        users = await client.search_users(
            query=query,
            max_results=max_results,
        )

        return {
            "count": len(users),
            "users": [
                {
                    "account_id": user.get("accountId"),
                    "display_name": user.get("displayName"),
                    "email": user.get("emailAddress"),
                    "active": user.get("active"),
                }
                for user in users
            ],
        }
    finally:
        await client.close()
