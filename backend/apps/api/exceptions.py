from django.db import OperationalError
from rest_framework.exceptions import Throttled
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


def exception_handler(exc, context):
    """DRF's handler, except that a rate-limit refusal is worded for the
    user (the default is an English sentence) and carries the wait in
    seconds as `retry_after`.

    A request that could not get a database connection (the pool was busy
    for longer than its timeout, or PostgreSQL is down) is answered 503
    with a message, not left to become an unexplained 500: it means "try
    again", and a monitor should be able to tell it from a bug."""
    if isinstance(exc, OperationalError):
        response = Response(
            {'detail': 'Sunucu şu anda çok yoğun. Lütfen birkaç saniye sonra yeniden deneyin.', 'code': 'busy'},
            status=503,
        )
        response['Retry-After'] = '5'
        return response
    response = drf_exception_handler(exc, context)
    if isinstance(exc, Throttled) and response is not None:
        wait = int(exc.wait) + 1 if exc.wait else None
        when = 'Biraz sonra' if wait is None else (
            f'{wait} saniye sonra' if wait < 90 else f'yaklaşık {round(wait / 60)} dakika sonra')
        response.data = {
            'detail': f'Kısa sürede çok fazla istek gönderildi. {when} yeniden deneyin.',
            'code': 'throttled', 'retry_after': wait,
        }
    return response
