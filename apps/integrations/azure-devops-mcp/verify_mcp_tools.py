import asyncio
from fastmcp import Client


async def main():
    async with Client("http://127.0.0.1:8002/mcp") as client:
        tools = await client.list_tools()

        print("\nRegistered Azure DevOps MCP Tools:\n")

        for tool in tools:
            print(f"- {tool.name}")

        expected_tools = {
            "azure_list_projects",
            "azure_list_teams",
            "azure_list_iterations",
            "azure_get_work_item_types",
            "azure_search_work_items",
            "azure_get_work_item",
            "azure_create_work_item",
            "server_status",
        }

        discovered_tools = {tool.name for tool in tools}

        missing = expected_tools - discovered_tools

        if missing:
            print("\nMissing tools:", missing)
        else:
            print("\nSUCCESS: All 8 MCP tools registered!")

        create_tool = next(
            (tool for tool in tools if tool.name == "azure_create_work_item"),
            None,
        )

        if create_tool:
            print("\nCreate Work Item Input Schema:\n")
            print(create_tool.input_schema)


if __name__ == "__main__":
    asyncio.run(main())
