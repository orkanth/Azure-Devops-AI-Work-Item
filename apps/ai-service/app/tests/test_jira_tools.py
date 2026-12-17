import asyncio
import os

from app.services.nestjs_client import nestjs_client


async def main():
    access_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOjMsImVtYWlsIjoiamlyYUB3b3JrYnJpZGdlLmFpIiwicm9sZSI6InVzZXIiLCJwcm92aWRlcnMiOlsiamlyYSJdLCJpYXQiOjE3OTc0MTUyMjgsImV4cCI6MTc5NzQ0NDAyOH0.XNNC_VCnX1Lsg-vEtiQB5BIbTOTjfhULHWCTxTO9A_Y"

    if not access_token:
        raise RuntimeError("TEST_JWT_TOKEN is not configured.")

    token = nestjs_client.set_authorization(f"Bearer {access_token}")

    try:
        print("Testing Python → NestJS → Jira MCP...")

        tools = await nestjs_client.list_jira_tools()
        print(f"Available Jira tools: {len(tools)}")

        project = await nestjs_client.call_jira_tool(
            "jira_get_project",
            {"project_key": "KAN"},
        )

        print("Jira project result:")
        print(project)

        print("\nTesting Jira user search...")

        users = await nestjs_client.call_jira_tool(
            "jira_search_users",
            {
                "query": "Ravi",
                "max_results": 10,
            },
        )

        print("Jira user search result:")
        print(users)

        print("\nTesting Jira issue assignment...")

        issue_key = "KAN-8"

        # 1. Read the issue before updating it
        before = await nestjs_client.call_jira_tool(
            "jira_get_issue",
            {"issue_key": issue_key},
        )
        print("Issue before assignment:")
        print(before)

        # 2. Find the Jira user
        users = await nestjs_client.call_jira_tool(
            "jira_search_users",
            {"query": "orkanth@gmail.com"},
        )

        if not users.get("users"):
            raise RuntimeError("Jira user not found.")

        account_id = users["users"][0]["account_id"]

        # 3. Assign the issue
        result = await nestjs_client.call_jira_tool(
            "jira_update_issue",
            {
                "issue_key": issue_key,
                "assignee_account_id": account_id,
            },
        )
        print("Assignment result:")
        print(result)

        # 4. Verify the updated issue
        after = await nestjs_client.call_jira_tool(
            "jira_get_issue",
            {"issue_key": issue_key},
        )
        print("Issue after assignment:")
        print(after)

    finally:
        nestjs_client.reset_authorization(token)


if __name__ == "__main__":
    asyncio.run(main())
