import pytest
from unittest.mock import AsyncMock

from app.graph.workflow import build_workflow
from app.graph.nodes import _parse_confirmation_command


def make_test_config(thread_id: str):
    return {
        "configurable": {
            "thread_id": thread_id,
        }
    }


class FakeSupervisor:
    def __init__(self, next_agent, status="routing"):
        self.next_agent = next_agent
        self.status = status

    async def __call__(self, state):
        return {
            "next_agent": self.next_agent,
            "status": self.status,
            "intent": self.next_agent,
        }


class FakeAgent:
    def __init__(self, response):
        self.response = response
        self.call_count = 0

    async def __call__(self, state):
        self.call_count += 1
        return self.response


class FakeRAGAgent:
    def __init__(self):
        self.answer_question = AsyncMock(
            return_value={
                "answer": "Authentication uses JWT.",
                "sources": [{"source": "Source 1"}],
            }
        )


def create_test_workflow(next_agent, status="routing"):
    supervisor = FakeSupervisor(next_agent, status)

    work_items = FakeAgent(
        {
            "status": "success",
            "agent_response": "Work items retrieved.",
        }
    )

    users = FakeAgent(
        {
            "status": "success",
            "agent_response": "Users retrieved.",
        }
    )

    rag = FakeRAGAgent()

    generation = FakeAgent(
        {
            "status": "success",
            "agent_response": "Work-item hierarchy generated.",
        }
    )

    workflow = build_workflow(
        supervisor_agent=supervisor,
        work_items_agent=work_items,
        users_agent=users,
        rag_agent=rag,
        generation_agent=generation,
    )

    return workflow, work_items, users, rag, generation


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("next_agent", "expected_response"),
    [
        ("work_items", "Work items retrieved."),
        ("users", "Users retrieved."),
        ("generation", "Work-item hierarchy generated."),
    ],
)
async def test_specialist_agent_routing(
    next_agent,
    expected_response,
):
    workflow, work_items, users, rag, generation = create_test_workflow(next_agent)

    result = await workflow.ainvoke(
        {
            "question": "Test request",
            "project_id": "AzureDevOpsAI",
        },
        config=make_test_config("routing-test"),
    )

    assert result["agent_response"] == expected_response

    expected_agents = {
        "work_items": work_items,
        "users": users,
        "generation": generation,
    }

    for agent_name, agent in expected_agents.items():
        expected_count = 1 if agent_name == next_agent else 0
        assert agent.call_count == expected_count

    rag.answer_question.assert_not_awaited()


@pytest.mark.asyncio
async def test_rag_routing():
    workflow, work_items, users, rag, generation = create_test_workflow("rag")

    result = await workflow.ainvoke(
        {
            "question": "Explain authentication",
            "project_id": "AzureDevOpsAI",
        },
        config=make_test_config("rag-routing"),
    )

    assert result["agent_response"] == "Authentication uses JWT."
    assert result["sources"] == [{"source": "Source 1"}]

    rag.answer_question.assert_awaited_once_with(
        question="Explain authentication",
        project_id="AzureDevOpsAI",
        document_reference=None,
    )

    assert work_items.call_count == 0
    assert users.call_count == 0
    assert generation.call_count == 0


@pytest.mark.asyncio
async def test_clarification_stops_routing():
    workflow, work_items, users, rag, generation = create_test_workflow(
        "clarification",
        status="needs_clarification",
    )

    result = await workflow.ainvoke(
        {
            "question": "Show me that",
            "project_id": "AzureDevOpsAI",
        },
        config=make_test_config("clarification-routing"),
    )

    assert result["status"] == "needs_clarification"

    assert work_items.call_count == 0
    assert users.call_count == 0
    assert generation.call_count == 0
    rag.answer_question.assert_not_awaited()


@pytest.mark.asyncio
async def test_supervisor_error_stops_routing():
    workflow, work_items, users, rag, generation = create_test_workflow(
        "clarification",
        status="error",
    )

    result = await workflow.ainvoke(
        {
            "question": "Test request",
            "project_id": "AzureDevOpsAI",
        },
        config=make_test_config("supervisor-error"),
    )

    assert result["status"] == "error"

    assert work_items.call_count == 0
    assert users.call_count == 0
    assert generation.call_count == 0
    rag.answer_question.assert_not_awaited()


