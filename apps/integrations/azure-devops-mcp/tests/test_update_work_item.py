import asyncio
import json

from fastmcp import Client

MCP_SERVER_URL = "http://127.0.0.1:8002/mcp"


async def main():
    async with Client(MCP_SERVER_URL) as client:
        # Check that the update tool is registered.
        tools = await client.list_tools()
        tool_names = [tool.name for tool in tools]

        if "azure_update_work_item" not in tool_names:
            raise RuntimeError(
                "azure_update_work_item is not registered on the MCP server."
            )

        print("Update tool found. Calling MCP tool...")

        result = await client.call_tool(
            "azure_update_work_item",
            {
                "work_item_id": 262,
                "description": (
                    "Updated through WorkBridge AI Azure DevOps MCP integration."
                ),
            },
        )

        print("\nUpdate result:")
        print(result)


if __name__ == "__main__":
    asyncio.run(main())
