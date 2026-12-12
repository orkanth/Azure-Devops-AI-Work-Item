import asyncio
from fastmcp import Client


async def main():
    async with Client("http://127.0.0.1:8002/mcp") as client:
        tools = await client.list_tools()

        print("\n--- TEST 1: SERVER STATUS ---")
        try:
            result = await client.call_tool("server_status", {})
            print(result)
        except Exception as e:
            print(f"ERROR: {type(e).__name__}: {e}")

        print("\n--- TEST 2: GET WORK ITEM 265 ---")
        try:
            result = await client.call_tool(
                "azure_get_work_item",
                {"work_item_id": 265},
            )
            print(result)
        except Exception as e:
            print(f"ERROR: {type(e).__name__}: {e}")

        print("\n--- TEST 3: SEARCH ACTIVE WORK ITEMS ---")
        try:
            result = await client.call_tool(
                "azure_search_work_items",
                {
                    "state": "Active",
                    "page": 1,
                    "page_size": 20,
                    "sort_by": "id",
                    "sort_order": "DESC",
                },
            )
            print(result)
        except Exception as e:
            print(f"ERROR: {type(e).__name__}: {e}")

        print("\nRegistered Azure DevOps MCP Tools:\n")

        for tool in tools:
            print(f"- {tool.name}")

        print(f"\nTotal registered tools: {len(tools)}")

        expected_tools = {
            "azure_list_projects",
            "azure_list_teams",
            "azure_list_iterations",
            "azure_get_work_item_types",
            "azure_search_work_items",
            "azure_get_work_item",
            "azure_create_work_item",
            "azure_update_work_item",
            "azure_delete_work_item",
            "azure_bulk_delete_work_items",
            "azure_search_users",
            "azure_resolve_user",
            "azure_get_work_item_states",
            "azure_find_work_items_by_title",
            "azure_find_work_item_ids_by_tag",
            "azure_get_work_item_counts",
            "azure_list_users",
            "server_status",
        }

        discovered_tools = {tool.name for tool in tools}
        missing = expected_tools - discovered_tools

        if missing:
            print("\nMissing tools:", missing)
        else:
            print("\nSUCCESS: All expected tools registered!")

        # Inspect schemas required for retrieval testing
        inspect_tools = [
            "server_status",
            "azure_get_work_item",
            "azure_search_work_items",
        ]

        print("\n\nRetrieval Tool Input Schemas:")

        for tool_name in inspect_tools:
            tool = next(
                (t for t in tools if t.name == tool_name),
                None,
            )

            if tool:
                print(f"\n--- {tool.name} ---")
                print(tool.input_schema)
            else:
                print(f"\nMISSING TOOL: {tool_name}")


async def test_retrieval():
    async with Client("http://127.0.0.1:8002/mcp") as client:

        # Test 1: Server status
        print("\n--- SERVER STATUS ---")
        result = await client.call_tool("server_status", {})
        print(result)

        # Test 2: Search active work items
        print("\n--- ACTIVE WORK ITEMS ---")
        result = await client.call_tool(
            "azure_search_work_items",
            {
                "state": "Active",
                "page": 1,
                "page_size": 20,
                "sort_by": "id",
                "sort_order": "DESC",
            },
        )
        print(result)

    # Test 1: Retrieve work item 265
    print("\n--- GET WORK ITEM 265 ---")

    try:
        result = await client.call_tool(
            "azure_get_work_item",
            {"work_item_id": 265},
        )
        print(result)
    except Exception as e:
        print(f"GET WORK ITEM ERROR: {type(e).__name__}: {e}")

    # Test 2: Search active work items
    print("\n--- SEARCH ACTIVE WORK ITEMS ---")

    try:
        result = await client.call_tool(
            "azure_search_work_items",
            {
                "state": "Active",
                "page": 1,
                "page_size": 20,
                "sort_by": "id",
                "sort_order": "DESC",
            },
        )
        print(result)
    except Exception as e:
        print(f"SEARCH WORK ITEMS ERROR: {type(e).__name__}: {e}")


if __name__ == "__main__":
    asyncio.run(main())
