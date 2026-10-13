"""Rate limits. Each limited view names a scope; the rates are in
REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'].

Counts are kept in the default cache, so they are only shared between
processes when that cache is (Redis in production). Behind a reverse proxy
set NUM_PROXIES, or every request appears to come from the proxy.
"""

from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle


class ScopedThrottle(ScopedRateThrottle):
    """Per user when signed in, per address otherwise."""


class AddressThrottle(SimpleRateThrottle):
    """Always per address, for endpoints called before sign-in (login,
    registration, password reset), where the thing to slow down is one
    client trying many accounts."""

    def __init__(self):
        pass   # the rate depends on the view's scope, read in allow_request

    def allow_request(self, request, view):
        self.scope = getattr(view, 'throttle_scope', None)
        if not self.scope:
            return True
        self.rate = self.get_rate()
        self.num_requests, self.duration = self.parse_rate(self.rate)
        return super().allow_request(request, view)

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': self.get_ident(request)}
