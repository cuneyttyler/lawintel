"""Model factories shared by every test module. Each factory builds the
smallest valid row; tests set only the fields they are about."""

from datetime import date

import factory
from django.contrib.auth import get_user_model

from apps.documents.models import Document
from apps.jurisdictions.models import Country, Source, SourceType
from apps.search.text import compute_content_hash, normalize_turkish


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f'user{n}@example.com')
    username = factory.Sequence(lambda n: f'user{n}')

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        self.set_password(extracted or 'correct-horse-battery')
        if create:
            self.save()


class CountryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Country
        django_get_or_create = ('code',)

    code = 'TR'
    name = 'Türkiye'


class SourceTypeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SourceType
        django_get_or_create = ('key',)

    key = 'court_decision'
    name = 'Mahkeme Kararı'


class SourceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Source
        django_get_or_create = ('key',)

    country = factory.SubFactory(CountryFactory)
    source_type = factory.SubFactory(SourceTypeFactory)
    key = 'tr-yargitay'
    name = 'Yargıtay'


class DocumentFactory(factory.django.DjangoModelFactory):
    """A court decision by default. `content_hash` and `normalized_text` are
    derived from the text the same way every ingestion path derives them, so
    search and dedup behave in tests as they do on real rows."""

    class Meta:
        model = Document

    source = factory.SubFactory(SourceFactory)
    external_id = factory.Sequence(lambda n: f'doc-{n}')
    title = factory.Sequence(lambda n: f'Karar {n}')
    doc_type = Document.DocType.DECISION
    court_chamber = '3. Hukuk Dairesi'
    decision_date = date(2024, 1, 15)
    esas_no = factory.Sequence(lambda n: f'2023/{1000 + n}')
    karar_no = factory.Sequence(lambda n: f'2024/{2000 + n}')
    full_text = factory.Sequence(lambda n: f'Karar metni {n}: kira sözleşmesinin feshi hakkında.')
    content_hash = factory.LazyAttribute(lambda o: compute_content_hash(o.full_text))
    normalized_text = factory.LazyAttribute(lambda o: normalize_turkish(f'{o.title} {o.full_text}'))
