from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import UyapBridgeDevice


class DeviceTokenAuthentication(BaseAuthentication):
    """Authenticates the browser extension (technical.md §12.1) — a
    device-scoped bearer token, wholly separate from the user's own JWT
    login, so a leaked extension token can be revoked without touching the
    account. Used only on the sync endpoints, never mixed into the global
    DRF auth chain (a raw device token is not a valid JWT and would raise
    rather than fall through if JWTAuthentication ran first)."""

    keyword = 'Bearer'

    def authenticate(self, request):
        auth = request.headers.get('Authorization', '')
        if not auth.startswith(f'{self.keyword} '):
            return None
        raw_token = auth[len(self.keyword) + 1:].strip()
        if not raw_token:
            return None

        token_hash = UyapBridgeDevice.hash_token(raw_token)
        try:
            device = UyapBridgeDevice.objects.select_related('owner').get(token_hash=token_hash, revoked_at__isnull=True)
        except UyapBridgeDevice.DoesNotExist:
            raise AuthenticationFailed("Geçersiz veya iptal edilmiş cihaz token'ı.")

        device.last_sync_at = timezone.now()
        device.save(update_fields=['last_sync_at'])
        return (device.owner, device)
