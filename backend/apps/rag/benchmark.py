"""Measures the assistant against questions whose right sources are known.

"Trustworthy AI" is a claim; this is how it gets a number (product.md §12,
product-v2.md §4). A benchmark file is a list of questions, each saying
which documents a correct answer has to rest on, or that the corpus has no
answer and the assistant should say so. Running it reports:

- retrieval hit rate: how often an expected source was among those
  retrieved, and how high up (mean reciprocal rank);
- citation validity: how often the answer's references all checked out
  (apps.rag.verification);
- expected-source citation: how often the answer actually cited an
  expected source;
- refusal accuracy: how often an unanswerable question was declined, and
  how often an answerable one was wrongly declined.

It measures the pipeline as deployed — same retrieval, same prompt, same
provider. It does not judge whether an answer's legal reasoning is right;
that still takes a lawyer reading answers. The questions themselves must
be written with one: a benchmark is only as good as its expected sources.

File format (JSON):

    [{"id": "tbk-315",
      "question": "Kiracı kira bedelini ödemezse ne olur?",
      "answerable": true,
      "expected_sources": [{"external_id": "tbk-madde-315"},
                           {"esas_no": "2022/1841", "karar_no": "2023/2210"},
                           {"title_contains": "Borçlar Kanunu"}]},
     {"id": "off-topic", "question": "En iyi kek tarifi nedir?", "answerable": false}]
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from apps.documents.models import Document
from apps.search.retrieval import retrieve

from .services import stream_answer
from .verification import MARKER_RE

# Phrases the assistant uses when it declines. The first is its own fixed
# reply; the rest are what the system prompt steers the model toward.
_REFUSAL_MARKERS = (
    'bulamadım', 'yeterli kaynak yok', 'yeterli değil', 'cevap veremiyorum', 'yanıt veremiyorum',
    'kaynaklarda yer almıyor', 'kaynaklarda yer almamaktadır', 'kaynaklarda bulunmuyor',
)


@dataclass
class QuestionResult:
    id: str
    question: str
    answerable: bool
    retrieved: list[str] = field(default_factory=list)        # document titles, in rank order
    hit_rank: int | None = None                               # 1-based rank of the first expected source
    answer: str = ''
    refused: bool | None = None
    citations_valid: bool | None = None
    issues: list[str] = field(default_factory=list)
    cited_expected: bool | None = None
    error: str = ''


def load_questions(path: str | Path) -> list[dict]:
    questions = json.loads(Path(path).read_text(encoding='utf-8'))
    seen = set()
    for q in questions:
        if not q.get('id') or not q.get('question'):
            raise ValueError(f'Every benchmark question needs an id and a question: {q}')
        if q['id'] in seen:
            raise ValueError(f"Duplicate benchmark question id: {q['id']}")
        seen.add(q['id'])
        q.setdefault('answerable', True)
        q.setdefault('expected_sources', [])
        if q['answerable'] and not q['expected_sources']:
            raise ValueError(f"Answerable question {q['id']} lists no expected source.")
    return questions


def matches(document, expected: dict) -> bool:
    """Whether `document` is the source `expected` describes. Every key
    given must match."""
    checks = {
        'external_id': lambda v: document.external_id == v,
        'esas_no': lambda v: document.esas_no == v,
        'karar_no': lambda v: document.karar_no == v,
        'title_contains': lambda v: v.lower() in (document.title or '').lower(),
        'source': lambda v: document.source.key == v,
    }
    unknown = set(expected) - set(checks)
    if unknown:
        raise ValueError(f'Unknown expected-source keys: {sorted(unknown)}')
    return bool(expected) and all(checks[key](value) for key, value in expected.items())


def _is_expected(document, question: dict) -> bool:
    return any(matches(document, expected) for expected in question['expected_sources'])


def looks_like_refusal(answer: str, grounded: bool) -> bool:
    if not grounded:
        return True
    lowered = answer.lower()
    # A long answer that mentions a gap in passing is still an answer; a
    # refusal says little else and cites nothing.
    return any(marker in lowered for marker in _REFUSAL_MARKERS) and not MARKER_RE.search(answer)


def run_question(question: dict, *, generate: bool, limit: int = 6) -> QuestionResult:
    result = QuestionResult(id=question['id'], question=question['question'], answerable=question['answerable'])

    if not generate:
        documents = retrieve(question['question'], limit=limit)
        result.retrieved = [d.title for d in documents]
        result.hit_rank = next((i for i, d in enumerate(documents, start=1) if _is_expected(d, question)), None)
        return result

    final = None
    for event in stream_answer(question['question'], mode=question.get('mode', 'professional')):
        if event['type'] in ('done', 'error'):
            final = event
    if final is None or final['type'] == 'error':
        result.error = (final or {}).get('message', 'no final event')
        return result

    by_id = {str(d.id): d for d in Document.objects.select_related('source').filter(
        id__in=[c['document_id'] for c in final['citations']])}
    ordered = [by_id[c['document_id']] for c in final['citations'] if c['document_id'] in by_id]
    result.retrieved = [d.title for d in ordered]
    result.hit_rank = next((i for i, d in enumerate(ordered, start=1) if _is_expected(d, question)), None)

    result.answer = final['full_text']
    result.refused = looks_like_refusal(final['full_text'], final['grounded'])
    verification = final.get('verification') or {}
    if verification:
        result.citations_valid = verification['status'] == 'ok'
        result.issues = [f"{i['type']}: {i['text']}" for i in verification['issues']]
        cited_sources = {int(label.split('.')[0]) for label in verification['cited']}
        expected_indexes = {i for i, d in enumerate(ordered, start=1) if _is_expected(d, question)}
        result.cited_expected = bool(cited_sources & expected_indexes)
    return result


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def summarize(results: list[QuestionResult], *, generated: bool) -> dict:
    answerable = [r for r in results if r.answerable and not r.error]
    unanswerable = [r for r in results if not r.answerable and not r.error]
    hits = [r for r in answerable if r.hit_rank is not None]
    summary = {
        'questions': len(results),
        'errors': sum(1 for r in results if r.error),
        'retrieval_hit_rate': _rate(len(hits), len(answerable)),
        'mean_reciprocal_rank': round(sum(1 / r.hit_rank for r in hits) / len(answerable), 4) if answerable else None,
    }
    if generated:
        answered = [r for r in answerable if r.refused is False]
        checked = [r for r in answered if r.citations_valid is not None]
        summary.update({
            'citation_validity': _rate(sum(1 for r in checked if r.citations_valid), len(checked)),
            'expected_source_cited': _rate(sum(1 for r in answered if r.cited_expected), len(answered)),
            'wrongly_refused': _rate(sum(1 for r in answerable if r.refused), len(answerable)),
            'refusal_accuracy': _rate(sum(1 for r in unanswerable if r.refused), len(unanswerable)),
        })
    return summary


def run(questions: list[dict], *, generate: bool) -> dict:
    results = [run_question(q, generate=generate) for q in questions]
    return {'summary': summarize(results, generated=generate), 'results': [asdict(r) for r in results]}
