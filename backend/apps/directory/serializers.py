from rest_framework import serializers

from .models import LawOffice, Lawyer


class LawOfficeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LawOffice
        fields = [
            'id', 'name', 'office_type', 'source_type',
            'email', 'phone', 'website', 'source_url',
            'city', 'district', 'address', 'latitude', 'longitude',
            'specialization', 'bar_number', 'is_verified',
            'created_at', 'updated_at',
        ]
        read_only_fields = fields


class LawyerSerializer(serializers.ModelSerializer):
    office_name = serializers.CharField(source='office.name', read_only=True)

    class Meta:
        model = Lawyer
        fields = [
            'id', 'name', 'office', 'office_name', 'source_type',
            'email', 'phone', 'linkedin_url', 'source_url',
            'city', 'district', 'address', 'specialization',
            'bar_number', 'is_verified',
            'created_at', 'updated_at',
        ]
        read_only_fields = fields


class LawOfficeSearchSerializer(serializers.Serializer):
    """Query params for searching law offices."""
    city = serializers.CharField(required=False, allow_blank=True)
    district = serializers.CharField(required=False, allow_blank=True)
    office_type = serializers.ChoiceField(
        choices=LawOffice.OfficeType.choices, required=False, allow_blank=True
    )
    source_type = serializers.ChoiceField(
        choices=LawOffice.SourceType.choices, required=False, allow_blank=True
    )
    q = serializers.CharField(required=False, allow_blank=True, help_text='Search in name/specialization')
    is_verified = serializers.BooleanField(required=False)
    limit = serializers.IntegerField(required=False, min_value=1, max_value=200, default=50)


class LawyerSearchSerializer(serializers.Serializer):
    """Query params for searching lawyers."""
    city = serializers.CharField(required=False, allow_blank=True)
    district = serializers.CharField(required=False, allow_blank=True)
    source_type = serializers.ChoiceField(
        choices=Lawyer.SourceType.choices, required=False, allow_blank=True
    )
    q = serializers.CharField(required=False, allow_blank=True, help_text='Search in name/specialization')
    bar_number = serializers.CharField(required=False, allow_blank=True)
    is_verified = serializers.BooleanField(required=False)
    limit = serializers.IntegerField(required=False, min_value=1, max_value=200, default=50)
