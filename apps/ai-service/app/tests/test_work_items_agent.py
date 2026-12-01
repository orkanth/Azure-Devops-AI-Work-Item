from unittest.mock import AsyncMock, MagicMock

import pytest

from langchain_core.messages import AIMessage, HumanMessage
from app.agents.work_items.agent import WorkItemsAgent, WorkItemRequest
from app.graph.workflow import build_workflow
from app.graph.nodes import create_graph_nodes


@pytest.mark.asyncio
async def test_work_items_agent_receives_conversation_history():
    # Arrange: create mocked LLM
    llm = MagicMock()
    structured_llm = MagicMock()

    llm.with_structured_output.return_value = structured_llm

    structured_llm.ainvoke = AsyncMock(
        return_value=WorkItemRequest(
            intent="list",
            assignee_name="Revathi",
            priority=2,
        )
    )

    # Arrange: create mocked tools
    get_users_tool = MagicMock()
    get_users_tool.name = "get_users"
    get_users_tool.ainvoke = AsyncMock(
        return_value=[
            {
                "displayName": "Revathi",
                "email": "revathi@example.com",
            }
        ]
    )

    get_work_items_tool = MagicMock()
    get_work_items_tool.name = "get_work_items"
    get_work_items_tool.ainvoke = AsyncMock(return_value=[])

    get_work_item_by_id_tool = MagicMock()
    get_work_item_by_id_tool.name = "get_work_item_by_id"
    get_work_item_by_id_tool.ainvoke = AsyncMock(return_value={})

    assign_work_item_tool = MagicMock()
    assign_work_item_tool.name = "assign_work_item"
    assign_work_item_tool.ainvoke = AsyncMock(return_value={"status": "success"})

    delete_work_item_tool = MagicMock()
    delete_work_item_tool.name = "delete_work_item"
    delete_work_item_tool.ainvoke = AsyncMock(
        return_value={
            "id": 172,
            "deleted": True,
            "message": "Work item #172 moved to Azure DevOps Recycle Bin.",
        }
    )

    agent = WorkItemsAgent(
        llm=llm,
        tools=[
            get_users_tool,
            get_work_items_tool,
            get_work_item_by_id_tool,
            assign_work_item_tool,
            delete_work_item_tool,
        ],
    )

    history = [
        HumanMessage(content="Show Ravi's tasks"),
        AIMessage(content="Here are Ravi's tasks."),
    ]

    # Act
    result = await agent.execute(
        question="Show Revathi's high-priority tasks",
        messages=history,
    )

    # Assert: conversation reaches the structured LLM
    sent_messages = structured_llm.ainvoke.call_args.args[0]

    assert sent_messages[1].content == "Show Ravi's tasks"
    assert sent_messages[2].content == "Here are Ravi's tasks."
    assert sent_messages[3].content == ("Show Revathi's high-priority tasks")

    # Assert: current request overrides previous assignee
    assert result["assignee_name"] == "Revathi"
    assert result["filters"]["priority"] == 2
    assert result["filters"]["assigned_to"] == "revathi@example.com"


