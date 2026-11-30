import logging
from typing import Any, Callable
import re

from langchain_core.messages import AIMessage, HumanMessage

logger = logging.getLogger(__name__)


def _with_conversation_turn(
    state: dict[str, Any],
    result: dict[str, Any],
) -> dict[str, Any]:
    """Append the current user question and agent response to history."""

    question = state.get("question", "")
    response = result.get("agent_response", "")

    messages = []

    if isinstance(question, str) and question.strip():
        messages.append(HumanMessage(content=question))

    if isinstance(response, str) and response.strip():
        messages.append(AIMessage(content=response))

    return {
        **result,
        "messages": messages,
    }


def _parse_confirmation_command(
    question: str,
) -> tuple[str, int | None] | None:
    """Parse explicit or natural confirmation and cancellation commands."""

    normalized = question.strip()

    # Explicit commands containing a work-item ID.
    explicit_patterns = {
        "confirm": r"^CONFIRM\s+DELETE\s+#(\d+)$",
        "cancel": r"^CANCEL\s+DELETE\s+#(\d+)$",
    }

    for action, pattern in explicit_patterns.items():
        match = re.fullmatch(pattern, normalized, re.IGNORECASE)

        if match:
            return action, int(match.group(1))

    # Natural-language responses.
    natural_patterns = {
        "confirm": (
            r"YES",
            r"YES\s+PLEASE",
            r"YES\s*,?\s*PROCEED",
            r"YES\s*,?\s*DELETE(?:\s+IT)?",
            r"CONFIRM",
            r"CONFIRM\s+IT",
            r"CONFIRM\s+DELETION",
            r"DELETE",
            r"DELETE\s+IT",
            r"PROCEED",
            r"PROCEED\s+PLEASE",
            r"GO\s+AH(E)?AD",
            r"DO\s+IT",
            r"APPROVE",
            r"APPROVED",
            r"OK",
            r"OKAY",
        ),
        "cancel": (
            r"NO",
            r"NO\s+THANKS",
            r"CANCEL",
            r"CANCEL\s+IT",
            r"CANCEL\s+DELETION",
            r"STOP",
            r"DON'T\s+DELETE",
            r"DO\s+NOT\s+DELETE",
        ),
    }

    for action, patterns in natural_patterns.items():
        for pattern in patterns:
            if re.fullmatch(pattern, normalized, re.IGNORECASE):
                return action, None

    return None


