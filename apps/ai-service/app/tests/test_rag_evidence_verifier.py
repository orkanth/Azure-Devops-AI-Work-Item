from unittest.mock import AsyncMock, MagicMock

import pytest

from app.agents.rag.evidence_verifier import RAGEvidenceVerifier
from app.schemas.rag_verification import (
    ClaimVerification,
    RAGVerificationResult,
)


@pytest.fixture
def mock_llm_service():
    service = MagicMock()
    service.llm = MagicMock()

    structured_llm = MagicMock()
    structured_llm.ainvoke = AsyncMock()

    service.llm.with_structured_output.return_value = structured_llm

    return service, structured_llm


@pytest.fixture
def sample_chunks():
    return [
        {
            "content": "Employees receive 18 days of annual leave per year.",
            "file_name": "Employee_Policy.pdf",
            "document_id": "doc-123",
            "page_number": 1,
            "chunk_index": 0,
            "metadata": {},
        }
    ]


@pytest.fixture
def sample_sources():
    return [
        {
            "source": "Source 1",
            "document_id": "doc-123",
            "file_name": "Employee_Policy.pdf",
            "page_number": 1,
            "chunk_index": 0,
        }
    ]


@pytest.mark.asyncio
async def test_verify_returns_structured_result(
    mock_llm_service,
    sample_chunks,
    sample_sources,
):
    service, structured_llm = mock_llm_service

    expected_result = RAGVerificationResult(
        claims=[
            ClaimVerification(
                claim="Employees receive 18 days of annual leave.",
                citation_numbers=[1],
                status="SUPPORTED",
                reason="The source explicitly states 18 days.",
            )
        ],
        overall_status="SUPPORTED",
    )

    structured_llm.ainvoke.return_value = expected_result

    verifier = RAGEvidenceVerifier(service)

    result = await verifier.verify(
        question="How many annual leave days do employees receive?",
        answer="Employees receive 18 days of annual leave. [Source 1]",
        sources=sample_sources,
        chunks=sample_chunks,
    )

    assert result == expected_result
    structured_llm.ainvoke.assert_awaited_once()


@pytest.mark.asyncio
async def test_verify_includes_source_evidence_in_prompt(
    mock_llm_service,
    sample_chunks,
    sample_sources,
):
    service, structured_llm = mock_llm_service

    structured_llm.ainvoke.return_value = RAGVerificationResult(
        claims=[],
        overall_status="NO_CLAIMS",
    )

    verifier = RAGEvidenceVerifier(service)

    await verifier.verify(
        question="What is the annual leave entitlement?",
        answer="Employees receive 18 days. [Source 1]",
        sources=sample_sources,
        chunks=sample_chunks,
    )

    messages = structured_llm.ainvoke.call_args.args[0]

    human_message = messages[1][1]

    assert "Employees receive 18 days of annual leave per year." in human_message
    assert "[Source 1]" in human_message
    assert "Employee_Policy.pdf" in human_message


@pytest.mark.asyncio
async def test_verify_rejects_empty_question(mock_llm_service):
    service, _ = mock_llm_service
    verifier = RAGEvidenceVerifier(service)

    with pytest.raises(ValueError, match="Question cannot be empty"):
        await verifier.verify(
            question=" ",
            answer="Some answer",
            sources=[],
            chunks=[],
        )


@pytest.mark.asyncio
async def test_verify_rejects_empty_answer(mock_llm_service):
    service, _ = mock_llm_service
    verifier = RAGEvidenceVerifier(service)

    with pytest.raises(ValueError, match="Answer cannot be empty"):
        await verifier.verify(
            question="What is the leave policy?",
            answer=" ",
            sources=[],
            chunks=[],
        )


@pytest.mark.asyncio
async def test_verify_rejects_invalid_sources(mock_llm_service):
    service, _ = mock_llm_service
    verifier = RAGEvidenceVerifier(service)

    with pytest.raises(ValueError, match="Sources must be a list"):
        await verifier.verify(
            question="What is the leave policy?",
            answer="Employees receive 18 days.",
            sources="invalid",
            chunks=[],
        )


@pytest.mark.asyncio
async def test_verify_rejects_invalid_chunks(mock_llm_service):
    service, _ = mock_llm_service
    verifier = RAGEvidenceVerifier(service)

    with pytest.raises(ValueError, match="Chunks must be a list"):
        await verifier.verify(
            question="What is the leave policy?",
            answer="Employees receive 18 days.",
            sources=[],
            chunks="invalid",
        )


def test_validate_result_rejects_unsupported_source_number(
    sample_sources,
):
    result = RAGVerificationResult(
        claims=[
            ClaimVerification(
                claim="Employees receive 18 days of annual leave.",
                citation_numbers=[99],
                status="SUPPORTED",
                reason="Evidence supports the claim.",
            )
        ],
        overall_status="SUPPORTED",
    )

    validated = RAGEvidenceVerifier._validate_result(
        result,
        sample_sources,
    )

    assert validated.claims[0].status == "UNSUPPORTED"
    assert "not present" in validated.claims[0].reason
    assert validated.overall_status == "UNSUPPORTED"