@pytest.mark.asyncio
async def test_delete_request_creates_preview_without_deleting():
    llm = MagicMock()
    structured_llm = MagicMock()

    llm.with_structured_output.return_value = structured_llm
    structured_llm.ainvoke = AsyncMock(
        return_value=WorkItemRequest(
            intent="delete",
            work_item_id=172,
        )
    )

    def make_tool(name, result):
        tool = MagicMock()
        tool.name = name
        tool.ainvoke = AsyncMock(return_value=result)
        return tool

    work_item = {
        "id": 172,
        "title": "Ravi work",
        "type": "Task",
        "state": "New",
        "url": "https://dev.azure.com/example/workitems/edit/172",
    }

    get_users_tool = make_tool("get_users", [])
    get_work_items_tool = make_tool("get_work_items", [])
    get_work_item_by_id_tool = make_tool(
        "get_work_item_by_id",
        work_item,
    )
    assign_work_item_tool = make_tool("assign_work_item", {})
    delete_work_item_tool = make_tool(
        "delete_work_item",
        {"id": 172, "deleted": True},
    )

    agent = WorkItemsAgent(
        llm=llm,
        tools=[
            get_users_tool,
            get_work_items_tool,
            get_work_item_by_id_tool,
            assign_work_item_tool,
            delete_work_item_tool,
        ],
    )

    result = await agent(
        {
            "question": "Delete #172",
            "messages": [],
        }
    )

    assert result["status"] == "needs_confirmation"
    assert result["work_item_intent"] == "delete"

    assert result["pending_operation"]["operation"] == "delete"
    assert result["pending_operation"]["work_item_id"] == 172
    assert result["pending_operation"]["title"] == "Ravi work"

    get_work_item_by_id_tool.ainvoke.assert_awaited_once_with({"work_item_id": 172})

    delete_work_item_tool.ainvoke.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirmed_delete_executes_once_and_verifies_404():
    llm = MagicMock()
    llm.with_structured_output.return_value = MagicMock()

    def make_tool(name, result):
        tool = MagicMock()
        tool.name = name
        tool.ainvoke = AsyncMock(return_value=result)
        return tool

    delete_work_item_tool = make_tool(
        "delete_work_item",
        {
            "id": 172,
            "deleted": True,
            "message": "Work item #172 moved to Recycle Bin.",
        },
    )

    get_work_item_by_id_tool = make_tool(
        "get_work_item_by_id",
        {
            "status": "error",
            "status_code": 404,
            "message": "Work item 172 not found",
        },
    )

    agent = WorkItemsAgent(
        llm=llm,
        tools=[
            make_tool("get_users", []),
            make_tool("get_work_items", []),
            get_work_item_by_id_tool,
            make_tool("assign_work_item", {}),
            delete_work_item_tool,
        ],
    )

    result = await agent(
        {
            "question": "CONFIRM DELETE #172",
            "confirmation_action": "confirm",
            "pending_operation": {
                "operation": "delete",
                "work_item_id": 172,
                "title": "Ravi work",
                "type": "Task",
            },
        }
    )

    assert result["status"] == "success"

    assert "verified" in result["agent_response"].lower()

    delete_work_item_tool.ainvoke.assert_awaited_once_with({"work_item_id": 172})

    get_work_item_by_id_tool.ainvoke.assert_awaited_once_with({"work_item_id": 172})

    assert result["pending_operation"] is None
    assert result["confirmation_action"] is None


