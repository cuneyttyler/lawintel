from rest_framework import serializers

from .models import CaseDocumentSync, CaseFile, CaseHearing, UyapBridgeDevice


class UyapBridgeDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = UyapBridgeDevice
        fields = ['id', 'name', 'created_at', 'last_sync_at', 'revoked_at']
        read_only_fields = fields


class CaseHearingSerializer(serializers.ModelSerializer):
    class Meta:
        model = CaseHearing
        fields = ['id', 'hearing_date', 'note', 'source']


class CaseDocumentSyncSerializer(serializers.ModelSerializer):
    class Meta:
        model = CaseDocumentSync
        fields = ['id', 'uyap_evrak_id', 'title', 'fetched_at']


class CaseFileSerializer(serializers.ModelSerializer):
    hearings = CaseHearingSerializer(many=True, read_only=True)
    synced_documents = CaseDocumentSyncSerializer(many=True, read_only=True)

    class Meta:
        model = CaseFile
        fields = [
            'id', 'uyap_dosya_no', 'mahkeme', 'dosya_turu', 'taraflar',
            'last_synced_at', 'hearings', 'synced_documents',
        ]
