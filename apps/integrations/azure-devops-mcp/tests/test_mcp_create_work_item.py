import asyncio
from fastmcp import Client


async def main():
    async with Client("http://127.0.0.1:8002/mcp") as client:

        result = await client.call_tool(
            "azure_create_work_item",
            {
                "work_item_type": "Task",
                "title": "FastMCP Integration Test - Create Work Item - 2026-12-09",
                "description": (
                    "Verify that the FastMCP server can create an Azure DevOps "
                    "work item through the azure_create_work_item tool."
                ),
            },
        )

        print("\nMCP CREATE WORK ITEM RESULT:\n")
        print(result)

        if result.is_error:
            print("\nFAILED: MCP returned an error.")
        else:
            print("\nSUCCESS: MCP tool executed without an MCP error.")


if __name__ == "__main__":
    asyncio.run(main())
