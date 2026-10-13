"""Model factories shared by every test module. Each factory builds the
smallest valid row; tests set only the fields they are about."""

from datetime import date

import factory
from django.contrib.auth import get_user_model

from apps.documents.models import Document
from apps.jurisdictions.models import Country, Source, SourceType
from apps.search.text import compute_content_hash, normalize_turkish


def _letters(n: int) -> str:
    """A distinct word per sequence number, with no digits in it: duplicate
    detection treats every digit as the same character, so numbered default
    texts would all collapse into one search result."""
    word = ''
    n += 1
    while n:
        n, remainder = divmod(n - 1, 26)
        word = chr(ord('a') + remainder) + word
    return word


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
    full_text = factory.Sequence(lambda n: f'Benzersiz karar metni {_letters(n)}.')
    content_hash = factory.LazyAttribute(lambda o: compute_content_hash(o.full_text))
    normalized_text = factory.LazyAttribute(lambda o: normalize_turkish(f'{o.title} {o.full_text}'))


# --- practice / chat / UYAP -------------------------------------------------

from apps.practice.models import Deadline, DeadlineRule, Folder, LibraryItem, Matter, PetitionTemplate  # noqa: E402
from apps.rag.models import ChatSession  # noqa: E402
from apps.uyap.models import CaseFile  # noqa: E402


class CaseFileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CaseFile

    owner = factory.SubFactory(UserFactory)
    uyap_dosya_no = factory.Sequence(lambda n: f'2026/{n}')
    mahkeme = 'İstanbul 4. Asliye Hukuk Mahkemesi'


class MatterFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Matter

    owner = factory.SubFactory(UserFactory)
    title = factory.Sequence(lambda n: f'Dosya {n}')


class FolderFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Folder

    owner = factory.SubFactory(UserFactory)
    name = factory.Sequence(lambda n: f'Klasör {n}')


class LibraryItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = LibraryItem

    owner = factory.SubFactory(UserFactory)
    document = factory.SubFactory(DocumentFactory)


class DeadlineRuleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DeadlineRule
        django_get_or_create = ('key',)

    key = 'istinaf_suresi_hmk'
    name = 'İstinaf Başvuru Süresi'
    base_event = 'Kararın Tebliği'
    offset_days = 14


class DeadlineFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Deadline

    owner = factory.SubFactory(UserFactory)
    title = factory.Sequence(lambda n: f'Görev {n}')
    due_date = date(2026, 12, 1)


class PetitionTemplateFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PetitionTemplate
        django_get_or_create = ('key',)

    key = 'dava_dilekcesi'
    title = 'Dava Dilekçesi'
    body_template = '{{mahkeme_adi}} — DAVACI: {{davaci_adi}}'
    merge_fields = ['mahkeme_adi', 'davaci_adi']


class ChatSessionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ChatSession

    owner = factory.SubFactory(UserFactory)
