from django.db import migrations

SOURCE_TYPES = [('court_decision', 'Mahkeme Kararı'), ('legislation', 'Mevzuat')]

# key, source type, name, base URL
SOURCES = [
    ('tr-yargitay', 'court_decision', 'Yargıtay', 'https://karararama.yargitay.gov.tr'),
    ('tr-danistay', 'court_decision', 'Danıştay', 'https://karararama.danistay.gov.tr'),
    ('tr-aym', 'court_decision', 'Anayasa Mahkemesi', 'https://www.aym.gov.tr'),
    ('tr-emsal', 'court_decision', 'Bölge Adliye ve İlk Derece Mahkemeleri (UYAP Emsal)', 'https://emsal.uyap.gov.tr'),
    ('tr-mevzuat', 'legislation', 'Mevzuat Bilgi Sistemi', 'https://www.mevzuat.gov.tr'),
]


def create_sources(apps, schema_editor):
    """The sources the code has adapters for. Until now they only existed
    if someone had run the sample-data seed, so a fresh production database
    had nothing to crawl into."""
    Country = apps.get_model('jurisdictions', 'Country')
    SourceType = apps.get_model('jurisdictions', 'SourceType')
    Source = apps.get_model('jurisdictions', 'Source')

    country, _ = Country.objects.get_or_create(code='TR', defaults={'name': 'Türkiye', 'locale': 'tr-TR'})
    types = {key: SourceType.objects.get_or_create(key=key, defaults={'name': name})[0] for key, name in SOURCE_TYPES}
    for key, type_key, name, base_url in SOURCES:
        Source.objects.get_or_create(
            key=key, defaults={'country': country, 'source_type': types[type_key], 'name': name, 'base_url': base_url},
        )


class Migration(migrations.Migration):
    dependencies = [('jurisdictions', '0001_initial')]
    operations = [migrations.RunPython(create_sources, migrations.RunPython.noop)]
