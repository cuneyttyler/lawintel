from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from rest_framework.throttling import BaseThrottle

ADMIN_LOGIN_ATTEMPTS = 10
ADMIN_LOGIN_WINDOW = 300   # seconds


class AdminLoginThrottleMiddleware:
    """The Django admin has its own sign-in form, which the API's rate
    limits do not cover. This allows ADMIN_LOGIN_ATTEMPTS submissions of it
    per address per window and answers 429 after that. Counted in the
    default cache, like the API limits."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == 'POST' and request.path == f'/{settings.ADMIN_URL_PATH}login/':
            key = f'admin-login:{BaseThrottle().get_ident(request)}'
            attempts = cache.get(key, 0)
            if attempts >= ADMIN_LOGIN_ATTEMPTS:
                response = HttpResponse(
                    'Çok fazla giriş denemesi. Birkaç dakika sonra yeniden deneyin.',
                    status=429, content_type='text/plain; charset=utf-8',
                )
                response['Retry-After'] = str(ADMIN_LOGIN_WINDOW)
                return response
            # add() then incr(): the window starts at the first attempt and is not extended by later ones.
            if not cache.add(key, 1, ADMIN_LOGIN_WINDOW):
                try:
                    cache.incr(key)
                except ValueError:
                    cache.set(key, 1, ADMIN_LOGIN_WINDOW)
        return self.get_response(request)
