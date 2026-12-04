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

from .models import AnonymousUsage, UsageCounter

CHAT = 'chat'
UPLOAD = 'upload'
AI_DOCUMENT = 'ai_document'
DRAFT_SECTION = 'draft_section'
SEARCH_DECISION = 'search_decision'
SEARCH_LEGISLATION = 'search_legislation'

KIND_LABELS = {
    CHAT: 'AI Sohbet sorusu',
    SEARCH_DECISION: 'Karar araması',
    SEARCH_LEGISLATION: 'Mevzuat araması',
    UPLOAD: 'Belge yükleme',
    AI_DOCUMENT: 'Yapay zekâ özeti ve belge incelemesi',
    DRAFT_SECTION: 'Yapay zekâ ile dilekçe bölümü',
}

# Uploading is storage, not a model call, so an unverified address may do it.
_NEEDS_VERIFIED_EMAIL = {CHAT, AI_DOCUMENT, DRAFT_SECTION}

# Daily-metered features vs monthly-metered features.
DAILY_KINDS = {CHAT, SEARCH_DECISION, SEARCH_LEGISLATION}

# Free: 10 searches of each kind and 3 chat questions a day, signed in or
# not (a visitor is counted by address). The AI summary is a paid feature.
DEFAULT_PLAN_LIMITS = {
    'free': {CHAT: 3, SEARCH_DECISION: 10, SEARCH_LEGISLATION: 10, UPLOAD: 5, AI_DOCUMENT: 0, DRAFT_SECTION: 5},
    'pro': {CHAT: 500, SEARCH_DECISION: None, SEARCH_LEGISLATION: None, UPLOAD: 200, AI_DOCUMENT: 300, DRAFT_SECTION: 100},
    'enterprise': {
        CHAT: None, SEARCH_DECISION: None, SEARCH_LEGISLATION: None, UPLOAD: None, AI_DOCUMENT: None, DRAFT_SECTION: None,
    },
}

SUBSCRIBED_TIERS = ('pro', 'enterprise')

# What the interface says when a free allowance is used up.
_SUBSCRIBE_HINT = {
    CHAT: 'Daha fazla sohbet için abone olun.',
    SEARCH_DECISION: 'Sınırsız karar araması için abone olun.',
    SEARCH_LEGISLATION: 'Sınırsız mevzuat araması için abone olun.',
}


def is_subscribed(user) -> bool:
    return bool(user and user.is_authenticated and user.tier in SUBSCRIBED_TIERS)


class QuotaExceeded(APIException):
    status_code = 402
    default_code = 'quota_exceeded'

    def __init__(self, kind: str, limit: int):
        hint = _SUBSCRIBE_HINT.get(kind, 'Daha fazlası için abone olun.')
        prefix = 'Günlük ücretsiz hakkınız doldu' if kind in DAILY_KINDS else 'Bu ayki hakkınız doldu'
        super().__init__({
            'detail': f'{prefix}: {KIND_LABELS[kind]} ({limit}/{limit}). {hint}',
            'code': self.default_code, 'kind': kind, 'limit': limit, 'subscribe': True,
        })


