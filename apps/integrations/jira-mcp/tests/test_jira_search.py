import asyncio
import json

from fastmcp import Client


async def main():
    async with Client("http://127.0.0.1:8001/mcp") as client:

        # Check registered tools
        tools = await client.list_tools()

        print("\n========== AVAILABLE JIRA TOOLS ==========")
        for tool in tools:
            print(tool.name)

        # # Search Jira issues
        # result = await client.call_tool(
        #     "jira_search_issues",
        #     {
        #         "jql": "project = KAN ORDER BY created DESC",
        #         "max_results": 10,
        #     },
        # )

        # print("\n========== JIRA SEARCH RESULT ==========")
        # print(json.dumps(result.data, indent=2, default=str))
        # print("========================================")

        # issue = await client.call_tool(
        #     "jira_get_issue",
        #     {"issue_key": "KAN-5"},
        # )

        # print("\n========== JIRA GET ISSUE RESULT ==========")
        # print(json.dumps(issue.data, indent=2, default=str))

        # created = await client.call_tool(
        #     "jira_create_issue",
        #     {
        #         "project_key": "KAN",
        #         "summary": "Test Jira MCP issue creation",
        #         "issue_type": "Task",
        #         "description": "Created through WorkBridge AI Jira FastMCP integration.",
        #     },
        # )

        # print("\n========== JIRA CREATE ISSUE RESULT ==========")
        # print(json.dumps(created.data, indent=2, default=str))
        # print("==============================================")

        # result = await client.call_tool(
        #     "jira_update_issue",
        #     {
        #         "issue_key": "KAN-5",
        #         # "summary": "Updated through WorkBridge AI",
        #         # "description": "Updated using the Jira FastMCP integration.",
        #         # "priority": "High",
        #         # "labels": ["workbridge-ai", "mcp-tested"],
        #         "status": "In Progress",
        #     },
        # )

        # print("UPDATE RESULT:")
        # print(result)

        # result = await client.call_tool(
        #     "jira_bulk_delete_issues",
        #     {
        #         "issue_keys": ["KAN-5", "KAN-6"],
        #         "confirm": True,
        #         "send_notification": False,
        #     },
        # )

        # print("BULK DELETE RESULT:")
        # print(result)

        # result = await client.call_tool(
        #     "jira_get_bulk_operation_status",
        #     {
        #         "task_id": "10321",
        #     },
        # )

        # print("BULK OPERATION STATUS:")
        # print(result)

        result = await client.call_tool(
            "jira_delete_issue",
            {
                "issue_key": "KAN-7",
                "confirm": True,
            },
        )

        print("DELETE RESULT:")
        print(result)


if __name__ == "__main__":
    asyncio.run(main())
