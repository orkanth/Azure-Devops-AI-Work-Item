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
) -> tuple[str, list[int] | None] | None:
    """Parse explicit or natural confirmation and cancellation commands."""

    normalized = " ".join(question.strip().upper().split())

    # Explicit commands:
    # CONFIRM DELETE
    # CONFIRM DELETE #172
    # CONFIRM DELETE #156, #155
    explicit_commands = {
        "CONFIRM DELETE": "confirm",
        "CANCEL DELETE": "cancel",
    }

    for command, action in explicit_commands.items():
        if normalized == command:
            return action, None

        if normalized.startswith(command + " "):
            raw_ids = normalized[len(command) :].strip()

            ids = []
            for value in raw_ids.split(","):
                value = value.strip()

                if value.startswith("#"):
                    value = value[1:].strip()

                if not value.isdigit():
                    return None

                work_item_id = int(value)

                if work_item_id <= 0:
                    return None

                ids.append(work_item_id)

            if not ids:
                return None

            return action, list(dict.fromkeys(ids))

    # Natural confirmation and cancellation commands.
    natural_commands = {
        "confirm": {
            "YES",
            "YES PLEASE",
            "YES, PROCEED",
            "YES PROCEED",
            "YES, DELETE",
            "YES DELETE",
            "YES, DELETE IT",
            "YES DELETE IT",
            "CONFIRM",
            "CONFIRM IT",
            "CONFIRM DELETION",
            "DELETE",
            "DELETE IT",
            "PROCEED",
            "PROCEED PLEASE",
            "GO AHEAD",
            "DO IT",
            "APPROVE",
            "APPROVED",
            "OK",
            "OKAY",
        },
        "cancel": {
            "NO",
            "NO THANKS",
            "CANCEL",
            "CANCEL IT",
            "CANCEL DELETION",
            "STOP",
            "DON'T DELETE",
            "DO NOT DELETE",
        },
    }

    for action, commands in natural_commands.items():
        if normalized in commands:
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

        action = None
        command_ids = None

        if command:
            action, command_ids = command
            # A confirmation or cancellation is valid only when a deletion
            # is pending in this conversation.
            if not isinstance(pending, dict) or pending.get("operation") != "delete":
                if command_ids is not None:
                    command_ids_text = ", ".join(
                        f"#{item_id}" for item_id in command_ids
                    )
                    message = (
                        f"There is no pending deletion for work items "
                        f"{command_ids_text} to {action}."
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

            # Support both legacy single-item and new bulk pending operations.
            pending_ids = pending.get("work_item_ids")

            if pending_ids is None:
                pending_id = pending.get("work_item_id")
                pending_ids = [pending_id] if pending_id is not None else []

            # Validate all pending IDs.
            if (
                not isinstance(pending_ids, list)
                or not pending_ids
                or any(
                    not isinstance(item_id, int)
                    or isinstance(item_id, bool)
                    or item_id <= 0
                    for item_id in pending_ids
                )
            ):
                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "error",
                    "agent_response": (
                        "The pending deletion contains invalid work-item IDs. "
                        "Please request the deletion preview again."
                    ),
                    "confirmation_action": None,
                    "error": "Invalid pending work-item IDs.",
                }

            pending_ids = list(dict.fromkeys(pending_ids))

            # Explicit commands must match the complete pending ID list.
            # Natural confirmations have command_id=None.
            if command_ids is not None and set(command_ids) != set(pending_ids):
                pending_ids_text = ", ".join(f"#{item_id}" for item_id in pending_ids)
                command_ids_text = ", ".join(f"#{item_id}" for item_id in command_ids)

                agent_response = (
                    f"The pending deletion is for work items {pending_ids_text}, "
                    f"not {command_ids_text}. Please confirm the correct IDs."
                )

                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "needs_clarification",
                    "agent_response": agent_response,
                    "confirmation_action": None,
                    "error": None,
                }

            if action == "cancel":
                logger.info(
                    "Deletion cancelled for work items: %s",
                    pending_ids,
                )

                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "status": "needs_clarification",
                    "agent_response": (
                        f"Deletion of work items {pending_ids} cancelled. "
                        "No changes were made."
                    ),
                    "pending_operation": None,
                    "confirmation_action": None,
                    "error": None,
                }

            logger.info(
                "Deletion confirmation received for work items: %s",
                pending_ids,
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
            pending_ids = pending.get("work_item_ids")

            if pending_ids is None:
                pending_id = pending.get("work_item_id")
                pending_ids = [pending_id] if pending_id is not None else []

            return {
                "next_agent": "clarification",
                "intent": "clarification",
                "status": "needs_clarification",
                "agent_response": (
                    f"Deletion of work items {pending_ids} is awaiting confirmation. "
                    "Reply YES or CONFIRM to proceed with all listed items. "
                    "Reply NO or CANCEL to cancel. "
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
                document_reference=state.get("document_reference"),
            )

            return _with_conversation_turn(
                state,
                {
                    "agent_response": result["answer"],
                    "retrieved_context": result.get("context", ""),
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
                    "retrieved_context": "",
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
