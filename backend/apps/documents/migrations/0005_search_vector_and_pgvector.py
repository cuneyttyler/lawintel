import django.contrib.postgres.indexes
import django.contrib.postgres.search
import pgvector.django
from django.db import migrations, models
from pgvector.django import VectorExtension


class Migration(migrations.Migration):
    """Moves search onto PostgreSQL's own machinery: the embedding becomes a
    pgvector column with an HNSW index (was a JSON array compared in
    Python), and a generated tsvector column with a GIN index replaces
    substring scans. Existing embeddings are carried over, not recomputed."""

    dependencies = [
        ('documents', '0004_document_normalized_text'),
    ]

    operations = [
        VectorExtension(),
        migrations.AddField(
            model_name='document',
            name='embedding_vec',
            field=pgvector.django.VectorField(blank=True, dimensions=384, null=True),
        ),
        migrations.RunSQL(
            sql="""
                UPDATE documents_document
                   SET embedding_vec = (embedding::text)::vector
                 WHERE embedding IS NOT NULL
                   AND jsonb_typeof(embedding) = 'array'
                   AND jsonb_array_length(embedding) = 384
            """,
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.RemoveField(model_name='document', name='embedding'),
        migrations.RenameField(model_name='document', old_name='embedding_vec', new_name='embedding'),
        migrations.AddField(
            model_name='document',
            name='finality',
            field=models.CharField(blank=True, max_length=30),
        ),
        migrations.AddField(
            model_name='document',
            name='search_vector',
            field=models.GeneratedField(
                db_persist=True,
                expression=django.contrib.postgres.search.CombinedSearchVector(
                    django.contrib.postgres.search.CombinedSearchVector(
                        django.contrib.postgres.search.SearchVector('title', config='turkish', weight='A'),
                        '||',
                        django.contrib.postgres.search.SearchVector('full_text', config='turkish', weight='B'),
                        django.contrib.postgres.search.SearchConfig('turkish'),
                    ),
                    '||',
                    django.contrib.postgres.search.SearchVector('normalized_text', config='simple', weight='D'),
                    django.contrib.postgres.search.SearchConfig('turkish'),
                ),
                output_field=django.contrib.postgres.search.SearchVectorField(),
            ),
        ),
        migrations.AddIndex(
            model_name='document',
            index=django.contrib.postgres.indexes.GinIndex(fields=['search_vector'], name='document_search_vector_gin'),
        ),
        migrations.AddIndex(
            model_name='document',
            index=pgvector.django.HnswIndex(
                ef_construction=64, fields=['embedding'], m=16,
                name='document_embedding_hnsw', opclasses=['vector_cosine_ops'],
            ),
        ),
        migrations.AddIndex(
            model_name='document',
            index=models.Index(fields=['esas_no'], name='document_esas_no_idx'),
        ),
        migrations.AddIndex(
            model_name='document',
            index=models.Index(fields=['karar_no'], name='document_karar_no_idx'),
        ),
    ]
