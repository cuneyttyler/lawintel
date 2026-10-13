from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import generics, mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.api.throttling import AddressThrottle

from . import emails, plans
from .models import Notification
from .serializers import NotificationSerializer, RegisterSerializer, UserSerializer

User = get_user_model()


def _tokens(user) -> dict:
    refresh = RefreshToken.for_user(user)
    return {'access': str(refresh.access_token), 'refresh': str(refresh)}


def _password_errors(password: str, user) -> list[str]:
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        return list(exc.messages)
    return []


class LoginView(TokenObtainPairView):
    throttle_classes = [AddressThrottle]
    throttle_scope = 'login'


class RegisterView(generics.CreateAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = RegisterSerializer
    throttle_classes = [AddressThrottle]
    throttle_scope = 'register'

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        emails.send_verification_email(user)
        return Response({'user': UserSerializer(user).data, **_tokens(user)}, status=201)


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request):
        """Closes the account and removes everything it owns: matters,
        library, tasks, chats, drafts, uploads and their files, UYAP devices
        and synced case data. The password is asked for again, so a session
        left open on a shared computer cannot do this. Not reversible."""
        user = request.user
        if not user.check_password(str(request.data.get('password') or '')):
            return Response({'password': ['Şifre hatalı.']}, status=400)
        files = [upload.file for upload in user.uploads.all() if upload.file]
        with transaction.atomic():
            user.delete()
        # After the rows are gone for certain: a file deleted before a
        # failed transaction would leave a row pointing at nothing.
        for stored in files:
            stored.delete(save=False)
        return Response(status=204)


class VerifyEmailView(APIView):
    """POST {token} — the link in the verification e-mail lands here."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [AddressThrottle]
    throttle_scope = 'login'

    def post(self, request):
        user = emails.user_for_verification_token(str(request.data.get('token') or ''))
        if user is None:
            return Response(
                {'detail': 'Doğrulama bağlantısı geçersiz veya süresi dolmuş. Ayarlar sayfasından yenisini isteyin.'},
                status=400,
            )
        if user.email_verified_at is None:
            user.email_verified_at = timezone.now()
            user.save(update_fields=['email_verified_at'])
        return Response({'email': user.email, 'verified': True})


class ResendVerificationView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AddressThrottle]
    throttle_scope = 'password_reset'

    def post(self, request):
        if request.user.email_verified_at is None:
            emails.send_verification_email(request.user)
        return Response({'sent': request.user.email_verified_at is None})


class PasswordResetRequestView(APIView):
    """POST {email}. Always answers the same way, whether or not the
    address has an account, so this cannot be used to find out who does."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [AddressThrottle]
    throttle_scope = 'password_reset'

    def post(self, request):
        email = str(request.data.get('email') or '').strip()
        user = User.objects.filter(email__iexact=email, is_active=True).first() if email else None
        if user is not None and user.has_usable_password():
            emails.send_password_reset_email(user)
        return Response({'detail': 'Bu adrese kayıtlı bir hesap varsa şifre sıfırlama bağlantısı gönderildi.'})


class PasswordResetConfirmView(APIView):
    """POST {uid, token, password}."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [AddressThrottle]
    throttle_scope = 'login'

    def post(self, request):
        user = emails.user_for_reset(str(request.data.get('uid') or ''), str(request.data.get('token') or ''))
        if user is None:
            return Response(
                {'detail': 'Şifre sıfırlama bağlantısı geçersiz veya süresi dolmuş. Yeni bir bağlantı isteyin.'},
                status=400,
            )
        password = str(request.data.get('password') or '')
        errors = _password_errors(password, user)
        if errors:
            return Response({'password': errors}, status=400)
        user.set_password(password)
        # Whoever can open the link controls the mailbox, which is what
        # verification establishes.
        if user.email_verified_at is None:
            user.email_verified_at = timezone.now()
        user.save(update_fields=['password', 'email_verified_at'])
        return Response({'detail': 'Şifreniz değiştirildi. Yeni şifrenizle giriş yapabilirsiniz.'})


class PasswordChangeView(APIView):
    """POST {current_password, new_password}. Every token issued before the
    change stops working (SIMPLE_JWT CHECK_REVOKE_TOKEN), so other signed-in
    browsers are signed out; this one gets fresh tokens in the response."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AddressThrottle]
    throttle_scope = 'login'

    def post(self, request):
        user = request.user
        if not user.check_password(str(request.data.get('current_password') or '')):
            return Response({'current_password': ['Mevcut şifre hatalı.']}, status=400)
        new_password = str(request.data.get('new_password') or '')
        errors = _password_errors(new_password, user)
        if errors:
            return Response({'new_password': errors}, status=400)
        user.set_password(new_password)
        user.save(update_fields=['password'])
        return Response(_tokens(user))


class UsageView(APIView):
    """GET — the plan, and what has been used of this month's allowance."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(plans.usage_summary(request.user))


class PlansView(APIView):
    """GET — the plans and their monthly allowances, for the pricing page.
    Public. Prices are not here: they have not been set."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        limits = getattr(settings, 'PLAN_LIMITS', None) or plans.DEFAULT_PLAN_LIMITS
        return Response({
            'kinds': [{'kind': kind, 'label': label} for kind, label in plans.KIND_LABELS.items()],
            'plans': [{'key': key, 'limits': {kind: limits[key].get(kind) for kind in plans.KIND_LABELS}}
                      for key in ('free', 'pro', 'enterprise') if key in limits],
        })


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """The signed-in user's notifications, newest first. Read-only apart
    from marking them read."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(owner=self.request.user)

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data['unread'] = self.get_queryset().filter(read_at__isnull=True).count()
        return response

    @action(detail=True, methods=['post'])
    def read(self, request, pk=None):
        notification = self.get_object()
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=['read_at'])
        return Response(NotificationSerializer(notification).data)

    @action(detail=False, methods=['post'])
    def read_all(self, request):
        updated = self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response({'marked': updated})