@pytest.mark.asyncio
async def test_delete_confirmation_flow_uses_checkpointed_pending_operation():
    llm = MagicMock()
    structured_llm = MagicMock()

    llm.with_structured_output.return_value = structured_llm
    structured_llm.ainvoke = AsyncMock(
        side_effect=[
            WorkItemRequest(intent="delete", work_item_id=172),
            WorkItemRequest(intent="other"),
        ]
    )

    def make_tool(name, result=None, side_effect=None):
        tool = MagicMock()
        tool.name = name
        tool.ainvoke = AsyncMock(
            return_value=result,
            side_effect=side_effect,
        )
        return tool

    work_item = {
        "id": 172,
        "title": "Ravi work",
        "type": "Task",
        "state": "New",
        "url": "https://dev.azure.com/example/workitems/edit/172",
    }

    get_work_item_by_id_tool = make_tool(
        "get_work_item_by_id",
        side_effect=[
            work_item,
            {
                "status": "error",
                "status_code": 404,
                "message": "Work item 172 not found",
            },
        ],
    )

    delete_work_item_tool = make_tool(
        "delete_work_item",
        {
            "id": 172,
            "deleted": True,
            "message": "Work item moved to Recycle Bin.",
        },
    )

    agent = WorkItemsAgent(
        llm=llm,
        tools=[
            make_tool("get_users", []),
            make_tool("get_work_items", []),
            get_work_item_by_id_tool,
            make_tool("assign_work_item", {}),
            delete_work_item_tool,
        ],
    )

    class MockSupervisor:
        async def __call__(self, state):
            return {
                "next_agent": "work_items",
                "intent": "work_items",
                "status": "routing",
                "error": None,
            }

    class MockUsersAgent:
        async def __call__(self, state):
            return {"status": "success", "agent_response": ""}

    class MockRagAgent:
        async def answer_question(self, question, project_id):
            return {"answer": "Mock answer.", "sources": []}

    workflow = build_workflow(
        supervisor_agent=MockSupervisor(),
        work_items_agent=agent,
        users_agent=MockUsersAgent(),
        rag_agent=MockRagAgent(),
    )

    config = {
        "configurable": {
            "thread_id": "delete-confirmation-flow-test",
        }
    }

    # 1. Request deletion and create preview.
    preview = await workflow.ainvoke(
        {"question": "Delete #172"},
        config=config,
    )

    assert preview["status"] == "needs_confirmation"
    assert preview["pending_operation"]["work_item_id"] == 172
    delete_work_item_tool.ainvoke.assert_not_awaited()

    # 2. Generic YES must not execute deletion.
    # 2. Natural-language YES confirms the pending deletion.
    confirmed = await workflow.ainvoke(
        {"question": "YES"},
        config=config,
    )

    assert confirmed["status"] == "success"
    assert confirmed.get("pending_operation") is None
    delete_work_item_tool.ainvoke.assert_awaited_once()

    assert confirmed["pending_operation"] is None

    delete_work_item_tool.ainvoke.assert_awaited_once_with({"work_item_id": 172})

    assert get_work_item_by_id_tool.ainvoke.await_count == 2


@pytest.mark.asyncio
async def test_wrong_delete_confirmation_does_not_execute():
    class MockSupervisor:
        async def __call__(self, state):
            question = state.get("question", "").strip().casefold()
            pending = state.get("pending_operation")

            if (
                isinstance(pending, dict)
                and pending.get("operation") == "delete"
                and question in {"yes", "confirm", "delete"}
            ):
                return {
                    "next_agent": "work_items",
                    "intent": "work_items",
                    "status": "routing",
                    "confirmation_action": "confirm",
                    "error": None,
                }

            return {
                "next_agent": "work_items",
                "intent": "work_items",
                "status": "routing",
                "error": None,
            }

    nodes = create_graph_nodes(
        supervisor_agent=MockSupervisor(),
        work_items_agent=None,
        users_agent=None,
        rag_agent=None,
    )

    result = await nodes["supervisor"](
        {
            "question": "CONFIRM DELETE #171",
            "pending_operation": {
                "operation": "delete",
                "work_item_id": 172,
                "title": "Ravi work",
            },
        }
    )

    assert result["status"] == "needs_clarification"
    assert result.get("confirmation_action") is None
    assert "#172" in result["agent_response"]


@pytest.mark.asyncio
async def test_cancel_delete_clears_pending_operation():
    class MockSupervisor:
        async def __call__(self, state):
            raise AssertionError(
                "Explicit cancellation should be handled before the LLM."
            )

    nodes = create_graph_nodes(
        supervisor_agent=MockSupervisor(),
        work_items_agent=None,
        users_agent=None,
        rag_agent=None,
    )

    result = await nodes["supervisor"](
        {
            "question": "CANCEL DELETE #172",
            "pending_operation": {
                "operation": "delete",
                "work_item_id": 172,
                "title": "Ravi work",
            },
        }
    )

    assert result["status"] == "needs_clarification"
    assert result["pending_operation"] is None
    assert result["confirmation_action"] is None
    assert "cancelled" in result["agent_response"].lower()


