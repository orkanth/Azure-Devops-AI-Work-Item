from unittest.mock import AsyncMock, MagicMock

import pytest

from app.agents.rag.agent import RAGAgent

from app.schemas.rag_verification import (
    ClaimVerification,
    RAGVerificationResult,
)


@pytest.fixture
def agent():
    retrieval_service = MagicMock()
    retrieval_service.retrieve = AsyncMock(
        return_value={
            "context": "[Source 1]\nDocument: Requirement.pdf\nContent: AI development.",
            "chunks": [
                {
                    "document_id": "doc-123",
                    "chunk_index": 0,
                    "page_number": 2,
                    "metadata": {"source": "Requirement.pdf"},
                    "content": "The developer builds and maintains AI solutions.",
                }
            ],
            "total_results": 1,
        }
    )

    llm_service = MagicMock()
    llm_service.llm.ainvoke = AsyncMock(
        return_value=MagicMock(content="The developer builds AI solutions [Source 1].")
    )

    return RAGAgent(
        retrieval_service=retrieval_service,
        llm_service=llm_service,
    )


@pytest.mark.asyncio
async def test_answer_question_success(agent):
    result = await agent.answer_question(
        "What does the developer do?",
        "AzureDevOpsAI",
    )

    assert "[Source 1]" in result["answer"]
    assert result["total_results"] == 1
    assert result["sources"][0]["page_number"] == 2


@pytest.mark.asyncio
async def test_answer_question_calls_retrieval(agent):
    await agent.answer_question(
        "Explain the developer role",
        "AzureDevOpsAI",
    )

    agent.retrieval_service.retrieve.assert_awaited_once()


@pytest.mark.asyncio
async def test_answer_question_calls_llm(agent):
    await agent.answer_question(
        "Explain the developer role",
        "AzureDevOpsAI",
    )

    agent.llm_service.llm.ainvoke.assert_awaited_once()


@pytest.mark.asyncio
async def test_answer_question_rejects_empty_question(agent):
    with pytest.raises(ValueError, match="Question cannot be empty"):
        await agent.answer_question("", "AzureDevOpsAI")


@pytest.mark.asyncio
async def test_answer_question_rejects_empty_project(agent):
    with pytest.raises(ValueError, match="Project ID cannot be empty"):
        await agent.answer_question("Test question", "")


@pytest.mark.asyncio
async def test_answer_question_handles_no_context(agent):
    agent.retrieval_service.retrieve.return_value = {
        "context": "",
        "chunks": [],
        "total_results": 0,
    }

    result = await agent.answer_question(
        "What is the project architecture?",
        "AzureDevOpsAI",
    )

    assert result["total_results"] == 0
    assert result["sources"] == []
    agent.llm_service.llm.ainvoke.assert_not_called()


@pytest.mark.asyncio
async def test_answer_question_flags_invalid_citation(agent):
    agent.llm_service.llm.ainvoke.return_value = MagicMock(
        content="The developer builds AI solutions [Source 2]."
    )

    result = await agent.answer_question(
        "What does the developer do?",
        "AzureDevOpsAI",
    )

    assert result["citation_validation"]["is_valid"] is False
    assert result["citation_validation"]["invalid_source_numbers"] == [2]
    assert "[Unverified citation: Source 2]" in result["answer"]


@pytest.mark.asyncio
async def test_answer_question_keeps_sources_aligned_after_empty_chunk_filtering(
    agent,
):
    agent.retrieval_service.retrieve.return_value = {
        "context": (
            "[Source 1]\n"
            "Document: Valid_Requirements.pdf\n"
            "Content: Valid requirement information."
        ),
        "chunks": [
            {
                "document_id": "empty-doc",
                "chunk_index": 0,
                "page_number": 1,
                "metadata": {"source": "Empty.pdf"},
                "content": "   ",
            },
            {
                "document_id": "valid-doc",
                "chunk_index": 1,
                "page_number": 3,
                "metadata": {"source": "Valid_Requirements.pdf"},
                "content": "Valid requirement information.",
            },
        ],
        "total_results": 2,
    }

    agent.llm_service.llm.ainvoke.return_value = MagicMock(
        content="The requirement is documented [Source 1]."
    )

    result = await agent.answer_question(
        "What is the requirement?",
        "AzureDevOpsAI",
    )

    assert len(result["sources"]) == 1
    assert result["sources"][0]["source"] == "Source 1"
    assert result["sources"][0]["document_id"] == "valid-doc"
    assert result["sources"][0]["file_name"] == "Valid_Requirements.pdf"
    assert result["sources"][0]["page_number"] == 3
    assert result["citation_validation"]["is_valid"] is True


