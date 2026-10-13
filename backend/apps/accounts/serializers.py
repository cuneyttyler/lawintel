from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import serializers

from .models import Notification

User = get_user_model()


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'kind', 'title', 'body', 'link', 'created_at', 'read_at']
        read_only_fields = fields


class UserSerializer(serializers.ModelSerializer):
    email_verified = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'username', 'first_name', 'last_name',
            'tier', 'default_response_mode', 'organization', 'is_staff', 'email_verified',
        ]
        # The address is the sign-in name and what verification is about;
        # changing it is not offered yet.
        read_only_fields = ['id', 'email', 'tier', 'organization', 'is_staff']

    def get_email_verified(self, user) -> bool:
        return user.email_verified_at is not None


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    accept_terms = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = User
        fields = ['email', 'username', 'first_name', 'last_name', 'password', 'accept_terms']

    def validate_accept_terms(self, value):
        if not value:
            raise serializers.ValidationError('Kayıt olmak için Kullanım Koşulları ve KVKK Aydınlatma Metni kabul edilmelidir.')
        return value

    def validate(self, attrs):
        # Validated here, not on the field, so the similarity check can see
        # the rest of the registration: a field-level validator only gets the
        # password itself and would accept one identical to the email.
        candidate = User(**{k: v for k, v in attrs.items() if k not in ('password', 'accept_terms')})
        try:
            validate_password(attrs['password'], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': list(exc.messages)})
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(
            email=validated_data['email'],
            username=validated_data['username'],
            first_name=validated_data.get('first_name', ''),
            last_name=validated_data.get('last_name', ''),
            password=validated_data['password'],
            terms_accepted_at=timezone.now(), terms_version=settings.TERMS_VERSION,
        )