class SubscriptionRequired(APIException):
    status_code = 402
    default_code = 'subscription_required'

    def __init__(self):
        super().__init__({
            'detail': 'Bu özellik abonelere özeldir. Kullanmak için abone olun.',
            'code': self.default_code, 'subscribe': True,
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


def period_for(kind: str, today: date | None = None) -> date:
    """Daily kinds reset every calendar day; monthly kinds reset on the 1st."""
    d = today or timezone.localdate()
    return d if kind in DAILY_KINDS else d.replace(day=1)


def next_period(period: date) -> date:
    return date(period.year + (period.month == 12), period.month % 12 + 1, 1)


def limits_for_tier(tier: str) -> dict:
    plans = getattr(settings, 'PLAN_LIMITS', None) or DEFAULT_PLAN_LIMITS
    return plans.get(tier) or plans['free']


def limits_for(user) -> dict:
    return limits_for_tier(user.tier)


def consume(user, kind: str) -> None:
    """Counts one use of `kind` against this month's allowance, or raises
    QuotaExceeded (402) if there is none left. The row is locked while it is
    checked, so two requests at once cannot both take the last one."""
    if kind in _NEEDS_VERIFIED_EMAIL and settings.EMAIL_VERIFICATION_REQUIRED and not user.email_verified_at:
        raise EmailNotVerified()
    limit = limits_for(user).get(kind)
    with transaction.atomic():
        counter, _ = UsageCounter.objects.select_for_update().get_or_create(
            user=user, period_start=period_for(kind), kind=kind,
        )
        if limit is not None and counter.count >= limit:
            raise QuotaExceeded(kind, limit)
        counter.count = F('count') + 1
        counter.save(update_fields=['count'])


def refund(user, kind: str) -> None:
    """Gives back a use that produced nothing (the provider failed, or none
    is configured). Never below zero."""
    UsageCounter.objects.filter(
        user=user, period_start=period_for(kind), kind=kind, count__gt=0,
    ).update(count=F('count') - 1)


def client_ident(request) -> str:
    """The address a visitor is counted by (honours NUM_PROXIES)."""
    from rest_framework.throttling import BaseThrottle

    return (BaseThrottle().get_ident(request) or 'unknown')[:64]


def consume_for_request(request, kind: str) -> None:
    """`consume` for whoever is asking: the signed-in user's own allowance,
    or the free allowance of a visitor's address."""
    if request.user.is_authenticated:
        consume(request.user, kind)
        return
    limit = limits_for_tier('free').get(kind)
    with transaction.atomic():
        counter, _ = AnonymousUsage.objects.select_for_update().get_or_create(
            ident=client_ident(request), period_start=period_for(kind), kind=kind,
        )
        if limit is not None and counter.count >= limit:
            raise QuotaExceeded(kind, limit)
        counter.count = F('count') + 1
        counter.save(update_fields=['count'])


def refund_for_request(request, kind: str) -> None:
    if request.user.is_authenticated:
        refund(request.user, kind)
        return
    AnonymousUsage.objects.filter(
        ident=client_ident(request), period_start=period_for(kind), kind=kind, count__gt=0,
    ).update(count=F('count') - 1)


def charge_search(request, params) -> None:
    """Counts one search against the free allowance. Only a new search's
    first page is counted: later pages, and the same search repeated within
    ten minutes, are the same search. Nothing is counted for an empty one."""
    from django.core.cache import cache
    import hashlib

    if is_subscribed(request.user):
        return
    q = (params.get('q') or '').strip()
    numbers = (params.get('esas_no') or '').strip() + (params.get('karar_no') or '').strip()
    if not (q or numbers):
        return
    try:
        if int(params.get('page') or 1) > 1:
            return
    except ValueError:
        return
    kind = SEARCH_LEGISLATION if params.get('doc_type') == 'legislation' else SEARCH_DECISION
    who = f'u{request.user.pk}' if request.user.is_authenticated else f'a{client_ident(request)}'
    signature = hashlib.sha256(f'{kind}|{q}|{numbers}'.encode()).hexdigest()[:32]
    key = f'free_search:{who}:{signature}'
    if cache.get(key):
        return
    consume_for_request(request, kind)
    cache.set(key, 1, 600)


def usage_summary(user) -> dict:
    today = timezone.localdate()
    period = current_period(today)
    daily_used = dict(
        UsageCounter.objects.filter(user=user, period_start=today, kind__in=DAILY_KINDS).values_list('kind', 'count')
    )
    monthly_used = dict(
        UsageCounter.objects.filter(user=user, period_start=period).exclude(kind__in=DAILY_KINDS).values_list('kind', 'count')
    )
    limits = limits_for(user)
    return {
        'plan': user.tier,
        'period_start': period,
        'renews_on': next_period(period),
        'items': [
            {
                'kind': kind,
                'label': label,
                'period': 'daily' if kind in DAILY_KINDS else 'monthly',
                'used': (daily_used if kind in DAILY_KINDS else monthly_used).get(kind, 0),
                'limit': limits.get(kind),
            }
            for kind, label in KIND_LABELS.items()
        ],
    }