@pytest.mark.asyncio
async def test_cancelled_deletion_is_cleared_from_checkpoint():
    class MockSupervisor:
        async def __call__(self, state):
            return {
                "next_agent": "work_items",
                "intent": "work_items",
                "status": "routing",
                "error": None,
            }

    class MockWorkItemsAgent:
        async def __call__(self, state):
            return {
                "status": "needs_confirmation",
                "work_item_intent": "delete",
                "agent_response": "Please confirm deletion of #172.",
                "pending_operation": {
                    "operation": "delete",
                    "work_item_id": 172,
                    "title": "Ravi work",
                },
            }

    class MockUsersAgent:
        async def __call__(self, state):
            return {"status": "success", "agent_response": ""}

    class MockRagAgent:
        async def answer_question(self, question, project_id):
            return {"answer": "Mock answer.", "sources": []}

    workflow = build_workflow(
        supervisor_agent=MockSupervisor(),
        work_items_agent=MockWorkItemsAgent(),
        users_agent=MockUsersAgent(),
        rag_agent=MockRagAgent(),
    )

    config = {
        "configurable": {
            "thread_id": "delete-cancellation-test",
        }
    }

    # 1. Create a pending deletion.
    preview = await workflow.ainvoke(
        {"question": "Delete #172"},
        config=config,
    )

    assert preview["pending_operation"]["work_item_id"] == 172

    # 2. Cancel the pending deletion.
    cancelled = await workflow.ainvoke(
        {"question": "CANCEL DELETE #172"},
        config=config,
    )

    assert cancelled["status"] == "needs_clarification"
    assert cancelled["pending_operation"] is None
    assert cancelled["confirmation_action"] is None

    # 3. Verify that the checkpoint no longer contains the deletion.
    checkpoint = await workflow.aget_state(config)

    assert checkpoint.values["pending_operation"] is None

    # 4. A later confirmation must not recover the cancelled operation.
    confirmation = await workflow.ainvoke(
        {"question": "CONFIRM DELETE #172"},
        config=config,
    )

    assert confirmation["status"] == "needs_clarification"
    assert confirmation["pending_operation"] is None


@pytest.mark.asyncio
async def test_bulk_confirmed_delete_executes_and_verifies_all_items():
    llm = MagicMock()
    llm.with_structured_output.return_value = MagicMock()

    def make_tool(name, side_effect):
        tool = MagicMock()
        tool.name = name
        tool.ainvoke = AsyncMock(side_effect=side_effect)
        return tool

    delete_tool = make_tool(
        "delete_work_item",
        [
            {"id": 172, "deleted": True},
            {"id": 155, "deleted": True},
        ],
    )

    get_tool = make_tool(
        "get_work_item_by_id",
        [
            {"status": "error", "status_code": 404},
            {"status": "error", "status_code": 404},
        ],
    )

    agent = WorkItemsAgent(
        llm=llm,
        tools=[
            make_tool("get_users", []),
            make_tool("get_work_items", []),
            get_tool,
            make_tool("assign_work_item", []),
            delete_tool,
        ],
    )

    result = await agent(
        {
            "confirmation_action": "confirm",
            "pending_operation": {
                "operation": "delete",
                "work_item_ids": [172, 155],
                "items": [
                    {"work_item_id": 172, "title": "Task A"},
                    {"work_item_id": 155, "title": "Task B"},
                ],
            },
        }
    )

    assert result["status"] == "success"
    assert result["deleted_ids"] == [172, 155]
    assert result["failed_ids"] == []
    assert result["total_deleted"] == 2
    assert result["total_failed"] == 0

    assert delete_tool.ainvoke.await_count == 2
    assert get_tool.ainvoke.await_count == 2

    delete_tool.ainvoke.assert_any_await({"work_item_id": 172})
    delete_tool.ainvoke.assert_any_await({"work_item_id": 155})


