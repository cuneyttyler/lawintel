from django.db import models


class SearchMiss(models.Model):
    """A query that found nothing in our own index. Two uses: the crawler
    takes these as seed keywords, so what users look for and we lack gets
    crawled; and the admin can see what the corpus is missing."""

    # Diacritic-folded, lowercased, whitespace-collapsed form — the key.
    normalized_query = models.CharField(max_length=255, unique=True)
    query = models.CharField(max_length=255)  # as last typed
    doc_type = models.CharField(max_length=20, blank=True)
    count = models.PositiveIntegerField(default=1)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    # Set once a crawl has used this query as a seed keyword.
    crawled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-count', '-last_seen']

    def __str__(self):
        return f'{self.query} ({self.count})'
