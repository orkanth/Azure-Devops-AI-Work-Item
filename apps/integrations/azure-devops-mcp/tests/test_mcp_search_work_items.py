import asyncio
from fastmcp import Client


async def main():
    async with Client("http://127.0.0.1:8002/mcp") as client:
        result = await client.call_tool(
            "azure_search_work_items",
            {
                "work_item_type": "Task",
                "search_text": "FastMCP Integration Test - Create Work Item - 2026-12-09",
                "page": 1,
                "page_size": 10,
                "sort_by": "id",
                "sort_order": "DESC",
            },
        )

        print("\nMCP SEARCH WORK ITEMS RESULT:\n")
        print(result)

        if result.is_error:
            print("\nFAILED: Search returned an error.")
        else:
            print("\nSUCCESS: Search tool executed.")


if __name__ == "__main__":
    asyncio.run(main())
