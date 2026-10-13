"""The search and chat streams must reach the client one event at a time on
both the development server (WSGI) and the production server (ASGI)."""

import asyncio
import json

from django.core.handlers.asgi import ASGIRequest
from django.test import RequestFactory

from apps.api.sse import encode_event, sse_response


def _asgi_request() -> ASGIRequest:
    scope = {'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''}
    return ASGIRequest(scope, body_file=None)


def _decode(frame: bytes) -> dict:
    assert frame.startswith(b'data: ') and frame.endswith(b'\n\n')
    return json.loads(frame[len(b'data: '):])


def test_encode_event_keeps_turkish_characters_unescaped():
    frame = encode_event({'text': 'güncellenmesi'})
    assert 'güncellenmesi'.encode('utf-8') in frame


def test_response_headers_disable_buffering():
    response = sse_response(RequestFactory().get('/'), iter([]))
    assert response['Content-Type'] == 'text/event-stream'
    assert response['Cache-Control'] == 'no-cache'
    assert response['X-Accel-Buffering'] == 'no'


def test_wsgi_response_streams_lazily():
    produced = []

    def events():
        for i in range(3):
            produced.append(i)
            yield {'n': i}

    response = sse_response(RequestFactory().get('/'), events())
    assert not response.is_async

    body = iter(response.streaming_content)
    assert _decode(next(body)) == {'n': 0}
    # Only the first event has been generated — nothing was drained ahead.
    assert produced == [0]
    assert [_decode(f) for f in body] == [{'n': 1}, {'n': 2}]


def test_asgi_response_streams_lazily():
    produced = []

    def events():
        for i in range(3):
            produced.append(i)
            yield {'n': i}

    response = sse_response(_asgi_request(), events())
    assert response.is_async

    async def consume():
        body = response.streaming_content.__aiter__()
        first = _decode(await body.__anext__())
        seen_after_first = list(produced)
        rest = [_decode(frame) async for frame in body]
        return first, seen_after_first, rest

    first, seen_after_first, rest = asyncio.run(consume())
    assert first == {'n': 0}
    assert seen_after_first == [0]
    assert rest == [{'n': 1}, {'n': 2}]


def test_asgi_disconnect_runs_the_generators_cleanup():
    cleaned_up = []

    def events():
        try:
            yield {'n': 0}
            yield {'n': 1}
        finally:
            cleaned_up.append(True)

    response = sse_response(_asgi_request(), events())

    async def consume_one_then_disconnect():
        body = response.streaming_content.__aiter__()
        await body.__anext__()
        await body.aclose()

    asyncio.run(consume_one_then_disconnect())
    assert cleaned_up == [True]