def create_graph_nodes(
    supervisor_agent: Any,
    work_items_agent: Any,
    users_agent: Any,
    rag_agent: Any,
    generation_agent: Any | None = None,
) -> dict[str, Callable]:
    """
    Create LangGraph nodes from the existing specialist agents.

    The graph coordinates agents; business logic stays inside
    the individual agents and their services.
    """

    async def supervisor_node(state: dict[str, Any]) -> dict[str, Any]:
        """Handle explicit and natural deletion confirmations before LLM routing."""

        question = state.get("question", "").strip()
        pending = state.get("pending_operation")

        command = _parse_confirmation_command(question)

        if command:
            action, command_id = command

            # A confirmation or cancellation is valid only when a deletion
            # is pending in this conversation.
            if not isinstance(pending, dict) or pending.get("operation") != "delete":
                if command_id is not None:
                    message = (
                        f"There is no pending deletion for work item "
                        f"#{command_id} to {action}."
                    )
                else:
                    message = (
                        f"There is no pending deletion to {action}. "
                        "Please request a deletion first."
                    )

                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "needs_clarification",
                    "agent_response": message,
                    "confirmation_action": None,
                    "error": None,
                }

            # Always obtain the target ID from the stored pending operation.
            try:
                pending_id = int(pending.get("work_item_id"))
            except (TypeError, ValueError):
                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "error",
                    "agent_response": (
                        "The pending deletion contains an invalid work-item ID. "
                        "Please request the deletion preview again."
                    ),
                    "confirmation_action": None,
                    "error": "Invalid pending work-item ID.",
                }

            # Explicit commands must match the pending work-item ID.
            # Natural confirmations have command_id=None.
            if command_id is not None and pending_id != command_id:
                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "needs_clarification",
                    "agent_response": (
                        f"The pending deletion is for work item #{pending_id}, "
                        f"not #{command_id}. Please confirm the correct ID."
                    ),
                    "confirmation_action": None,
                    "error": None,
                }

            if action == "cancel":
                logger.info(
                    "Deletion cancelled for work item #%s.",
                    pending_id,
                )

                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "needs_clarification",
                    "agent_response": (
                        f"Deletion of work item #{pending_id} cancelled. "
                        "No changes were made."
                    ),
                    "pending_operation": None,
                    "confirmation_action": None,
                    "error": None,
                }

            logger.info(
                "Deletion confirmation received for work item #%s.",
                pending_id,
            )

            return {
                "next_agent": "work_items",
                "intent": "work_items",
                "status": "routing",
                "confirmation_action": "confirm",
                "error": None,
            }

        # Block unrelated messages while a deletion is pending.
        if isinstance(pending, dict) and pending.get("operation") == "delete":
            pending_id = pending.get("work_item_id")

            return {
                "next_agent": "clarification",
                "intent": "clarification",
                "status": "needs_clarification",
                "agent_response": (
                    f"Deletion of work item #{pending_id} is awaiting confirmation. "
                    "Reply Yes, Confirm, Delete, or Go ahead to proceed. "
                    "Reply No or Cancel to cancel. "
                    f"You can also use CONFIRM DELETE #{pending_id} "
                    f"or CANCEL DELETE #{pending_id}. "
                    "No changes have been made."
                ),
                "pending_operation": pending,
                "confirmation_action": None,
                "error": None,
            }

        # Normal requests continue through LLM-based supervisor routing.
        result = await supervisor_agent(state)

        return {
            **result,
            "confirmation_action": None,
        }

    async def response_node(state: dict[str, Any]) -> dict[str, Any]:
        """Persist Supervisor clarification and error responses."""

        return _with_conversation_turn(
            state,
            {
                "agent_response": state.get("agent_response", ""),
                "status": state.get("status", "error"),
                "error": state.get("error"),
                "pending_operation": state.get("pending_operation"),
                "confirmation_action": state.get("confirmation_action"),
                "work_item_intent": None,
                "tool_results": [],
                "filters": {},
                "assignee_name": None,
                "assignee_email": None,
                "clarification_options": [],
                "sources": [],
            },
        )

    async def work_items_node(state: dict[str, Any]) -> dict[str, Any]:
        result = await work_items_agent(state)
        return _with_conversation_turn(state, result)

    async def users_node(state: dict[str, Any]) -> dict[str, Any]:
        result = await users_agent(state)
        return _with_conversation_turn(state, result)

    async def rag_node(state: dict[str, Any]) -> dict[str, Any]:
        question = state.get("question")
        project_id = state.get("project_id")

        if not isinstance(question, str) or not question.strip():
            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "A question is required for document search.",
                    "agent_response": "Please provide a question.",
                },
            )

        if not isinstance(project_id, str) or not project_id.strip():
            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "A project_id is required for document search.",
                    "agent_response": "Please specify the project.",
                },
            )

        try:
            result = await rag_agent.answer_question(
                question=question,
                project_id=project_id,
            )

            return _with_conversation_turn(
                state,
                {
                    "agent_response": result["answer"],
                    "sources": result.get("sources", []),
                    "status": "success",
                    "error": None,
                },
            )

        except Exception:
            logger.exception("RAG node execution failed.")

            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "Document question answering failed.",
                    "agent_response": (
                        "I couldn't answer the question using the project documents."
                    ),
                    "sources": [],
                },
            )

    async def generation_node(state: dict[str, Any]) -> dict[str, Any]:
        if generation_agent is None:
            return _with_conversation_turn(
                state,
                {
                    "status": "error",
                    "error": "Generation Agent is not configured.",
                    "agent_response": "Work-item generation is currently unavailable.",
                },
            )

        result = await generation_agent(state)
        return _with_conversation_turn(state, result)

    return {
        "supervisor": supervisor_node,
        "response": response_node,
        "work_items": work_items_node,
        "users": users_node,
        "rag": rag_node,
        "generation": generation_node,
    }
