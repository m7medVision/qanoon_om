import asyncio

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from qanoon_om import QanoonOMClient


class QanoonMCPServer:
    def __init__(self):
        self.server = Server("qanoon-om-sdk")
        self.client = None
        self._setup_tools()

    def _setup_tools(self):
        @self.server.list_tools()
        async def list_tools():
            return [
                Tool(
                    name="search",
                    description="Search for legal documents by keyword",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Search query"},
                            "page": {"type": "integer", "default": 1},
                            "limit": {"type": "integer", "default": 20},
                        },
                        "required": ["query"],
                    },
                ),
                Tool(
                    name="get_document",
                    description="Get detailed information about a specific document",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "document_id": {
                                "type": "string",
                                "description": "Document ID or slug",
                            }
                        },
                        "required": ["document_id"],
                    },
                ),
            ]

        @self.server.call_tool()
        async def call_tool(name: str, arguments: dict):
            await self._ensure_client()

            if name == "search":
                query = arguments["query"]
                page = arguments.get("page", 1)
                limit = arguments.get("limit", 20)
                results = await self.client.search(query, page=page, limit=limit)
                return [
                    TextContent(
                        type="text",
                        text=f"Found {results.total_count} results\n\n"
                        + self._format_documents(results.documents),
                    )
                ]

            elif name == "get_document":
                doc_id = arguments["document_id"]
                doc = await self.client.get_document(doc_id)
                if doc:
                    return [
                        TextContent(type="text", text=self._format_document_detail(doc))
                    ]
                return [TextContent(type="text", text="Document not found")]

            return [TextContent(type="text", text="Unknown tool")]

    async def _ensure_client(self):
        if self.client is None:
            self.client = QanoonOMClient(timeout=30)

    def _format_documents(self, docs):
        result = []
        for doc in docs:
            result.append(f"[{doc.id}]")
            result.append(f"  {doc.title}")
            result.append(f"  URL: {doc.url}")
            if doc.pdf_url:
                result.append(f"  PDF: {doc.pdf_url}")
            if doc.published_date:
                result.append(f"  Date: {doc.published_date}")
            result.append("")
        return "\n".join(result)

    def _format_document_detail(self, doc):
        lines = [
            f"Title: {doc.title}",
            f"Type: {doc.document_type}",
            f"URL: {doc.url}",
        ]
        if doc.published_date:
            lines.append(f"Published: {doc.published_date}")
        if doc.pdf_url:
            lines.append(f"PDF: {doc.pdf_url}")
        if doc.english_url:
            lines.append(f"English: {doc.english_url}")
        if doc.content:
            lines.append(f"\nContent:\n{doc.content[:500]}...")
        sections = doc.metadata.get("sections", [])
        if sections:
            lines.append("\nSections:")
            for section in sections:
                lines.append(f"  {section['title']}")
                for item in section.get("items", []):
                    text = (item.get("text") or "")[:60]
                    url = item.get("url") or ""
                    if url:
                        lines.append(f"    - {text}... ({url})")
                    else:
                        lines.append(f"    - {text}")
        return "\n".join(lines)

    async def run(self):
        async with stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream, write_stream, self.server.create_initialization_options()
            )


async def main():
    server = QanoonMCPServer()
    await server.run()


if __name__ == "__main__":
    asyncio.run(main())
