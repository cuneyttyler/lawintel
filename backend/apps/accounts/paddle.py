"""Paddle Billing integration for LawIntel Pro subscriptions."""

import hashlib
import hmac
import os

import httpx

from .models import User


def _paddle_base_url() -> str:
    env = os.environ.get('PADDLE_ENV', 'sandbox').lower()
    return 'https://api.paddle.com' if env == 'production' else 'https://sandbox-api.paddle.com'


def create_checkout_transaction(user: User, price_id: str | None = None) -> dict:
    """Create a Paddle transaction for Pro checkout and return its checkout URL."""
    api_key = os.environ.get('PADDLE_API_KEY', '')
    pid = price_id or os.environ.get('PADDLE_PRO_PRICE_ID', '')
    if not api_key or not pid:
        raise ValueError('Paddle API key or price ID is not configured.')

    payload = {
        'items': [{'price_id': pid, 'quantity': 1}],
        'custom_data': {'user_id': str(user.id), 'email': user.email},
    }
    resp = httpx.post(
        f'{_paddle_base_url()}/transactions',
        headers={
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
        },
        json=payload,
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json().get('data', {})
    return {
        'transaction_id': data.get('id'),
        'checkout_url': (data.get('checkout') or {}).get('url'),
    }


def verify_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    """Verify Paddle-Signature header (`ts=...;h1=...`)."""
    secret = os.environ.get('PADDLE_WEBHOOK_SECRET', '')
    if not secret or not signature_header:
        return False

    parts = dict(
        item.split('=', 1)
        for item in signature_header.split(';')
        if '=' in item
    )
    ts = parts.get('ts', '')
    h1 = parts.get('h1', '')
    if not ts or not h1:
        return False

    signed_payload = f'{ts}:'.encode('utf-8') + raw_body
    expected = hmac.new(secret.encode('utf-8'), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, h1)


def handle_webhook_event(payload: dict) -> str:
    """Update user tier based on Paddle subscription/transaction webhook events."""
    event_type = payload.get('event_type', '')
    data = payload.get('data') or {}
    custom_data = data.get('custom_data') or {}
    user_id = custom_data.get('user_id')
    email = custom_data.get('email')

    user = None
    if user_id:
        user = User.objects.filter(pk=user_id).first()
    if user is None and email:
        user = User.objects.filter(email__iexact=email).first()
    if user is None:
        return 'ignored:user_not_found'

    if event_type in ('subscription.activated', 'subscription.resumed', 'transaction.completed'):
        if user.tier != User.Tier.PRO:
            user.tier = User.Tier.PRO
            user.save(update_fields=['tier'])
        return 'upgraded:pro'

    if event_type in ('subscription.canceled', 'subscription.paused', 'subscription.past_due'):
        if user.tier != User.Tier.FREE:
            user.tier = User.Tier.FREE
            user.save(update_fields=['tier'])
        return 'downgraded:free'

    return f'ignored:{event_type}'
