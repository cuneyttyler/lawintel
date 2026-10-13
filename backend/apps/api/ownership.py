from rest_framework import serializers


class OwnedRelationsMixin:
    """Rejects a write that points one of the serializer's relation fields
    at another user's object.

    Filtering a viewset's queryset by owner only protects the object being
    read or written. It says nothing about the foreign keys in the request
    body: without this check a user could, for example, open a chat scoped
    to someone else's matter and have its synced UYAP documents retrieved
    as sources.

    `owned_relations` maps a field name to the attribute path from the
    related object to its owning user, e.g. {'matter': 'owner'}.
    """

    owned_relations: dict[str, str] = {}

    def validate(self, attrs):
        attrs = super().validate(attrs)
        user = self.context['request'].user
        for field, owner_path in self.owned_relations.items():
            related = attrs.get(field)
            if related is None:
                continue
            owner = related
            for part in owner_path.split('__'):
                owner = getattr(owner, part)
            if owner.pk != user.pk:
                # Same answer as for an id that does not exist at all, so
                # the response does not confirm that the object is real.
                raise serializers.ValidationError({field: ['Geçersiz değer - obje bulunamadı.']})
        return attrs
