import pytest
from unittest.mock import MagicMock, AsyncMock

from app.rag.retrieval import RAGRetrievalService


@pytest.fixture
def mock_dependencies():
    embedding_service = MagicMock()
    embedding_service.embed_text = AsyncMock(return_value=[0.1, 0.2, 0.3])

    knowledge_repository = MagicMock()

    context_builder = MagicMock()
    context_builder.build_context.side_effect = lambda chunks: "\n".join(
        f"[Page {chunk['page_number']}] {chunk['content']}" for chunk in chunks
    )

    service = RAGRetrievalService(
        embedding_service=embedding_service,
        knowledge_repository=knowledge_repository,
        context_builder=context_builder,
    )

    return service, embedding_service, knowledge_repository, context_builder


@pytest.fixture
def document_chunks():
    return [
        {
            "document_id": "doc-123",
            "file_name": "requirements.docx",
            "chunk_index": 0,
            "page_number": 1,
            "content": "User authentication requirements.",
        },
        {
            "document_id": "doc-123",
            "file_name": "requirements.docx",
            "chunk_index": 1,
            "page_number": 2,
            "content": "User authorization requirements.",
        },
        {
            "document_id": "doc-123",
            "file_name": "requirements.docx",
            "chunk_index": 2,
            "page_number": 3,
            "content": "User management requirements.",
        },
    ]


@pytest.mark.asyncio
async def test_retrieve_all_chunks_by_filename(
    mock_dependencies,
    document_chunks,
):
    service, embedding_service, repository, _ = mock_dependencies

    repository.resolve_document_id.return_value = "doc-123"
    repository.get_all_document_chunks.return_value = document_chunks

    result = await service.retrieve(
        query="Create an Epic",
        project_id="project-123",
        document_reference="requirements.docx",
    )

    assert result["document_id"] == "doc-123"
    assert result["total_results"] == 3
    assert len(result["chunks"]) == 3

    repository.resolve_document_id.assert_called_once_with(
        "project-123",
        "requirements.docx",
    )

    repository.get_all_document_chunks.assert_called_once_with(
        "project-123",
        "doc-123",
    )

    # Explicit document retrieval should not need embeddings.
    embedding_service.embed_text.assert_not_called()


@pytest.mark.asyncio
async def test_retrieve_all_chunks_by_uuid(
    mock_dependencies,
    document_chunks,
):
    service, _, repository, _ = mock_dependencies

    document_id = "550e8400-e29b-41d4-a716-446655440000"

    repository.resolve_document_id.return_value = document_id
    repository.get_all_document_chunks.return_value = document_chunks

    result = await service.retrieve(
        query="Generate tasks",
        project_id="project-123",
        document_reference=document_id,
    )

    repository.resolve_document_id.assert_called_once_with(
        "project-123",
        document_id,
    )

    repository.get_all_document_chunks.assert_called_once_with(
        "project-123",
        document_id,
    )

    assert result["document_id"] == document_id
    assert result["total_results"] == 3


@pytest.mark.asyncio
async def test_document_chunks_preserve_order_and_page_numbers(
    mock_dependencies,
    document_chunks,
):
    service, _, repository, _ = mock_dependencies

    # Simulate chunks returned in the expected repository order.
    repository.resolve_document_id.return_value = "doc-123"
    repository.get_all_document_chunks.return_value = document_chunks

    result = await service.retrieve(
        query="Generate an Epic",
        project_id="project-123",
        document_reference="requirements.docx",
    )

    assert [chunk["chunk_index"] for chunk in result["chunks"]] == [0, 1, 2]

    assert [chunk["page_number"] for chunk in result["chunks"]] == [1, 2, 3]

    assert "[Page 1]" in result["context"]
    assert "[Page 2]" in result["context"]
    assert "[Page 3]" in result["context"]


@pytest.mark.asyncio
async def test_project_wide_retrieval_uses_hybrid_search(
    mock_dependencies,
    document_chunks,
):
    service, embedding_service, repository, _ = mock_dependencies

    repository.search_hybrid_chunks.return_value = document_chunks[:2]

    result = await service.retrieve(
        query="Find authentication requirements",
        project_id="project-123",
    )

    embedding_service.embed_text.assert_awaited_once_with(
        "Find authentication requirements"
    )

    repository.search_hybrid_chunks.assert_called_once()

    assert result["document_id"] is None
    assert result["total_results"] == 2
    assert len(result["chunks"]) == 2


@pytest.mark.asyncio
async def test_missing_document_reference_raises_error(
    mock_dependencies,
):
    service, _, repository, _ = mock_dependencies

    repository.resolve_document_id.side_effect = ValueError("Document not found.")

    with pytest.raises(ValueError, match="Document not found"):
        await service.retrieve(
            query="Create an Epic",
            project_id="project-123",
            document_reference="missing.docx",
        )


@pytest.mark.asyncio
async def test_ambiguous_document_reference_raises_error(
    mock_dependencies,
):
    service, _, repository, _ = mock_dependencies

    repository.resolve_document_id.side_effect = ValueError(
        "Multiple documents found. Please provide a document ID."
    )

    with pytest.raises(ValueError, match="Multiple documents found"):
        await service.retrieve(
            query="Create tasks",
            project_id="project-123",
            document_reference="requirements.docx",
        )


@pytest.mark.asyncio
async def test_empty_document_returns_empty_results(
    mock_dependencies,
):
    service, _, repository, _ = mock_dependencies

    repository.resolve_document_id.return_value = "doc-123"
    repository.get_all_document_chunks.return_value = []

    result = await service.retrieve(
        query="Create an Epic",
        project_id="project-123",
        document_reference="requirements.docx",
    )

    assert result["total_results"] == 0
    assert result["chunks"] == []
    assert result["context"] == ""
