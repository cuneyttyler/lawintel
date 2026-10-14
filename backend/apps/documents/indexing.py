"""What happens to a document's text once it is stored: cleaned, read for
its facts (apps.documents.extraction), checked against what the source's
listing said, split into articles if it is legislation, and linked to the
decisions and laws it cites that are in the index.

Run on every document the crawler or live search stores, and over the
whole index by `manage.py reindex_documents`.
"""

import datetime

from django.db import transaction
from django.db.models import Q

from . import extraction
from .models import CitationLink, Document, LegislationArticle

# Fields the source's listing supplies and the text can contradict.
_LISTING_FIELDS = ('esas_no', 'karar_no', 'decision_date')


def index_document(document: Document, *, source_facts: dict | None = None) -> Document:
    """Brings `document` in line with its own text and saves it.

    Where the text states an esas number, karar number or decision date
    that differs from the listing's, the text wins: it is the decision we
    actually hold. The listing's values are kept in facts['listing'] and
    the field is named in `quality_issues`, so the disagreement is visible
    rather than silently resolved."""
    document.full_text = extraction.clean_text(document.full_text)
    issues: list[str] = []

    if document.doc_type == Document.DocType.DECISION:
        facts = extraction.extract_decision(document.full_text)
        # Compare with what the listing said. On a re-index the fields may
        # already hold the text's values; the listing's are in facts['listing'].
        listing = (document.facts or {}).get('listing') or {
            f: str(getattr(document, f) or '') for f in _LISTING_FIELDS}
        disagreements = extraction.compare_with_listing(
            facts, esas_no=listing['esas_no'], karar_no=listing['karar_no'], decision_date=listing['decision_date'] or None,
            text=document.full_text,
        )
        if (document.facts or {}).get('listing'):
            # Re-indexing after a better reading: fields corrected before
            # but no longer in disagreement go back to the listing's value.
            for field in set(_LISTING_FIELDS) - set(disagreements):
                if listing.get(field):
                    value = listing[field]
                    setattr(document, field, datetime.date.fromisoformat(value) if field == 'decision_date' else value)
        if disagreements:
            facts['listing'] = listing
            issues += [f'listing_{f}' for f in disagreements]
            old_numbers = (document.esas_no, document.karar_no)
            for field in disagreements:
                value = facts[field]
                setattr(document, field, datetime.date.fromisoformat(value) if field == 'decision_date' else value)
            document.title = _retitle(document.title, old_numbers, (document.esas_no, document.karar_no))
        for field in ('esas_no', 'karar_no'):
            if not getattr(document, field) and facts.get(field):
                setattr(document, field, facts[field])
        if not document.decision_date and facts.get('decision_date'):
            document.decision_date = datetime.date.fromisoformat(facts['decision_date'])
        if not document.decision_date:
            issues.append('no_date')
        if not document.esas_no:
            issues.append('no_esas_no')
    else:
        facts = extraction.extract_legislation(document.full_text)

    if source_facts:
        facts['source'] = {k: v for k, v in source_facts.items() if v not in (None, '', [])}
    document.facts = facts
    document.quality_issues = issues

    with transaction.atomic():
        document.save()
        if document.doc_type == Document.DocType.LEGISLATION:
            _rebuild_articles(document)
        _rebuild_citations(document)
    return document


def _retitle(title: str, old: tuple, new: tuple) -> str:
    for before, after in zip(old, new):
        if before and after and before != after:
            title = title.replace(before, after)
    return title


def _rebuild_articles(document: Document) -> None:
    document.articles.all().delete()
    LegislationArticle.objects.bulk_create([
        LegislationArticle(document=document, article_no=number[:30], text=text)
        for number, text in extraction.split_articles(document.full_text)
    ])


def _rebuild_citations(document: Document) -> None:
    """Links to the cited decisions and laws that are in the index. Citations
    to documents we do not hold stay in `facts` as text only."""
    document.citations_out.all().delete()
    facts = document.facts or {}
    links = []

    cited = facts.get('cited_decisions') or []
    if cited:
        query = Q()
        for ref in cited:
            query |= Q(esas_no=ref['esas_no'], karar_no=ref['karar_no'])
        for target in Document.objects.filter(query, doc_type=Document.DocType.DECISION).exclude(id=document.id)[:60]:
            links.append(CitationLink(from_document=document, to_document=target,
                                      citation_text=f'E.{target.esas_no} K.{target.karar_no}'))

    laws = {law['number']: law['name'] for law in facts.get('cited_laws') or []}
    if laws:
        for target in Document.objects.filter(doc_type=Document.DocType.LEGISLATION,
                                              facts__law_number__in=list(laws)).exclude(id=document.id)[:40]:
            number = target.facts.get('law_number')
            links.append(CitationLink(from_document=document, to_document=target,
                                      citation_text=f'{number} sayılı {laws.get(number, "Kanun")}'[:255]))
    CitationLink.objects.bulk_create(links)
