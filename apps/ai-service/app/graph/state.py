from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class PendingOperation(TypedDict, total=False):
    operation: str
    document_id: str
    file_name: str
    project_id: str
    work_item_id: int
    work_item_ids: list[int]

    # Jira deletion confirmation
    issue_key: str
    issue_keys: list[str]

    message: str
    jira_intent: str | None


class DevFlowState(TypedDict, total=False):
    # User request
    question: str
    provider: str
    project_id: str
    conversation_id: str

    # Conversation history
    messages: Annotated[list[AnyMessage], add_messages]

    # Supervisor routing
    intent: str
    next_agent: str

    # Jira request interpretation
    jira_intent: str | None

    # Work-item request interpretation
    work_item_intent: str
    filters: dict[str, Any]
    assignee_name: str | None
    assignee_email: str | None

    # Agent execution
    tool_results: list[dict[str, Any]]
    agent_response: str

    # Pending operation awaiting explicit user confirmation
    pending_operation: PendingOperation | None

    # Explicit confirmation or cancellation of a pending operation
    confirmation_action: str | None

    # RAG
    document_reference: str | None
    retrieved_context: str
    sources: list[dict[str, Any]]
    citation_validation: dict[str, Any] | None
    evidence_verification: dict[str, Any] | None
    evidence_verification_error: str | None

    # Workflow status
    status: str
    error: str | None
    clarification_options: list[dict[str, Any]]

    # Generation and publishing
    proposal: dict[str, Any]
    publish_id: str
    publishing_result: dict[str, Any]
