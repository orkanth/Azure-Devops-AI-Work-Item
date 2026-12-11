import asyncio

from fastmcp import Client

MCP_SERVER_URL = "http://127.0.0.1:8002/mcp"


async def main():
    async with Client(MCP_SERVER_URL) as client:
        result = await client.call_tool(
            "azure_get_work_item",
            {"work_item_id": 262},
        )

        print("\nGET WORK ITEM RESULT:")
        print(result)


if __name__ == "__main__":
    asyncio.run(main())
