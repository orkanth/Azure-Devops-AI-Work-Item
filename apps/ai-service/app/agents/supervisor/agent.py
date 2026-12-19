import logging
from typing import Any, Literal

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.core.config import settings
from app.agents.supervisor.prompts import DEVFLOW_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class SupervisorDecision(BaseModel):
    """Structured routing decision produced by the Supervisor."""

    next_agent: Literal[
        "work_items",
        "users",
        "rag",
        "generation",
        "documents",
        "jira",
        "clarification",
    ] = Field(description="The specialist agent that should handle the request.")

    reason: str = Field(description="Brief explanation for selecting this destination.")

    clarification_question: str | None = Field(
        default=None,
        description="Question to ask when the user's request is unclear.",
    )

    document_reference: str | None = Field(
        default=None,
        description=(
            "Exact document filename or document UUID when the user asks "
            "about one specific document. Use conversation history to "
            "resolve follow-up references. Return null for project-wide "
            "questions or when no specific document is identified."
        ),
    )


def _explicit_provider_mismatch(
    question: str,
    provider: str,
) -> bool:
    """Detect an explicit request to use a different provider."""

    text = question.casefold()

    mentions_azure = any(
        phrase in text
        for phrase in (
            "azure devops",
            "azure boards",
            "azure work items",
        )
    )

    mentions_jira = "jira" in text

    if provider == "jira" and mentions_azure:
        return True

    if provider == "azure-devops" and mentions_jira:
        return True

    return False


def _resolve_provider_agent(
    selected_agent: str,
    provider: str,
    question: str,
) -> str:
    """Resolve generic provider-specific requests to the selected provider."""

    # Generation is provider-independent.
    # The generation agent handles creation; the provider determines publishing.
    if selected_agent == "generation":
        return "generation"

    if provider == "jira":
        if selected_agent in {
            "jira",
            "work_items",
            "users",
        }:
            return "jira"

    if provider == "azure-devops":
        if selected_agent == "jira":
            text = question.casefold()

            user_request = any(word in text for word in ("user", "assignee", "account"))

            creation_request = any(
                word in text
                for word in (
                    "create",
                    "generate",
                    "new",
                    "break down",
                )
            )

            if user_request:
                return "users"

            if creation_request:
                return "generation"

            return "work_items"

        if selected_agent in {
            "work_items",
            "users",
        }:
            return selected_agent

    return selected_agent


class SupervisorAgent:
    """Routes natural-language requests to specialist agents."""

    def __init__(self, llm=None):

        self.llm = llm or ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            use_responses_api=True,
        )

        self.router = self.llm.with_structured_output(SupervisorDecision)

    async def route(
        self,
        question: str,
        messages: list[AnyMessage] | None = None,
        provider: str | None = None,
    ) -> SupervisorDecision:
        """Understand the request using the conversation history."""

        if not isinstance(question, str) or not question.strip():
            raise ValueError("Question cannot be empty.")

        conversation = messages or []

        provider_context = (
            f"Selected provider: {provider}"
            if provider
            else "Authenticated provider: NOT AVAILABLE"
        )

        response = await self.router.ainvoke(
            [
                SystemMessage(content=DEVFLOW_SYSTEM_PROMPT),
                SystemMessage(content=provider_context),
                *conversation,
                HumanMessage(content=question.strip()),
            ]
        )

        logger.info(
            "Supervisor selected agent: %s | Reason: %s",
            response.next_agent,
            response.reason,
        )

        return response

    async def __call__(
        self,
        state: dict[str, Any],
    ) -> dict[str, Any]:
        """Execute the Supervisor as a LangGraph node."""

        question = state.get("question")

        if not isinstance(question, str) or not question.strip():
            raise ValueError("Question cannot be empty.")

        provider = state.get("provider")
        logger.info(
            "Supervisor received request: provider=%s, project_id=%s, question=%s",
            provider,
            state.get("project_id"),
            question[:200],
        )
        try:
            decision = await self.route(
                question=question,
                messages=state.get("messages", []),
                provider=provider,
            )

            # Preserve LLM-generated clarification.
            if decision.next_agent == "clarification":
                return {
                    "next_agent": "clarification",
                    "intent": "clarification",
                    "clarification_question": (decision.clarification_question),
                    "agent_response": (
                        decision.clarification_question
                        or "Could you please clarify your request?"
                    ),
                    "document_reference": None,
                    "status": "needs_clarification",
                    "error": None,
                }

            provider_required_agents = {
                "work_items",
                "users",
                "generation",
                "jira",
            }

            # Shared operations such as RAG and document management
            # do not require a selected provider.
            if decision.next_agent in provider_required_agents:

                if provider not in {"azure-devops", "jira"}:
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "clarification_question": (
                            "Which provider would you like to use: "
                            "Azure DevOps or Jira?"
                        ),
                        "agent_response": (
                            "Please select Azure DevOps or Jira "
                            "before I continue with this request."
                        ),
                        "document_reference": None,
                        "status": "needs_clarification",
                        "error": None,
                    }

                # Explicitly requested provider must match the
                # backend-validated selected provider.
                if _explicit_provider_mismatch(question, provider):
                    return {
                        "next_agent": "clarification",
                        "intent": "clarification",
                        "clarification_question": (
                            f"Your selected provider is {provider}. "
                            "Would you like to continue with this provider "
                            "or change your provider selection?"
                        ),
                        "agent_response": (
                            "This request explicitly references a different "
                            f"platform from your selected provider ({provider}). "
                            "I haven't executed anything."
                        ),
                        "document_reference": None,
                        "status": "needs_clarification",
                        "error": None,
                    }

                # Correct generic routing based on the trusted provider.
                resolved_agent = _resolve_provider_agent(
                    selected_agent=decision.next_agent,
                    provider=provider,
                    question=question,
                )

                logger.info(
                    "Provider routing: selected_provider=%s, "
                    "llm_agent=%s, resolved_agent=%s",
                    provider,
                    decision.next_agent,
                    resolved_agent,
                )

            else:
                resolved_agent = decision.next_agent

            return {
                "next_agent": resolved_agent,
                "intent": resolved_agent,
                "document_reference": (
                    decision.document_reference if resolved_agent == "rag" else None
                ),
                "agent_response": "",
                "status": "routing",
                "error": None,
            }

        except Exception:
            logger.exception("Supervisor routing failed.")

            return {
                "next_agent": "clarification",
                "agent_response": (
                    "I couldn't understand your request. "
                    "Could you please rephrase it?"
                ),
                "status": "error",
                "error": "Supervisor routing failed.",
            }
