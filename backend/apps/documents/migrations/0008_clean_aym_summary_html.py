from django.db import migrations


def clean(apps, schema_editor):
    """AYM summaries were stored as the HTML the site sends them in
    ("<p>... m&uuml;lkiyet ...</p>"): unreadable in the app, and a word
    with an entity in it could not be found by search."""
    from apps.search.adapters import _strip_html
    from apps.search.text import compute_content_hash, normalize_turkish

    Document = apps.get_model('documents', 'Document')
    for document in Document.objects.filter(source__key='tr-aym').only('id', 'title', 'full_text').iterator():
        text = _strip_html(document.full_text)
        if text != document.full_text:
            Document.objects.filter(id=document.id).update(
                full_text=text, normalized_text=normalize_turkish(f'{document.title} {text}'),
                content_hash=compute_content_hash(text), embedding=None,   # re-embedded from the clean text
            )


class Migration(migrations.Migration):

    dependencies = [
        ('documents', '0007_document_dispute_subject_document_outcome_and_more'),
    ]

    operations = [migrations.RunPython(clean, migrations.RunPython.noop)]
