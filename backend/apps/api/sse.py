"""Server-sent events for the search and chat streams.

The event generators (search_pipeline, stream_answer) are ordinary
synchronous generators: they use the ORM and blocking HTTP clients. Django
will not stream a synchronous iterator under ASGI — it drains the whole
thing into a list first, so the client would get every event at once at the
end, which defeats the point of a progress stream. Under WSGI the reverse
holds for an async iterator. `sse_response` picks the form that actually
streams on whichever server is handling the request.
"""

import json
from collections.abc import AsyncIterator, Iterable, Iterator

from asgiref.sync import sync_to_async
from django.core.handlers.asgi import ASGIRequest
from django.http import StreamingHttpResponse

_DONE = object()


def encode_event(event: dict) -> bytes:
    return f'data: {json.dumps(event, ensure_ascii=False)}\n\n'.encode('utf-8')


def _next_or_done(iterator: Iterator[dict]):
    # StopIteration cannot cross the sync_to_async boundary (it would be
    # turned into a RuntimeError inside the coroutine), hence the sentinel.
    return next(iterator, _DONE)


async def _aiter_events(events: Iterable[dict]) -> AsyncIterator[bytes]:
    """Pulls one event at a time from a synchronous generator, on Django's
    thread-sensitive sync thread so ORM access inside it stays valid, and
    yields control back to the event loop between events."""
    iterator = iter(events)
    try:
        while True:
            event = await sync_to_async(_next_or_done)(iterator)
            if event is _DONE:
                return
            yield encode_event(event)
    finally:
        # Runs the generator's own `finally` blocks if the client went away
        # mid-stream — the chat view saves the partial answer there.
        close = getattr(iterator, 'close', None)
        if close is not None:
            await sync_to_async(close)()


def sse_response(request, events: Iterable[dict]) -> StreamingHttpResponse:
    """`events` yields plain dicts; each becomes one `data:` frame."""
    django_request = getattr(request, '_request', request)  # unwrap a DRF Request
    if isinstance(django_request, ASGIRequest):
        body = _aiter_events(events)
    else:
        body = (encode_event(event) for event in events)

    response = StreamingHttpResponse(body, content_type='text/event-stream')
    response['Cache-Control'] = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response