@pytest.fixture
def agent():
    retrieval_service = MagicMock()
    retrieval_service.retrieve = AsyncMock(
        return_value={
            "context": "[Source 1]\nDocument: Requirement.pdf\nContent: AI development.",
            "chunks": [
                {
                    "document_id": "doc-123",
                    "chunk_index": 0,
                    "page_number": 2,
                    "metadata": {"source": "Requirement.pdf"},
                    "content": "The developer builds and maintains AI solutions.",
                }
            ],
            "total_results": 1,
        }
    )

    llm_service = MagicMock()
    llm_service.llm.ainvoke = AsyncMock(
        return_value=MagicMock(content="The developer builds AI solutions [Source 1].")
    )

    evidence_verifier = MagicMock()
    evidence_verifier.verify = AsyncMock(
        return_value=RAGVerificationResult(
            claims=[
                ClaimVerification(
                    claim="The developer builds AI solutions.",
                    citation_numbers=[1],
                    status="SUPPORTED",
                    reason="The retrieved document supports this claim.",
                )
            ],
            overall_status="SUPPORTED",
        )
    )

    return RAGAgent(
        retrieval_service=retrieval_service,
        llm_service=llm_service,
        evidence_verifier=evidence_verifier,
    )


@pytest.mark.asyncio
async def test_answer_question_returns_evidence_verification(agent):
    result = await agent.answer_question(
        "What does the developer do?",
        "AzureDevOpsAI",
    )

    assert result["evidence_verification"]["overall_status"] == "SUPPORTED"
    assert len(result["evidence_verification"]["claims"]) == 1
    assert result["evidence_verification_error"] is None


@pytest.mark.asyncio
async def test_answer_question_passes_chunks_and_sources_to_verifier(agent):
    await agent.answer_question(
        "What does the developer do?",
        "AzureDevOpsAI",
    )

    agent.evidence_verifier.verify.assert_awaited_once()

    call_args = agent.evidence_verifier.verify.await_args.kwargs

    assert call_args["question"] == "What does the developer do?"
    assert call_args["sources"][0]["source"] == "Source 1"
    assert call_args["chunks"][0]["document_id"] == "doc-123"


@pytest.mark.asyncio
async def test_answer_question_handles_evidence_verification_failure(agent):
    agent.evidence_verifier.verify.side_effect = RuntimeError(
        "Verification service unavailable"
    )

    result = await agent.answer_question(
        "What does the developer do?",
        "AzureDevOpsAI",
    )

    assert "[Source 1]" in result["answer"]
    assert result["evidence_verification"] is None
    assert result["evidence_verification_error"] == (
        "Evidence verification could not be completed."
    )


@pytest.mark.asyncio
async def test_answer_question_returns_consistent_empty_context_response(agent):
    agent.retrieval_service.retrieve.return_value = {
        "context": "",
        "chunks": [],
        "total_results": 0,
    }

    result = await agent.answer_question(
        "What is the architecture?",
        "AzureDevOpsAI",
    )

    assert result["evidence_verification"] is None
    assert result["evidence_verification_error"] is None
    assert result["citation_validation"]["is_valid"] is True

    print("\n========== CITATION VALIDATION ==========\n")
    print(result["citation_validation"])

    print("\n========== EVIDENCE VERIFICATION ==========\n")

    verification = result.get("evidence_verification")

    if verification:
        print("Overall status:", verification["overall_status"])

        for index, claim in enumerate(verification["claims"], start=1):
            print(f"\nClaim {index}:")
            print("Statement:", claim["claim"])
            print("Citations:", claim["citation_numbers"])
            print("Status:", claim["status"])
            print("Reason:", claim["reason"])
    else:
        print("Evidence verification unavailable.")

    if result.get("evidence_verification_error"):
        print("Verification error:", result["evidence_verification_error"])
