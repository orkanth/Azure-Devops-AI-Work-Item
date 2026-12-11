import asyncio
from fastmcp import Client


async def main():
    async with Client("http://127.0.0.1:8002/mcp") as client:
        result = await client.call_tool(
            "azure_get_work_item",
            {"work_item_id": 261},
        )

        print("\nMCP GET WORK ITEM RESULT:\n")
        print(result)

        if result.is_error:
            print("\nFAILED: Could not retrieve work item.")
        else:
            print("\nSUCCESS: Work item retrieved through MCP.")


if __name__ == "__main__":
    asyncio.run(main())
