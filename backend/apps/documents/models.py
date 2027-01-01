import uuid

from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import models
from pgvector.django import HnswIndex, VectorField

from apps.jurisdictions.models import Source
from apps.search.text import compute_content_hash, normalize_turkish


# Qwen/Qwen3-Embedding-0.6B (apps.search.embeddings).
EMBEDDING_DIMENSIONS = 1024


class Document(models.Model):
    """Normalized decision or legislation text (technical.md §4).
    Populated by ingestion adapters; for this MVP slice also seeded manually
    via `seed_sample_data` so search/chat have real content to run against."""

    class DocType(models.TextChoices):
        DECISION = 'decision', 'Karar'
        LEGISLATION = 'legislation', 'Mevzuat'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(Source, on_delete=models.CASCADE, related_name='documents')
    external_id = models.CharField(max_length=255)
    url = models.URLField(blank=True)
    title = models.CharField(max_length=500)
    doc_type = models.CharField(max_length=20, choices=DocType.choices)

    # Decision-specific (blank for legislation)
    court_chamber = models.CharField(max_length=150, blank=True)
    decision_date = models.DateField(null=True, blank=True)
    esas_no = models.CharField(max_length=50, blank=True)
    karar_no = models.CharField(max_length=50, blank=True)

    # Legislation-specific (blank for decisions). mevzuat.gov.tr's own search
    # API returns this as a ready-made human-readable string
    # (`mevzuatTurEnumString`, e.g. "Kanunlar", "Kurum ve Kuruluş
    # Yönetmelikleri") — captured verbatim rather than mapped through a
    # hand-maintained numeric-code table, so it's never wrong even though we
    # never enumerated every possible code (product.md §14.4, lawyer
    # feedback #7-8: mevzuat norm hierarchy).
    norm_type = models.CharField(max_length=100, blank=True)

    # Whether the decision is final, where the source says so (UYAP Emsal
    # reports 'KESİNLEŞTİ' / 'KESİNLEŞMEDİ' per decision). Stored verbatim;
    # it is the status as of `fetched_at`, not a live value.
    finality = models.CharField(max_length=30, blank=True)

    full_text = models.TextField()
    # Read from the text by rule (apps.documents.extraction): for a decision
    # the case type, filing date, outcome hint, appeal route, cited laws,
    # articles and decisions; for a law its number, adoption date and
    # Official Gazette; `listing` holds the source's values where they
    # disagreed with the text, `source` what the source's API added.
    facts = models.JSONField(default=dict, blank=True)
    # Why this document may not be what it seems: e.g. "listing_esas_no"
    # (the text's number differed from the listing's and was used),
    # "no_date" (no decision date anywhere).
    quality_issues = models.JSONField(default=list, blank=True)
    # AI-generated on first request (apps.documents.summaries) and kept:
    # a short summary, what the dispute is about, and how it ended. Always
    # shown labelled as machine-written. `summary_flags` lists references
    # in the summary that could not be found in the text it summarises.
    summary = models.TextField(blank=True)
    dispute_subject = models.CharField(max_length=500, blank=True)
    outcome = models.CharField(max_length=300, blank=True)
    summary_generated_at = models.DateTimeField(null=True, blank=True)
    summary_model = models.CharField(max_length=100, blank=True)
    summary_flags = models.JSONField(default=list, blank=True)
    content_hash = models.CharField(max_length=64, blank=True)
    # Diacritic-folded, lowercased `title + full_text`, kept in sync at
    # ingestion — SQLite's `icontains` does plain substring matching, so a
    # query typed without Turkish characters ("guncellenmesi") could never
    # match real content that has them ("güncellenmesi") without this shadow
    # field to filter against instead (apps.search.text.normalize_turkish).
    normalized_text = models.TextField(blank=True)
    # Document-level semantic embedding for Deep Search (product.md §14.2) —
    # deliberately separate from DocumentChunk.embedding, which stays
    # reserved for future chunk-level RAG grounding once a chunking
    # pipeline exists. Search results are Document rows, so Deep Search
    # reranks at that same granularity rather than requiring chunking to be
    # built first. Filled in by apps.search.tasks.embed_pending_documents
    # shortly after ingestion, never during it, so a crawl does not depend
    # on the embedding model being loadable or fast.
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS, null=True, blank=True)
    # Full-text index, maintained by PostgreSQL itself (a stored generated
    # column), so no code path can leave it stale. Three parts:
    #   - title and body under the `turkish` configuration (stemmed), the
    #     title weighted above the body;
    #   - the diacritic-folded text under `simple` (unstemmed), so a query
    #     typed without Turkish characters, or as a word prefix, still has
    #     something exact to match against.
    search_vector = models.GeneratedField(
        expression=(
            SearchVector('title', config='turkish', weight='A')
            + SearchVector('full_text', config='turkish', weight='B')
            + SearchVector('normalized_text', config='simple', weight='D')
        ),
        output_field=SearchVectorField(),
        db_persist=True,
    )
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('source', 'external_id')
        ordering = ['-decision_date', '-fetched_at']
        indexes = [
            GinIndex(fields=['search_vector'], name='document_search_vector_gin'),
            HnswIndex(
                name='document_embedding_hnsw', fields=['embedding'],
                m=16, ef_construction=64, opclasses=['vector_cosine_ops'],
            ),
            models.Index(fields=['esas_no'], name='document_esas_no_idx'),
            models.Index(fields=['karar_no'], name='document_karar_no_idx'),
            models.Index(fields=['-decision_date'], name='document_decision_date_idx'),
            models.Index(fields=['source', 'court_chamber'], name='document_source_chamber_idx'),
        ]

    def save(self, *args, **kwargs):
        # Derived on every save, whoever the caller is. Search matches
        # against `normalized_text` and duplicate collapsing against
        # `content_hash`, so a row saved without them is silently
        # unfindable — which is what happened to everything created by
        # `seed_sample_data` on a fresh database.
        self.normalized_text = normalize_turkish(f'{self.title} {self.full_text}')
        self.content_hash = compute_content_hash(self.full_text)
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and {'title', 'full_text'} & set(update_fields):
            kwargs['update_fields'] = list({*update_fields, 'normalized_text', 'content_hash'})
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class LegislationArticle(models.Model):
    """A single madde within a legislation Document, for article-level citation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='articles')
    article_no = models.CharField(max_length=30)
    text = models.TextField()

    def __str__(self):
        return f'{self.document.title} md.{self.article_no}'


class DocumentChunk(models.Model):
    """Retrieval unit for RAG (technical.md §6/§7). `embedding` is a JSON float
    array placeholder for this SQLite-based MVP slice; swap for a pgvector
    column (technical.md §13 open decision) once on Postgres — retrieval calls
    go through `apps.search.retrieval` so that swap doesn't touch call sites."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='chunks')
    chunk_index = models.PositiveIntegerField()
    text = models.TextField()
    token_count = models.PositiveIntegerField(default=0)
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS, null=True, blank=True)

    class Meta:
        ordering = ['document', 'chunk_index']
        indexes = [
            HnswIndex(
                name='chunk_embedding_hnsw',
                fields=['embedding'],
                m=16,
                ef_construction=64,
                opclasses=['vector_cosine_ops'],
            ),
        ]

    def __str__(self):
        return f'{self.document_id}#{self.chunk_index}'


class CitationLink(models.Model):
    """Edge in the citation graph: a decision citing another decision or a
    legislation article (product.md §6 — what makes grounded AI answers possible)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    from_document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='citations_out')
    to_document = models.ForeignKey(
        Document, on_delete=models.CASCADE, related_name='citations_in', null=True, blank=True
    )
    to_article = models.ForeignKey(
        LegislationArticle, on_delete=models.CASCADE, related_name='cited_by', null=True, blank=True
    )
    citation_text = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f'{self.from_document_id} -> {self.to_document_id or self.to_article_id}'


class SearchHistory(models.Model):
    """Per-user search history for Karar Arama and Mevzuat Arama."""

    class Kind(models.TextChoices):
        KARAR = 'karar', 'Karar Arama'
        MEVZUAT = 'mevzuat', 'Mevzuat Arama'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey('accounts.User', on_delete=models.CASCADE, related_name='search_history')
    kind = models.CharField(max_length=16, choices=Kind.choices, db_index=True)
    query = models.CharField(max_length=500)
    filters = models.JSONField(default=dict, blank=True)
    result_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'kind', '-created_at']),
        ]

    def __str__(self):
        return f'{self.user_id} [{self.kind}] {self.query[:50]}'
