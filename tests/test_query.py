"""Query response writers with an in-memory aiohttp session."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from aiosolr import Client, SolrError


def client_with_response(method, body, status=200):
    client = Client(collection="books")
    client.session = MagicMock()
    response = MagicMock(status=status)
    if isinstance(body, bytes):
        response.text = AsyncMock(side_effect=AssertionError("unexpected text decoding"))
        response.read = AsyncMock(return_value=body)
    else:
        response.text = AsyncMock(return_value=body)
    method_mock = getattr(client.session, method)
    method_mock.return_value.__aenter__.return_value = response
    return client, method_mock


@pytest.mark.parametrize(
    "writer,body",
    [("csv", "title\nCafé\n"), ("xml", "<response/>"), ("javabin", b"\x02\xff")],
)
def test_query_writer(writer, body):
    client, post = client_with_response("post", body)
    result = asyncio.run(client.query(query="history", wt=writer))

    assert result.data == body
    assert result.status == 200
    assert post.call_args.args[0].endswith(f"/select?wt={writer}")
    assert post.call_args.kwargs["json"] == {"params": {"q": "history"}}
    assert "Accept" not in post.call_args.kwargs["headers"]
    assert client.response_writer == "json"


def test_client_writer_and_custom_handler():
    client, get = client_with_response("get", "title\nOne\n")
    client.response_writer = "csv"
    result = asyncio.run(client.query(handler="export", q="two words"))
    assert get.call_args.args[0].endswith("/export?wt=csv&q=two+words")
    assert result.data == "title\nOne\n"


def test_default_json_response():
    client, post = client_with_response("post", '{"response":{"docs":[{"id":"1"}]}}')
    result = asyncio.run(client.query())
    assert result.docs == [{"id": "1"}]
    assert post.call_args.kwargs["headers"]["Accept"] == "application/json"

    asyncio.run(client.query(wt="csv"))
    assert "Accept" not in post.call_args.kwargs["headers"]


def test_writer_error():
    client, _ = client_with_response("post", "unknown writer", status=400)
    with pytest.raises(SolrError, match="unknown writer"):
        asyncio.run(client.query(wt="csv"))
