from rest_framework import serializers

from .models import Country, Source, SourceType


class CountrySerializer(serializers.ModelSerializer):
    class Meta:
        model = Country
        fields = ['code', 'name', 'locale']


class SourceSerializer(serializers.ModelSerializer):
    country = CountrySerializer(read_only=True)
    source_type = serializers.SlugRelatedField(slug_field='key', read_only=True)

    class Meta:
        model = Source
        fields = ['id', 'key', 'name', 'country', 'source_type', 'base_url', 'last_synced_at', 'is_active']
