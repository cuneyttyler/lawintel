from rest_framework import serializers

from apps.api.ownership import OwnedRelationsMixin
from apps.documents.serializers import DocumentListSerializer

from .models import (
    Deadline,
    DeadlineRule,
    Draft,
    Folder,
    LibraryItem,
    Matter,
    MatterLink,
    PetitionTemplate,
    UploadedDocument,
)


class MatterSerializer(OwnedRelationsMixin, serializers.ModelSerializer):
    owned_relations = {'case_file': 'owner'}

    class Meta:
        model = Matter
        fields = ['id', 'title', 'stage', 'case_file', 'client_name', 'notes', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class MatterLinkSerializer(OwnedRelationsMixin, serializers.ModelSerializer):
    owned_relations = {'matter': 'owner', 'chat_session': 'owner'}

    document_detail = DocumentListSerializer(source='document', read_only=True)

    class Meta:
        model = MatterLink
        fields = ['id', 'matter', 'document', 'document_detail', 'chat_session', 'created_at']
        read_only_fields = ['id', 'created_at']


class MatterDetailSerializer(MatterSerializer):
    links = MatterLinkSerializer(many=True, read_only=True)

    class Meta(MatterSerializer.Meta):
        fields = MatterSerializer.Meta.fields + ['links']


class FolderSerializer(OwnedRelationsMixin, serializers.ModelSerializer):
    owned_relations = {'parent': 'owner'}

    item_count = serializers.IntegerField(source='items.count', read_only=True)

    class Meta:
        model = Folder
        fields = ['id', 'name', 'parent', 'shared_with_org', 'item_count', 'created_at']
        read_only_fields = ['id', 'created_at']


class LibraryItemSerializer(OwnedRelationsMixin, serializers.ModelSerializer):
    owned_relations = {'folder': 'owner'}

    document_detail = DocumentListSerializer(source='document', read_only=True)

    class Meta:
        model = LibraryItem
        fields = ['id', 'folder', 'document', 'document_detail', 'note', 'tags', 'created_at']
        read_only_fields = ['id', 'created_at']


class DeadlineRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeadlineRule
        fields = ['key', 'name', 'base_event', 'offset_days', 'description']


class DeadlineSerializer(OwnedRelationsMixin, serializers.ModelSerializer):
    owned_relations = {'matter': 'owner'}

    rule_detail = DeadlineRuleSerializer(source='rule', read_only=True)

    class Meta:
        model = Deadline
        fields = [
            'id', 'matter', 'title', 'due_date', 'rule', 'rule_detail',
            'source', 'reminder_offsets', 'status', 'hearing', 'created_at',
        ]
        read_only_fields = ['id', 'source', 'hearing', 'created_at']


class PetitionTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = PetitionTemplate
        fields = ['key', 'title', 'category', 'body_template', 'merge_fields']


class UploadedDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = UploadedDocument
        fields = ['id', 'title', 'original_name', 'size', 'matter', 'text_status', 'analyzed_at', 'created_at']
        read_only_fields = fields


class UploadedDocumentDetailSerializer(UploadedDocumentSerializer):
    class Meta(UploadedDocumentSerializer.Meta):
        fields = UploadedDocumentSerializer.Meta.fields + ['full_text', 'summary', 'chronology']
        read_only_fields = fields


class DraftSerializer(OwnedRelationsMixin, serializers.ModelSerializer):
    owned_relations = {'matter': 'owner'}

    class Meta:
        model = Draft
        fields = ['id', 'title', 'matter', 'template', 'values', 'body', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']
        extra_kwargs = {'body': {'required': False}}
