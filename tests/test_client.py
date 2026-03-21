from unittest.mock import AsyncMock, MagicMock, patch

from qanoon_om import HTTPClient, HTTPResponse, QanoonOMClient, create_client
from qanoon_om.client import BaseURLNormalizer, DocumentBuilder, ISODateParser


def make_response(payload, headers=None):
    response = MagicMock()
    response.json.return_value = payload
    response.headers = headers or {}
    response.get_header.side_effect = lambda name, default=None: response.headers.get(
        name, default
    )
    response.raise_for_status.return_value = None
    return response


class FakeHTTPResponse(HTTPResponse):
    def __init__(self, payload, headers=None):
        self._payload = payload
        self._headers = headers or {}

    def json(self):
        return self._payload

    def get_header(self, name, default=None):
        return self._headers.get(name, default)


class FakeHTTPClient(HTTPClient):
    def __init__(self, response, timeout=30):
        self._response = response
        self.timeout = timeout
        self.requests = []
        self._is_closed = False

    @property
    def is_closed(self):
        return self._is_closed

    async def get(self, url, **kwargs):
        self.requests.append((url, kwargs))
        return self._response

    async def close(self):
        self._is_closed = True


class TestDocumentBuilder:
    def test_build_keeps_rendered_api_values(self):
        builder = DocumentBuilder()
        rendered_content = (
            '<p><a class="pdf-link" href="http://data.qanoon.om/ar/rd/2018/2018-007.pdf">تحميل</a></p>'
            '<p><a class="decree-link" href="https://decree.om/2018/rd20180007/">English</a></p>'
            "<p>النص</p>"
        )
        document = builder.build(
            {
                "id": 4161,
                "slug": "rd2018007",
                "link": "https://qanoon.om/p/2018/rd2018007/",
                "date": "2018-01-11T13:17:50",
                "title": {"rendered": "مرسوم <strong>سلطاني</strong>"},
                "content": {"rendered": rendered_content},
            },
            BaseURLNormalizer(),
            ISODateParser(),
        )

        assert document.title == "مرسوم <strong>سلطاني</strong>"
        assert document.content == rendered_content
        assert document.pdf_url == "https://data.qanoon.om/ar/rd/2018/2018-007.pdf"
        assert document.english_url == "https://decree.om/2018/rd20180007/"

    def test_build_uses_explicit_api_url_fields(self):
        builder = DocumentBuilder()
        document = builder.build(
            {
                "id": 4161,
                "slug": "rd2018007",
                "link": "https://qanoon.om/p/2018/rd2018007/",
                "date": "2018-01-11T13:17:50",
                "title": {"rendered": "مرسوم سلطاني"},
                "content": {"rendered": "<p>النص</p>"},
                "acf": {
                    "pdf_url": "http://data.qanoon.om/ar/rd/2018/2018-007.pdf",
                    "decree_url": "https://decree.om/2018/rd20180007/",
                },
            },
            BaseURLNormalizer(),
            ISODateParser(),
        )

        assert document.pdf_url == "https://data.qanoon.om/ar/rd/2018/2018-007.pdf"
        assert document.english_url == "https://decree.om/2018/rd20180007/"


class TestBaseURLNormalizer:
    def test_normalize_url_upgrades_http(self):
        normalizer = BaseURLNormalizer()
        assert normalizer.normalize("http://qanoon.om/p/2018/rd2018007/") == (
            "https://qanoon.om/p/2018/rd2018007/"
        )


