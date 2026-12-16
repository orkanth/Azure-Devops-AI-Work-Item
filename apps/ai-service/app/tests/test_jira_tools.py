import asyncio
import os

from app.services.nestjs_client import nestjs_client


async def main():
    access_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOjMsImVtYWlsIjoiamlyYUB3b3JrYnJpZGdlLmFpIiwicm9sZSI6InVzZXIiLCJwcm92aWRlcnMiOlsiamlyYSJdLCJpYXQiOjE3OTczNDI3ODMsImV4cCI6MTc5NzM3MTU4M30.9IqyzyT4Ql6N7iqbwzfUsVBQHKzvQQ3Cw0s2Q5JTV3Y"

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

    finally:
        nestjs_client.reset_authorization(token)


if __name__ == "__main__":
    asyncio.run(main())
