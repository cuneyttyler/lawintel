"""Plans and monthly allowances.

Everything that costs us a model call or storage is counted per user per
calendar month and checked against the user's plan before the work is
done. `consume()` is the single place that happens.

The numbers in DEFAULT_PLAN_LIMITS are placeholders chosen so the product
can be run and tested; pricing has not been decided. Override them with
the PLAN_LIMITS setting. `None` means no limit.
"""

from datetime import date

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import APIException

from .models import UsageCounter

CHAT = 'chat'
UPLOAD = 'upload'
AI_DOCUMENT = 'ai_document'
DRAFT_SECTION = 'draft_section'

KIND_LABELS = {
    CHAT: 'AI Sohbet sorusu',
    UPLOAD: 'Belge yükleme',
    AI_DOCUMENT: 'Yapay zekâ özeti ve belge incelemesi',
    DRAFT_SECTION: 'Yapay zekâ ile dilekçe bölümü',
}

# Uploading is storage, not a model call, so an unverified address may do it.
_NEEDS_VERIFIED_EMAIL = {CHAT, AI_DOCUMENT, DRAFT_SECTION}

DEFAULT_PLAN_LIMITS = {
    'free': {CHAT: 20, UPLOAD: 5, AI_DOCUMENT: 10, DRAFT_SECTION: 5},
    'pro': {CHAT: 500, UPLOAD: 200, AI_DOCUMENT: 300, DRAFT_SECTION: 100},
    'enterprise': {CHAT: None, UPLOAD: None, AI_DOCUMENT: None, DRAFT_SECTION: None},
}


class QuotaExceeded(APIException):
    status_code = 402
    default_code = 'quota_exceeded'

    def __init__(self, kind: str, limit: int):
        super().__init__({
            'detail': (
                f'Bu ayki hakkınız doldu: {KIND_LABELS[kind]} ({limit}/{limit}). '
                'Hakkınız ay başında yenilenir; daha fazlası için planınızı yükseltebilirsiniz.'
            ),
            'code': self.default_code, 'kind': kind, 'limit': limit,
        })


class EmailNotVerified(APIException):
    status_code = 403
    default_code = 'email_unverified'

    def __init__(self):
        super().__init__({
            'detail': 'Yapay zekâ özelliklerini kullanmak için önce e-posta adresinizi doğrulayın. '
                      'Doğrulama bağlantısını Ayarlar sayfasından yeniden gönderebilirsiniz.',
            'code': self.default_code,
        })


def current_period(today: date | None = None) -> date:
    return (today or timezone.localdate()).replace(day=1)


def next_period(period: date) -> date:
    return date(period.year + (period.month == 12), period.month % 12 + 1, 1)


def limits_for(user) -> dict:
    plans = getattr(settings, 'PLAN_LIMITS', None) or DEFAULT_PLAN_LIMITS
    return plans.get(user.tier) or plans['free']


def consume(user, kind: str) -> None:
    """Counts one use of `kind` against this month's allowance, or raises
    QuotaExceeded (402) if there is none left. The row is locked while it is
    checked, so two requests at once cannot both take the last one."""
    if kind in _NEEDS_VERIFIED_EMAIL and settings.EMAIL_VERIFICATION_REQUIRED and not user.email_verified_at:
        raise EmailNotVerified()
    limit = limits_for(user).get(kind)
    with transaction.atomic():
        counter, _ = UsageCounter.objects.select_for_update().get_or_create(
            user=user, period_start=current_period(), kind=kind,
        )
        if limit is not None and counter.count >= limit:
            raise QuotaExceeded(kind, limit)
        counter.count = F('count') + 1
        counter.save(update_fields=['count'])


def refund(user, kind: str) -> None:
    """Gives back a use that produced nothing (the provider failed, or none
    is configured). Never below zero."""
    UsageCounter.objects.filter(
        user=user, period_start=current_period(), kind=kind, count__gt=0,
    ).update(count=F('count') - 1)


def usage_summary(user) -> dict:
    period = current_period()
    used = dict(UsageCounter.objects.filter(user=user, period_start=period).values_list('kind', 'count'))
    limits = limits_for(user)
    return {
        'plan': user.tier,
        'period_start': period,
        'renews_on': next_period(period),
        'items': [
            {'kind': kind, 'label': label, 'used': used.get(kind, 0), 'limit': limits.get(kind)}
            for kind, label in KIND_LABELS.items()
        ],
    }
