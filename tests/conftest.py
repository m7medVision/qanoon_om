from datetime import datetime

import pytest

from qanoon_om import Document


@pytest.fixture
def sample_document():
    from qanoon_om import Document

    return Document(
        id="test-1",
        title="Test Document",
        url="https://qanoon.om/p/test-1/",
        document_type="royal_decree",
        published_date=datetime(2024, 1, 15),
        content="Test content",
        pdf_url="https://qanoon.om/test.pdf",
        english_url="https://decree.om/test-1/en",
    )