def make_pending_delete(work_item_id=172):
    return {
        "operation": "delete",
        "work_item_id": work_item_id,
        "title": "Ravi work",
        "type": "Task",
        "state": "New",
        "url": f"https://dev.azure.com/example/workitems/edit/{work_item_id}",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "question",
    [
        "YES",
        "Confirm",
        "Delete",
        "Go ahead",
        "Yes, proceed",
    ],
)
async def test_natural_confirmation_routes_to_work_items(question):
    workflow, work_items, users, rag, generation = create_test_workflow("work_items")

    result = await workflow.ainvoke(
        {
            "question": question,
            "project_id": "AzureDevOpsAI",
            "pending_operation": make_pending_delete(172),
        },
        config=make_test_config(f"natural-confirm-{question}"),
    )

    assert result["status"] == "success"
    assert work_items.call_count == 1

    assert users.call_count == 0
    assert generation.call_count == 0
    rag.answer_question.assert_not_awaited()


@pytest.mark.asyncio
async def test_explicit_confirmation_routes_to_work_items():
    workflow, work_items, users, rag, generation = create_test_workflow("work_items")

    result = await workflow.ainvoke(
        {
            "question": "CONFIRM DELETE #172",
            "project_id": "AzureDevOpsAI",
            "pending_operation": make_pending_delete(172),
        },
        config=make_test_config("explicit-confirm-172"),
    )

    assert result["status"] == "success"
    assert work_items.call_count == 1

    assert users.call_count == 0
    assert generation.call_count == 0
    rag.answer_question.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "question",
    [
        "NO",
        "Cancel",
        "Cancel it",
    ],
)
async def test_natural_cancellation_clears_pending_deletion(question):
    workflow, work_items, users, rag, generation = create_test_workflow("work_items")

    result = await workflow.ainvoke(
        {
            "question": question,
            "project_id": "AzureDevOpsAI",
            "pending_operation": make_pending_delete(172),
        },
        config=make_test_config(f"natural-cancel-{question}"),
    )

    assert result["status"] == "needs_clarification"
    assert "cancelled" in result["agent_response"].lower()
    assert result["pending_operation"] is None

    assert work_items.call_count == 0
    assert users.call_count == 0
    assert generation.call_count == 0
    rag.answer_question.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirmation_without_pending_deletion_is_rejected():
    workflow, work_items, users, rag, generation = create_test_workflow("work_items")

    result = await workflow.ainvoke(
        {
            "question": "YES",
            "project_id": "AzureDevOpsAI",
        },
        config=make_test_config("confirm-without-pending"),
    )

    assert result["status"] == "needs_clarification"
    assert "no pending deletion" in result["agent_response"].lower()

    assert work_items.call_count == 0
    assert users.call_count == 0
    assert generation.call_count == 0
    rag.answer_question.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirmation_with_wrong_work_item_id_is_rejected():
    workflow, work_items, users, rag, generation = create_test_workflow("work_items")

    result = await workflow.ainvoke(
        {
            "question": "CONFIRM DELETE #173",
            "project_id": "AzureDevOpsAI",
            "pending_operation": make_pending_delete(172),
        },
        config=make_test_config("confirm-wrong-id"),
    )

    assert result["status"] == "needs_clarification"
    assert "#172" in result["agent_response"]
    assert "#173" in result["agent_response"]

    assert work_items.call_count == 0
    assert users.call_count == 0
    assert generation.call_count == 0
    rag.answer_question.assert_not_awaited()


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("CONFIRM DELETE", ("confirm", None)),
        ("CANCEL DELETE", ("cancel", None)),
        ("CONFIRM DELETE #172", ("confirm", [172])),
        ("CONFIRM DELETE #156, #155", ("confirm", [156, 155])),
        ("CANCEL DELETE #156, #155", ("cancel", [156, 155])),
        ("YES", ("confirm", None)),
        ("NO", ("cancel", None)),
    ],
)
def test_parse_delete_confirmation_commands(question, expected):
    assert _parse_confirmation_command(question) == expected


@pytest.mark.asyncio
async def test_unrelated_message_preserves_pending_deletion():
    workflow, work_items, users, rag, generation = create_test_workflow("work_items")

    pending = make_pending_delete(172)

    result = await workflow.ainvoke(
        {
            "question": "Show me all open tasks",
            "project_id": "AzureDevOpsAI",
            "pending_operation": pending,
        },
        config=make_test_config("unrelated-message-pending"),
    )

    assert result["status"] == "needs_clarification"
    assert result["pending_operation"]["work_item_id"] == 172
    assert work_items.call_count == 0

    assert users.call_count == 0
    assert generation.call_count == 0
    rag.answer_question.assert_not_awaited()
