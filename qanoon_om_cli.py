import asyncio
import click
import httpx
from qanoon_om import QanoonOMClient


@click.group()
def cli():
    """Oman Legal Documentation SDK - Access Qanoon.om"""
    pass


@cli.command()
@click.argument("query")
@click.option("--page", default=1)
@click.option("--limit", default=20)
def search(query, page, limit):
    """Search documents"""

    async def _search():
        async with QanoonOMClient() as client:
            results = await client.search(query, page=page, limit=limit)
            click.echo(f"Found {results.total_count} results\n")
            for doc in results.documents:
                click.echo(f"[{doc.id}]")
                click.echo(f"  {doc.title}")
                click.echo(f"  URL: {doc.url}")
                if doc.pdf_url:
                    click.echo(f"  PDF: {doc.pdf_url}")
                click.echo("")

    try:
        asyncio.run(_search())
    except httpx.HTTPError as exc:
        raise click.ClickException(f"Search request failed: {exc}") from exc


@cli.command()
@click.argument("document-id")
def get(document_id):
    """Get document details by ID"""

    async def _get():
        async with QanoonOMClient() as client:
            doc = await client.get_document(document_id)
            if doc:
                click.echo(f"\nTitle: {doc.title}")
                click.echo(f"Type: {doc.document_type}")
                if doc.published_date:
                    click.echo(f"Date: {doc.published_date}")
                if doc.pdf_url:
                    click.echo(f"URL: {doc.pdf_url}")
                if doc.english_url:
                    click.echo(f"English: {doc.english_url}")
                if doc.content:
                    click.echo(f"\nContent:\n{doc.content[:500]}...")
                sections = doc.metadata.get("sections", [])
                if sections:
                    click.echo("\nSections:")
                    for section in sections:
                        click.echo(f"  {section['title']}")
                        for item in section.get("items", []):
                            text = (item.get("text") or "")[:60]
                            url = item.get("url") or ""
                            if url:
                                click.echo(f"    - {text}... ({url})")
                            else:
                                click.echo(f"    - {text}")
            else:
                click.echo("Document not found")

    try:
        asyncio.run(_get())
    except httpx.HTTPError as exc:
        raise click.ClickException(f"Document request failed: {exc}") from exc


if __name__ == "__main__":
    cli()
