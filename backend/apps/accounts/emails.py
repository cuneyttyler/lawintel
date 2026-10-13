"""Account e-mails and the tokens in them.

Both tokens are stateless. The verification token is a signed, timestamped
"<user id>:<email>", so it stops working if the address changes. The reset
token is Django's own, which stops working once the password changes or the
user signs in again.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

User = get_user_model()

_VERIFY_SALT = 'accounts.verify-email'
VERIFY_MAX_AGE = 60 * 60 * 24 * 3   # three days


def verification_token(user) -> str:
    return signing.TimestampSigner(salt=_VERIFY_SALT).sign(f'{user.pk}:{user.email}')


def user_for_verification_token(token: str):
    """The user the token was issued to, or None if it is forged, expired,
    or was issued for an address the account no longer has."""
    try:
        value = signing.TimestampSigner(salt=_VERIFY_SALT).unsign(token, max_age=VERIFY_MAX_AGE)
    except signing.BadSignature:
        return None
    user_id, _, email = value.partition(':')
    return User.objects.filter(pk=user_id, email=email, is_active=True).first()


def send_verification_email(user) -> None:
    link = f'{settings.FRONTEND_URL}/eposta-dogrula?token={verification_token(user)}'
    send_mail(
        subject='Hukuk Asistanı: e-posta adresinizi doğrulayın',
        message=(
            'Merhaba,\n\nHukuk Asistanı hesabınız için e-posta adresinizi doğrulamak üzere aşağıdaki '
            f'bağlantıyı açın:\n\n{link}\n\nBağlantı üç gün geçerlidir. Bu hesabı siz açmadıysanız '
            'bu e-postayı yok sayabilirsiniz.'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[user.email], fail_silently=True,
    )


def reset_credentials(user) -> tuple[str, str]:
    return urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)


def user_for_reset(uid: str, token: str):
    try:
        user = User.objects.filter(pk=force_str(urlsafe_base64_decode(uid)), is_active=True).first()
    except (TypeError, ValueError, OverflowError, UnicodeDecodeError, Exception):  # noqa: BLE001 - any bad uid is just "no"
        return None
    if user is None or not default_token_generator.check_token(user, token):
        return None
    return user


def send_password_reset_email(user) -> None:
    uid, token = reset_credentials(user)
    link = f'{settings.FRONTEND_URL}/sifre-sifirla?uid={uid}&token={token}'
    send_mail(
        subject='Hukuk Asistanı: şifre sıfırlama',
        message=(
            'Merhaba,\n\nHukuk Asistanı hesabınız için şifre sıfırlama istendi. Yeni şifrenizi belirlemek '
            f'için aşağıdaki bağlantıyı açın:\n\n{link}\n\nBu isteği siz yapmadıysanız bu e-postayı yok '
            'sayabilirsiniz; şifreniz değişmez.'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[user.email], fail_silently=True,
    )
