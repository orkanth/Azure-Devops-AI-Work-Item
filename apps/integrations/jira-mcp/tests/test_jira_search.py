import asyncio

from fastmcp import Client


async def main():
    async with Client("http://127.0.0.1:8001/mcp") as client:

        tools = await client.list_tools()

        print("Registered Jira MCP tools:")
        for tool in tools:
            print(tool.name)

        result = await client.call_tool(
            "jira_search_users",
            {
                "query": "Ravi",
                "max_results": 10,
            },
        )

        print("\nJira user search result:")
        print(result)

        result = await client.call_tool(
            "jira_update_issue",
            {
                "issue_key": "KAN-3",
                "assignee_account_id": "557058:f2ee4cc2-5528-4a19-86c6-cdc1c5edf06c",
            },
        )

        print(result)


if __name__ == "__main__":
    asyncio.run(main())
