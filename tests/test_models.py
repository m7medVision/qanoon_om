from datetime import datetime

import pytest

from qanoon_om import Document, SearchResult


class TestDocument:
    def test_required_fields(self):
        doc = Document(
            id="test-id",
            title="Test Title",
            url="https://example.com/doc",
            document_type="royal_decree",
        )
        assert doc.id == "test-id"
        assert doc.title == "Test Title"
        assert doc.url == "https://example.com/doc"
        assert doc.document_type == "royal_decree"

    def test_optional_fields_default_to_none(self):
        doc = Document(
            id="test-id",
            title="Test Title",
            url="https://example.com/doc",
            document_type="royal_decree",
        )
        assert doc.published_date is None
        assert doc.content is None
        assert doc.pdf_url is None
        assert doc.english_url is None

    def test_all_fields(self):
        date = datetime(2024, 1, 15)
        doc = Document(
            id="test-id",
            title="Test Title",
            url="https://example.com/doc",
            document_type="royal_decree",
            published_date=date,
            content="Test content",
            pdf_url="https://example.com/doc.pdf",
            english_url="https://example.com/en",
        )
        assert doc.published_date == date
        assert doc.content == "Test content"
        assert doc.pdf_url == "https://example.com/doc.pdf"
        assert doc.english_url == "https://example.com/en"

    def test_metadata_default(self):
        doc = Document(
            id="test-id",
            title="Test Title",
            url="https://example.com/doc",
            document_type="royal_decree",
        )
        assert doc.metadata == {}
        assert isinstance(doc.metadata, dict)

    def test_metadata_custom(self):
        doc = Document(
            id="test-id",
            title="Test Title",
            url="https://example.com/doc",
            document_type="royal_decree",
            metadata={"key": "value"},
        )
        assert doc.metadata == {"key": "value"}


class TestSearchResult:
    def test_required_fields(self):
        result = SearchResult(
            documents=[],
            total_count=0,
            page=1,
            total_pages=1,
        )
        assert result.documents == []
        assert result.total_count == 0
        assert result.page == 1
        assert result.total_pages == 1

    def test_with_documents(self, sample_document):
        result = SearchResult(
            documents=[sample_document],
            total_count=100,
            page=1,
            total_pages=5,
        )
        assert len(result.documents) == 1
        assert result.documents[0].id == sample_document.id
        assert result.total_count == 100
        assert result.page == 1
        assert result.total_pages == 5
