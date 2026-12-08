import logging

from app.agents.rag.evidence_verifier import RAGEvidenceVerifier
from app.agents.rag.prompts import RAG_SYSTEM_PROMPT, RAG_USER_PROMPT
from app.rag.retrieval import RAGRetrievalService
from app.services.llm_service import LLMService
from app.agents.rag.citation_validator import RAGCitationValidator

logger = logging.getLogger(__name__)


class RAGAgent:
    """Agent responsible for answering questions using project documents."""

    def __init__(
        self,
        retrieval_service: RAGRetrievalService | None = None,
        llm_service: LLMService | None = None,
        evidence_verifier: RAGEvidenceVerifier | None = None,
    ):
        self.retrieval_service = retrieval_service or RAGRetrievalService()

        self.llm_service = llm_service or LLMService()
        self.llm = self.llm_service.llm

        self.evidence_verifier = evidence_verifier or RAGEvidenceVerifier(
            self.llm_service
        )

    async def answer_question(
        self,
        question: str,
        project_id: str,
        limit: int = 5,
        document_reference: str | None = None,
    ) -> dict:
        """Retrieve relevant knowledge and generate a grounded answer."""

        if not isinstance(question, str) or not question.strip():
            raise ValueError("Question cannot be empty.")

        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("Project ID cannot be empty.")

        # 1. Retrieve relevant project knowledge.
        complete_document = False

        if document_reference:
            # Retrieve every indexed chunk from the selected document.
            retrieval_result = (
                await self.retrieval_service.retrieve_all_document_chunks(
                    project_id=project_id.strip(),
                    document_reference=document_reference,
                )
            )
            complete_document = True

        else:
            # Preserve existing hybrid retrieval for normal questions.
            retrieval_result = await self.retrieval_service.retrieve(
                query=question.strip(),
                project_id=project_id.strip(),
                limit=limit,
            )
        context = retrieval_result["context"]

        # 2. Handle cases where no relevant information was retrieved.
        if not context.strip():
            return {
                "answer": (
                    "I couldn't find relevant information in the "
                    "available project documents to answer this question."
                ),
                "project_id": project_id.strip(),
                "sources": [],
                "total_results": 0,
                "context": "",
                "citation_validation": {
                    "is_valid": True,
                    "invalid_source_numbers": [],
                },
                "evidence_verification": None,
                "evidence_verification_error": None,
            }

        # 3. Build source references BEFORE citation validation.
        valid_chunks = [
            chunk
            for chunk in retrieval_result["chunks"]
            if isinstance(chunk.get("content"), str) and chunk["content"].strip()
        ]

        sources = self._build_sources(valid_chunks)

        # 4. Build the LLM prompt.
        user_prompt = RAG_USER_PROMPT.format(
            question=question.strip(),
            context=context,
        )

        messages = [
            ("system", RAG_SYSTEM_PROMPT),
            ("human", user_prompt),
        ]

        # 5. Generate an answer using retrieved context.
        response = await self.llm.ainvoke(messages)

        answer = self._extract_text(response.content)

        if not answer:
            raise ValueError("The RAG LLM returned an empty answer.")

        # 6. Validate citations against retrieved sources.
        citation_result = RAGCitationValidator.validate(
            answer=answer,
            sources=sources,
        )

        # 7. Verify generated claims against retrieved evidence.
        evidence_verification = None
        evidence_verification_error = None

        try:
            verification_result = await self.evidence_verifier.verify(
                question=question.strip(),
                answer=answer,
                sources=sources,
                chunks=valid_chunks,
                complete_document=complete_document,
            )

            evidence_verification = verification_result.model_dump()

        except Exception:
            logger.exception("RAG evidence verification failed.")

            evidence_verification_error = (
                "Evidence verification could not be completed."
            )
        return {
            "answer": citation_result["answer"],
            "context": context,
            "project_id": project_id.strip(),
            "sources": sources,
            "total_results": retrieval_result["total_results"],
            "citation_validation": {
                "is_valid": citation_result["is_valid"],
                "invalid_source_numbers": (citation_result["invalid_source_numbers"]),
            },
            "evidence_verification": evidence_verification,
            "evidence_verification_error": evidence_verification_error,
        }

    @staticmethod
    def _extract_text(content) -> str:
        """Normalize LangChain response content into plain text."""

        if isinstance(content, str):
            return content.strip()

        if isinstance(content, list):
            text_parts = []

            for block in content:
                if isinstance(block, str):
                    text_parts.append(block)

                elif isinstance(block, dict):
                    if block.get("type") in ("text", "output_text"):
                        text = block.get("text")

                        if isinstance(text, str):
                            text_parts.append(text)

            return "\n".join(text_parts).strip()

        return ""

    @staticmethod
    def _build_sources(chunks: list[dict]) -> list[dict]:
        """Build source metadata for retrieved chunks."""

        sources = []

        for index, chunk in enumerate(chunks, start=1):
            metadata = chunk.get("metadata") or {}

            sources.append(
                {
                    "source": f"Source {index}",
                    "document_id": chunk.get("document_id"),
                    "file_name": (
                        chunk.get("file_name")
                        or metadata.get("source")
                        or "Unknown document"
                    ),
                    "page_number": chunk.get("page_number"),
                    "chunk_index": chunk.get("chunk_index"),
                }
            )

        return sources
