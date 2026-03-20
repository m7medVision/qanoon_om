from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Document:
    id: str
    title: str
    url: str
    document_type: str = "document"
    published_date: Optional[datetime] = None
    content: Optional[str] = None
    pdf_url: Optional[str] = None
    english_url: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchResult:
    documents: List[Document]
    total_count: int
    page: int
    total_pages: int
