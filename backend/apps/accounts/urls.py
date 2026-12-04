from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    AdminUsageStatsView,
    LoginView,
    MeView,
    PaddleCheckoutView,
    PaddleWebhookView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    PlansView,
    RegisterView,
    ResendVerificationView,
    UsageView,
    VerifyEmailView,
)

urlpatterns = [
    path('register/', RegisterView.as_view(), name='auth-register'),
    path('login/', LoginView.as_view(), name='auth-login'),
    path('refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
    path('me/', MeView.as_view(), name='auth-me'),
    path('plans/', PlansView.as_view(), name='auth-plans'),
    path('usage/', UsageView.as_view(), name='auth-usage'),
    path('verify-email/', VerifyEmailView.as_view(), name='auth-verify-email'),
    path('resend-verification/', ResendVerificationView.as_view(), name='auth-resend-verification'),
    path('password-reset/', PasswordResetRequestView.as_view(), name='auth-password-reset'),
    path('password-reset/confirm/', PasswordResetConfirmView.as_view(), name='auth-password-reset-confirm'),
    path('password-change/', PasswordChangeView.as_view(), name='auth-password-change'),
    path('billing/paddle/checkout/', PaddleCheckoutView.as_view(), name='paddle-checkout'),
    path('billing/paddle/webhook/', PaddleWebhookView.as_view(), name='paddle-webhook'),
    path('admin/usage-stats/', AdminUsageStatsView.as_view(), name='admin-usage-stats'),
]
