import logging
from typing import Any
from uuid import uuid4

from app.agents.supervisor.agent import SupervisorAgent
from app.agents.work_items.agent import WorkItemsAgent
from app.agents.users.agent import UsersAgent
from app.agents.rag.agent import RAGAgent
from app.graph.workflow import build_workflow
from app.agents.generation.agent import GenerationAgent
from app.agents.documents.agents import DocumentsAgent
from app.services.nestjs_client import nestjs_client
from app.agents.jira.agent import JiraAgent

logger = logging.getLogger(__name__)


class ChatService:
    """Orchestrates DevFlow AI conversations through LangGraph."""

    def __init__(self, checkpointer: Any | None = None):
        logger.info("Initializing DevFlow AI chat workflow.")

        self.supervisor_agent = SupervisorAgent()
        self.work_items_agent = WorkItemsAgent()
        self.users_agent = UsersAgent()
        self.rag_agent = RAGAgent()
        self.generation_agent = GenerationAgent()
        self.documents_agent = DocumentsAgent()
        self.jira_agent = JiraAgent()

        self.workflow = build_workflow(
            supervisor_agent=self.supervisor_agent,
            work_items_agent=self.work_items_agent,
            users_agent=self.users_agent,
            rag_agent=self.rag_agent,
            generation_agent=self.generation_agent,
            documents_agent=self.documents_agent,
            jira_agent=self.jira_agent,
            checkpointer=checkpointer,
        )

        logger.info("DevFlow AI chat workflow initialized.")

    async def chat(
        self,
        question: str,
        conversation_id: str | None = None,
        provider: str | None = None,
        project_id: str | None = None,
        authorization: str | None = None,
        project_key: str | None = None,
    ) -> dict[str, Any]:
        """Execute a user request using the LangGraph workflow."""

        if not isinstance(question, str) or not question.strip():
            raise ValueError("Question cannot be empty.")

        if conversation_id is not None:
            if not isinstance(conversation_id, str) or not conversation_id.strip():
                raise ValueError("Conversation ID cannot be empty.")

        if project_id is not None:
            if not isinstance(project_id, str) or not project_id.strip():
                raise ValueError("Project ID cannot be empty.")

        conversation_id = conversation_id.strip() if conversation_id else str(uuid4())

        input_state = {
            "question": question.strip(),
            "conversation_id": conversation_id,
            "provider": provider,
        }

        if project_id:
            input_state["project_id"] = project_id.strip()

        if provider == "jira" and project_key:
            input_state["project_key"] = project_key.strip()
        config = {
            "configurable": {
                "thread_id": conversation_id,
            }
        }

        auth_context = nestjs_client.set_authorization(authorization)

        try:
            result = await self.workflow.ainvoke(
                input_state,
                config=config,
            )

            return {
                "conversation_id": conversation_id,
                "status": result.get("status", "completed"),
                "agent_response": result.get("agent_response", ""),
                "intent": result.get("intent"),
                "work_item_intent": result.get("work_item_intent"),
                "jira_intent": result.get("jira_intent"),
                "pending_operation": result.get("pending_operation"),
                "proposal": result.get("proposal"),
                "publish_id": result.get("publish_id"),
                "publishing_result": result.get("publishing_result"),
                "filters": result.get("filters", {}),
                "tool_results": result.get("tool_results", []),
                "sources": result.get("sources", []),
                "citation_validation": result.get("citation_validation"),
                "evidence_verification": result.get("evidence_verification"),
                "evidence_verification_error": result.get(
                    "evidence_verification_error"
                ),
                "clarification_options": result.get("clarification_options", []),
                "error": result.get("error"),
            }

        except Exception:
            logger.exception(
                "Chat workflow execution failed. Conversation ID: %s",
                conversation_id,
            )
            raise

        finally:
            nestjs_client.reset_authorization(auth_context)