class TestSearch:
    async def test_search_works_with_injected_http_abstraction(self):
        posts_payload = [
            {
                "id": 4161,
                "slug": "rd2018007",
                "link": "https://qanoon.om/p/2018/rd2018007/",
                "date": "2018-01-11T13:17:50",
                "title": {"rendered": "مرسوم سلطاني"},
                "content": {"rendered": "<p>النص</p>"},
            }
        ]
        http_client = FakeHTTPClient(
            FakeHTTPResponse(posts_payload, {"X-WP-Total": "1", "X-WP-TotalPages": "1"})
        )
        client = QanoonOMClient(http_client=http_client)

        result = await client.search("قانون الجزاء")

        assert http_client.requests[0][0] == client.POSTS_URL
        assert result.total_count == 1
        assert result.total_pages == 1
        assert result.documents[0].title == "مرسوم سلطاني"
        assert result.documents[0].content == "<p>النص</p>"

    async def test_search_uses_posts_endpoint_with_relevance_ordering(self):
        client = QanoonOMClient()
        posts_payload = [
            {
                "id": 4161,
                "slug": "rd2018007",
                "link": "https://qanoon.om/p/2018/rd2018007/",
                "date": "2018-01-11T13:17:50",
                "title": {"rendered": "مرسوم سلطاني رقم 7 / 2018 بإصدار قانون الجزاء"},
                "content": {"rendered": "<p>النص</p>"},
                "pdf_url": "http://data.qanoon.om/ar/rd/2018/2018-007.pdf",
            }
        ]
        get_mock = AsyncMock(
            return_value=make_response(
                posts_payload, {"X-WP-Total": "1", "X-WP-TotalPages": "1"}
            )
        )

        with patch.object(client.client, "get", new=get_mock):
            result = await client.search("قانون الجزاء")

        get_mock.assert_awaited_once()
        await_args = get_mock.await_args
        assert await_args is not None
        assert await_args.args[0] == client.POSTS_URL
        assert await_args.kwargs["params"]["search"] == "قانون الجزاء"
        assert await_args.kwargs["params"]["orderby"] == "relevance"
        assert result.total_count == 1
        assert result.total_pages == 1
        assert len(result.documents) == 1
        assert result.documents[0].id == "rd2018007"
        assert (
            result.documents[0].pdf_url
            == "https://data.qanoon.om/ar/rd/2018/2018-007.pdf"
        )


class TestGetDocument:
    async def test_get_document_by_slug(self):
        client = QanoonOMClient()
        posts_payload = [
            {
                "id": 4161,
                "slug": "rd2018007",
                "link": "https://qanoon.om/p/2018/rd2018007/",
                "date": "2018-01-11T13:17:50",
                "title": {"rendered": "مرسوم سلطاني رقم 7 / 2018 بإصدار قانون الجزاء"},
                "content": {"rendered": "<p>النص</p>"},
                "pdf_url": "http://data.qanoon.om/ar/rd/2018/2018-007.pdf",
            }
        ]

        with patch.object(
            client.client,
            "get",
            new=AsyncMock(return_value=make_response(posts_payload)),
        ):
            doc = await client.get_document("rd2018007")

        assert doc is not None
        assert doc.id == "rd2018007"
        assert doc.title == "مرسوم سلطاني رقم 7 / 2018 بإصدار قانون الجزاء"
        assert doc.pdf_url == "https://data.qanoon.om/ar/rd/2018/2018-007.pdf"
        assert doc.content == "<p>النص</p>"

    async def test_get_document_by_numeric_id(self):
        client = QanoonOMClient()
        post_payload = {
            "id": 4161,
            "slug": "rd2018007",
            "link": "https://qanoon.om/p/2018/rd2018007/",
            "date": "2018-01-11T13:17:50",
            "title": {"rendered": "مرسوم سلطاني رقم 7 / 2018 بإصدار قانون الجزاء"},
            "content": {"rendered": "<p>النص</p>"},
        }

        with patch.object(
            client.client,
            "get",
            new=AsyncMock(return_value=make_response(post_payload)),
        ):
            doc = await client.get_document("4161")

        assert doc is not None
        assert doc.id == "rd2018007"

    async def test_get_document_returns_none_when_slug_missing(self):
        client = QanoonOMClient()

        with patch.object(
            client.client, "get", new=AsyncMock(return_value=make_response([]))
        ):
            doc = await client.get_document("missing-slug")

        assert doc is None


class TestContextManager:
    async def test_async_context_manager(self):
        async with QanoonOMClient() as client:
            assert client.client is not None
            assert not client.client.is_closed


class TestClose:
    async def test_close(self):
        client = QanoonOMClient()
        await client.close()
        assert client.client.is_closed


class TestFactoryFunctions:
    def test_create_client(self):
        client = create_client()
        assert client is not None
        assert isinstance(client, QanoonOMClient)

    def test_create_client_custom_params(self):
        client = create_client(timeout=60)
        assert client.timeout == 60