def test_validate_result_rejects_supported_claim_without_citation(
    sample_sources,
):
    result = RAGVerificationResult(
        claims=[
            ClaimVerification(
                claim="Employees receive 18 days of annual leave.",
                citation_numbers=[],
                status="SUPPORTED",
                reason="Evidence supports the claim.",
            )
        ],
        overall_status="SUPPORTED",
    )

    validated = RAGEvidenceVerifier._validate_result(
        result,
        sample_sources,
    )

    assert validated.claims[0].status == "UNSUPPORTED"
    assert "no citations" in validated.claims[0].reason
    assert validated.overall_status == "UNSUPPORTED"


def test_validate_result_calculates_overall_status(
    sample_sources,
):
    result = RAGVerificationResult(
        claims=[
            ClaimVerification(
                claim="Employees receive 18 days of annual leave.",
                citation_numbers=[1],
                status="SUPPORTED",
                reason="Directly supported.",
            ),
            ClaimVerification(
                claim="Employees can carry forward 10 days.",
                citation_numbers=[1],
                status="PARTIALLY_SUPPORTED",
                reason="The evidence does not establish the full amount.",
            ),
        ],
        overall_status="SUPPORTED",
    )

    validated = RAGEvidenceVerifier._validate_result(
        result,
        sample_sources,
    )

    assert validated.overall_status == "PARTIALLY_SUPPORTED"


def test_validate_result_preserves_contradicted_claim(
    sample_sources,
):
    result = RAGVerificationResult(
        claims=[
            ClaimVerification(
                claim="Employees receive 25 days of annual leave.",
                citation_numbers=[1],
                status="CONTRADICTED",
                reason="The source explicitly states 18 days.",
            ),
            ClaimVerification(
                claim="Employees can carry forward 10 days.",
                citation_numbers=[99],
                status="SUPPORTED",
                reason="Evidence supports the claim.",
            ),
        ],
        overall_status="SUPPORTED",
    )

    validated = RAGEvidenceVerifier._validate_result(
        result,
        sample_sources,
    )

    assert validated.claims[0].status == "CONTRADICTED"
    assert validated.claims[1].status == "UNSUPPORTED"
    assert validated.overall_status == "CONTRADICTED"

    @pytest.mark.asyncio
    async def test_verify_warns_against_assuming_information_is_absent(
        mock_llm_service,
        sample_chunks,
        sample_sources,
    ):
        service, structured_llm = mock_llm_service

        structured_llm.ainvoke.return_value = RAGVerificationResult(
            claims=[
                ClaimVerification(
                    claim="Monthly salary is not specified in the documents.",
                    citation_numbers=[1],
                    status="UNSUPPORTED",
                    reason="The retrieved excerpt does not establish this.",
                )
            ],
            overall_status="UNSUPPORTED",
        )

        verifier = RAGEvidenceVerifier(service)

        result = await verifier.verify(
            question="What is the monthly salary?",
            answer="Monthly salary is not specified. [Source 1]",
            sources=sample_sources,
            chunks=sample_chunks,
        )

        system_message = structured_llm.ainvoke.call_args.args[0][0][1]
        human_message = structured_llm.ainvoke.call_args.args[0][1][1]

        assert "complete contents of a document" in system_message
        assert "absence-of-information claims" in human_message
        assert result.claims[0].status == "UNSUPPORTED"
        assert result.overall_status == "UNSUPPORTED"

    @pytest.mark.asyncio
    async def test_verify_accepts_explicitly_documented_absence(
        mock_llm_service,
        sample_sources,
    ):
        service, structured_llm = mock_llm_service

        chunks = [
            {
                "content": ("The policy does not specify a monthly salary amount."),
                "file_name": "Employee_Policy.pdf",
                "document_id": "doc-123",
                "page_number": 2,
                "chunk_index": 1,
                "metadata": {},
            }
        ]

        structured_llm.ainvoke.return_value = RAGVerificationResult(
            claims=[
                ClaimVerification(
                    claim="The policy does not specify a monthly salary amount.",
                    citation_numbers=[1],
                    status="SUPPORTED",
                    reason="The source explicitly confirms this.",
                )
            ],
            overall_status="SUPPORTED",
        )

        verifier = RAGEvidenceVerifier(service)

        result = await verifier.verify(
            question="Does the policy specify a monthly salary?",
            answer="The policy does not specify a monthly salary. [Source 1]",
            sources=sample_sources,
            chunks=chunks,
        )

        assert result.claims[0].status == "SUPPORTED"
        assert result.overall_status == "SUPPORTED"
