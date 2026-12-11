import asyncio
from fastmcp import Client


async def main():
    async with Client("http://127.0.0.1:8002/mcp") as client:
        tools = await client.list_tools()

        search_tool = next(
            (tool for tool in tools if tool.name == "azure_search_work_items"),
            None,
        )

        if search_tool:
            print("\nSearch Tool Input Schema:\n")
            print(search_tool.input_schema)
        else:
            print("ERROR: azure_search_work_items not registered.")


if __name__ == "__main__":
    asyncio.run(main())
