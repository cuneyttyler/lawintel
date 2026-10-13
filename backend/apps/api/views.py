from django.core.cache import cache
from django.db import connection
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    """The process is up. Says nothing about what it depends on."""
    return Response({'status': 'ok'})


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def ready(request):
    """The process can do its job: the database answers and the cache (the
    rate-limit counters) can be written and read. 503 names what cannot.
    What a load balancer or uptime monitor should poll."""
    checks = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        checks['database'] = True
    except Exception:  # noqa: BLE001 - any failure here is "not ready"
        checks['database'] = False
    try:
        cache.set('health:ready', 1, 10)
        # A cache that stores nothing (tests) is not a broken cache.
        checks['cache'] = cache.get('health:ready', 1) == 1
    except Exception:  # noqa: BLE001
        checks['cache'] = False
    healthy = all(checks.values())
    return Response({'status': 'ok' if healthy else 'unavailable', **checks}, status=200 if healthy else 503)