@pytest.mark.asyncio
async def test_bulk_confirmed_delete_continues_after_failure():
    llm = MagicMock()
    llm.with_structured_output.return_value = MagicMock()

    def make_tool(name, side_effect):
        tool = MagicMock()
        tool.name = name
        tool.ainvoke = AsyncMock(side_effect=side_effect)
        return tool

    delete_tool = make_tool(
        "delete_work_item",
        [
            {"id": 172, "deleted": True},
            {
                "status": "error",
                "message": "Azure DevOps deletion failed.",
            },
            {"id": 174, "deleted": True},
        ],
    )

    get_tool = make_tool(
        "get_work_item_by_id",
        [
            {"status": "error", "status_code": 404},
            {"status": "error", "status_code": 404},
        ],
    )

    agent = WorkItemsAgent(
        llm=llm,
        tools=[
            make_tool("get_users", []),
            make_tool("get_work_items", []),
            get_tool,
            make_tool("assign_work_item", []),
            delete_tool,
        ],
    )

    result = await agent(
        {
            "confirmation_action": "confirm",
            "pending_operation": {
                "operation": "delete",
                "work_item_ids": [172, 173, 174],
                "items": [
                    {"work_item_id": 172, "title": "Task A"},
                    {"work_item_id": 173, "title": "Task B"},
                    {"work_item_id": 174, "title": "Task C"},
                ],
            },
        }
    )

    assert result["status"] == "error"
    assert result["deleted_ids"] == [172, 174]
    assert result["failed_ids"] == [173]
    assert result["total_deleted"] == 2
    assert result["total_failed"] == 1

    # All three deletion attempts must happen.
    assert delete_tool.ainvoke.await_count == 3

    # Only successfully submitted deletions are verified.
    assert get_tool.ainvoke.await_count == 2

    assert "173" in result["agent_response"]


@pytest.mark.asyncio
async def test_bulk_confirmed_delete_reports_verification_failure():
    llm = MagicMock()
    llm.with_structured_output.return_value = MagicMock()

    def make_tool(name, result):
        tool = MagicMock()
        tool.name = name
        tool.ainvoke = AsyncMock(return_value=result)
        return tool

    delete_tool = make_tool(
        "delete_work_item",
        {"id": 172, "deleted": True},
    )

    get_tool = make_tool(
        "get_work_item_by_id",
        {
            "id": 172,
            "title": "Task A",
            "type": "Task",
        },
    )

    agent = WorkItemsAgent(
        llm=llm,
        tools=[
            make_tool("get_users", []),
            make_tool("get_work_items", []),
            get_tool,
            make_tool("assign_work_item", []),
            delete_tool,
        ],
    )

    result = await agent(
        {
            "confirmation_action": "confirm",
            "pending_operation": {
                "operation": "delete",
                "work_item_ids": [172],
                "items": [
                    {"work_item_id": 172, "title": "Task A"},
                ],
            },
        }
    )

    assert result["status"] == "error"
    assert result["deleted_ids"] == []
    assert result["failed_ids"] == [172]
    assert result["total_failed"] == 1

    delete_tool.ainvoke.assert_awaited_once_with({"work_item_id": 172})
    get_tool.ainvoke.assert_awaited_once_with({"work_item_id": 172})


@pytest.mark.asyncio
async def test_bulk_confirmed_delete_rejects_invalid_pending_ids():
    llm = MagicMock()
    llm.with_structured_output.return_value = MagicMock()

    def make_tool(name):
        tool = MagicMock()
        tool.name = name
        tool.ainvoke = AsyncMock(return_value={})
        return tool

    delete_tool = make_tool("delete_work_item")
    get_tool = make_tool("get_work_item_by_id")

    agent = WorkItemsAgent(
        llm=llm,
        tools=[
            make_tool("get_users"),
            make_tool("get_work_items"),
            get_tool,
            make_tool("assign_work_item"),
            delete_tool,
        ],
    )

    result = await agent(
        {
            "confirmation_action": "confirm",
            "pending_operation": {
                "operation": "delete",
                "work_item_ids": [172, 0],
            },
        }
    )

    assert result["status"] == "error"
    assert result["pending_operation"] is None

    delete_tool.ainvoke.assert_not_awaited()
    get_tool.ainvoke.assert_not_awaited()
