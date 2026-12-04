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


class WebActivityMiddleware:
    """Counts API interactions per day (access / search / ai chat) for the admin Kullanım tab."""

    PREFIX = '/api/v1/'
    SKIP = ('/api/v1/health', '/api/v1/auth/admin/', '/api/v1/auth/billing/paddle/webhook')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            self._record(request, response)
        except Exception:
            pass  # analytics must never break a request
        return response

    def _record(self, request, response):
        path = request.path
        if not path.startswith(self.PREFIX) or path.startswith(self.SKIP) or response.status_code >= 500:
            return
        from django.db.models import F
        from django.utils import timezone

        from apps.accounts.models import WebActivityDaily

        kinds = []
        if request.method in ('GET', 'POST'):
            kinds.append('access')
        if request.method == 'GET' and path in (f'{self.PREFIX}documents/', f'{self.PREFIX}documents/search-stream/') \
                and request.GET.get('q') and response.status_code < 400:
            kinds.append('search')
        if request.method == 'POST' and path.endswith('/ask_stream/') and response.status_code < 400:
            kinds.append('chat')
        today = timezone.localdate()
        for kind in kinds:
            row, created = WebActivityDaily.objects.get_or_create(date=today, kind=kind, defaults={'count': 1})
            if not created:
                WebActivityDaily.objects.filter(pk=row.pk).update(count=F('count') + 1)
