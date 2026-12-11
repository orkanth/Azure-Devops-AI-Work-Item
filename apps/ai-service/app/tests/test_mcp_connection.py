import asyncio
from unittest import result
from langchain_mcp_adapters.client import MultiServerMCPClient
from datetime import datetime


async def main():
    client = MultiServerMCPClient(
        {
            "azure_devops": {
                "transport": "streamable_http",
                "url": "http://127.0.0.1:8002/mcp",
            }
        }
    )

    tools = await client.get_tools()

    print("\nAvailable MCP Tools:")
    for tool in tools:
        print(f"- {tool.name}")

    # 1. MCP health check
    status_tool = next(
        (tool for tool in tools if tool.name == "server_status"),
        None,
    )

    if status_tool is None:
        raise RuntimeError("server_status tool not found")

    health = await status_tool.ainvoke({})

    print("\nAzure DevOps MCP Health Check:")
    print(health)

    # # 2. Azure DevOps project-list test
    # projects_tool = next(
    #     (tool for tool in tools if tool.name == "azure_list_projects"),
    #     None,
    # )

    # if projects_tool is None:
    #     raise RuntimeError("azure_list_projects tool not found")

    # projects = await projects_tool.ainvoke({})

    # print("\nAzure DevOps Projects:")
    # print(projects)
    # get_tool = next(
    #     (tool for tool in tools if tool.name == "azure_get_work_item"),
    #     None,
    # )

    # if get_tool is None:
    #     raise RuntimeError("azure_get_work_item not found")

    # work_item = await get_tool.ainvoke({"work_item_id": 216})

    # print("\nAzure DevOps Work Item:")
    # print(work_item)

    # update_tool = next(
    #     (tool for tool in tools if tool.name == "azure_update_work_item"),
    #     None,
    # )

    # if update_tool is None:
    #     raise RuntimeError("azure_update_work_item not found")

    # print("\nUpdating Work Item #216...")

    # update_result = await update_tool.ainvoke(
    #     {
    #         "work_item_id": 216,
    #         "title": "Execute Acceptance Validation - MCP Update Test",
    #         "description": "Updated successfully through the Azure DevOps FastMCP update tool.",
    #         "priority": "Low",
    #     }
    # )

    # print("\nUpdate Result:")
    # print(update_result)

    # updated_item = await get_tool.ainvoke({"work_item_id": 216})

    # print("\nVerified Updated Work Item:")
    # print(updated_item)

    # delete_tool = next(
    #     (tool for tool in tools if tool.name == "azure_delete_work_item"),
    #     None,
    # )

    # if delete_tool is None:
    #     raise RuntimeError("azure_delete_work_item tool not found")

    # delete_result = await delete_tool.ainvoke(
    #     {
    #         "work_item_id": 259,
    #         "confirm": False,
    #     }
    # )

    # print("\nDelete Confirmation Test:")
    # print(delete_result)

    # bulk_delete_tool = next(
    #     (tool for tool in tools if tool.name == "azure_bulk_delete_work_items"),
    #     None,
    # )

    # if bulk_delete_tool is None:
    #     raise RuntimeError("Bulk delete tool not found")

    # work_item_ids = [261, 260, 258]

    # bulk_delete_result = await bulk_delete_tool.ainvoke(
    #     {
    #         "work_item_ids": work_item_ids,
    #         "confirm": False,
    #     }
    # )

    # print("\nBulk Delete Result:")
    # print(bulk_delete_result)

    # result = await tools_by_name["azure_search_users"].ainvoke({"query": "R"})
    # print("by name user result:")
    # print(result)

    # result = await tools_by_name["azure_search_users"].ainvoke({"query": "avi"})
    # print(result)

    # result = await tools_by_name["azure_resolve_user"].ainvoke({"query": "R"})
    # print(result)
    # result = await tools_by_name["azure_search_users"].ainvoke(
    #     {"query": "orevathi@gmail.com"}
    # )
    # print("email user result:")
    # print(result)

    # result = await tools_by_name["azure_resolve_user"].ainvoke({"query": "Revathi"})
    # print("Resolve a unique user result:")
    # print(result)

    tools_by_name = {tool.name: tool for tool in tools}

    # result = await tools_by_name["azure_get_work_item_states"].ainvoke(
    #     {"work_item_type": "Task"}
    # )

    # print(result)

    # tools_by_name = {tool.name: tool for tool in tools}

    # # Test 1: Exact title search
    # result = await tools_by_name["azure_find_work_items_by_title"].ainvoke(
    #     {"title": "Display company description on job postings"}
    # )
    # print("\nTITLE SEARCH:")
    # print(result)

    # # Test 2: Tag search
    # result = await tools_by_name["azure_find_work_item_ids_by_tag"].ainvoke(
    #     {
    #         "tag": "Requested Initiative",
    #         "work_item_type": "Epic",
    #     }
    # )
    # print("\nTAG SEARCH:")
    # print(result)

    # # Test 2: Tag search
    # result = await tools_by_name["azure_find_work_item_ids_by_tag"].ainvoke(
    #     {
    #         "tag": "Add Additional Information field",
    #         "work_item_type": "Task",
    #     }
    # )
    # print("\nTAG SEARCH:")
    # print(result)

    # result = await tools_by_name["azure_get_work_item"].ainvoke({"work_item_id": 255})
    # print("\nWORK ITEM #255:")
    # print(result)

    # result = await tools_by_name["azure_find_work_item_ids_by_tag"].ainvoke(
    #     {
    #         "tag": "DevFlowIdentity-d9461844b06298f50f358936",
    #         "work_item_type": "Task",
    #     }
    # )
    # print(result)

    result = await tools_by_name["azure_get_work_item_counts"].ainvoke({})

    print("\nWORK ITEM COUNTS:")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
