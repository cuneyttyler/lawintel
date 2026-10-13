from rest_framework import serializers

from apps.api.ownership import OwnedRelationsMixin

from .models import AIProviderConfig, ChatMessage, ChatSession


class AIProviderConfigSerializer(serializers.ModelSerializer):
    """`api_key` is write-only and never round-tripped back — GET responses
    show `key_hint` (last 4 chars behind bullets) instead, so the admin
    panel can display "a key is configured, ending in ...ab12" without the
    full secret ever reaching the browser again after the initial save."""

    api_key = serializers.CharField(write_only=True, required=True)
    key_hint = serializers.SerializerMethodField()
    provider_display = serializers.CharField(source='get_provider_display', read_only=True)

    class Meta:
        model = AIProviderConfig
        fields = ['id', 'provider', 'provider_display', 'model', 'api_key', 'key_hint', 'is_active', 'updated_at']
        read_only_fields = ['id', 'is_active', 'updated_at']

    def get_key_hint(self, obj):
        return obj.masked_key_hint()

    def create(self, validated_data):
        raw_key = validated_data.pop('api_key')
        instance = AIProviderConfig(**validated_data)
        instance.set_api_key(raw_key)
        instance.updated_by = self.context['request'].user
        instance.save()
        return instance


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ['id', 'role', 'content', 'citations', 'verification', 'incomplete', 'created_at']
        read_only_fields = fields


class ChatSessionSerializer(OwnedRelationsMixin, serializers.ModelSerializer):
    owned_relations = {'scope_matter': 'owner', 'scope_upload': 'owner'}

    class Meta:
        model = ChatSession
        fields = ['id', 'title', 'scope_document', 'scope_matter', 'scope_upload', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class ChatSessionDetailSerializer(ChatSessionSerializer):
    messages = ChatMessageSerializer(many=True, read_only=True)

    class Meta(ChatSessionSerializer.Meta):
        fields = ChatSessionSerializer.Meta.fields + ['messages']
