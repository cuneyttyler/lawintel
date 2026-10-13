from rest_framework import serializers

from .models import CaseDocumentSync, CaseEvent, CaseFile, CaseHearing, UyapBridgeDevice


class UyapBridgeDeviceSerializer(serializers.ModelSerializer):
    synced_case_files = serializers.SerializerMethodField()

    class Meta:
        model = UyapBridgeDevice
        fields = [
            'id', 'name', 'created_at', 'last_sync_at', 'last_success_at',
            'last_error', 'last_error_at', 'revoked_at', 'synced_case_files',
        ]
        read_only_fields = fields

    def get_synced_case_files(self, obj) -> int:
        # Per owner, not per device: dosyalar belong to the lawyer, and two
        # paired browsers sync the same ones.
        return CaseFile.objects.filter(owner=obj.owner).count()


class CaseHearingSerializer(serializers.ModelSerializer):
    class Meta:
        model = CaseHearing
        fields = ['id', 'hearing_date', 'note', 'source']


class CaseEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = CaseEvent
        fields = ['id', 'event_date', 'description']


class CaseDocumentSyncSerializer(serializers.ModelSerializer):
    has_text = serializers.SerializerMethodField()

    class Meta:
        model = CaseDocumentSync
        fields = ['id', 'uyap_evrak_id', 'title', 'fetched_at', 'has_text']

    def get_has_text(self, obj) -> bool:
        return bool(obj.full_text.strip())


class CaseFileSerializer(serializers.ModelSerializer):
    hearings = CaseHearingSerializer(many=True, read_only=True)
    events = CaseEventSerializer(many=True, read_only=True)
    synced_documents = CaseDocumentSyncSerializer(many=True, read_only=True)

    class Meta:
        model = CaseFile
        fields = [
            'id', 'uyap_dosya_no', 'mahkeme', 'dosya_turu', 'taraflar',
            'last_synced_at', 'hearings', 'events', 'synced_documents',
        ]
