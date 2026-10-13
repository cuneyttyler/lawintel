"""Choosing which parts of a retrieved document the model gets to see.

A decision runs to tens of thousands of characters and the part that
answers the question can be anywhere in it; sending "the first 1,500
characters" (what this app did until 2026-10) usually sends the header and
the parties. Each document is split into passages here, at request time,
and the passages that share the most with the question are sent, each with
its position in the original text so an answer can point back to it.

Splitting at request time rather than storing passages: only the handful
of documents retrieved for a question are ever split, so there is no
passage table to backfill or keep in step with the corpus.
"""

import re
from dataclasses import dataclass

from apps.search.text import normalize_turkish, query_terms, root_of

TARGET_CHARS = 900     # passages are built up to about this size
MAX_CHARS = 1400       # and never exceed this

_PARAGRAPH_BREAK = re.compile(r'\n\s*\n|\n')
_SENTENCE_END = re.compile(r'(?<=[.!?;:])\s+')


@dataclass
class Passage:
    start: int   # offsets into the document's full_text
    end: int
    text: str
    score: float = 0.0


def _pieces(text: str) -> list[tuple[int, int]]:
    """(start, end) of each paragraph, long paragraphs broken at sentence
    ends, and a sentence longer than MAX_CHARS cut hard."""
    spans: list[tuple[int, int]] = []
    position = 0
    for match in list(_PARAGRAPH_BREAK.finditer(text)) + [None]:
        end = match.start() if match else len(text)
        if text[position:end].strip():
            spans.extend(_split_long(text, position, end))
        position = match.end() if match else end
    return spans


def _split_long(text: str, start: int, end: int) -> list[tuple[int, int]]:
    if end - start <= MAX_CHARS:
        return [(start, end)]
    spans = []
    cursor = start
    for match in _SENTENCE_END.finditer(text, start, end):
        if match.end() - cursor >= TARGET_CHARS:
            spans.append((cursor, match.start()))
            cursor = match.end()
    spans.append((cursor, end))
    out = []
    for s, e in spans:   # a single sentence can still be too long
        while e - s > MAX_CHARS:
            out.append((s, s + MAX_CHARS))
            s += MAX_CHARS
        if e > s:
            out.append((s, e))
    return out


def split_passages(text: str) -> list[Passage]:
    """The whole document as consecutive passages of roughly TARGET_CHARS,
    breaking at paragraph or sentence boundaries where it can."""
    passages: list[Passage] = []
    start = end = None
    for piece_start, piece_end in _pieces(text):
        if start is None:
            start, end = piece_start, piece_end
        elif piece_end - start <= TARGET_CHARS:
            end = piece_end
        else:
            passages.append(Passage(start, end, text[start:end].strip()))
            start, end = piece_start, piece_end
    if start is not None:
        passages.append(Passage(start, end, text[start:end].strip()))
    return [p for p in passages if p.text]


def question_roots(question: str) -> list[str]:
    return [root_of(folded) for _, folded in query_terms(question)]


def _score(passage_text: str, roots: list[str]) -> float:
    """Distinct question words present count most; repeats add a little,
    capped so one word repeated twenty times cannot win on its own."""
    haystack = normalize_turkish(passage_text)
    score = 0.0
    for root in roots:
        hits = len(re.findall(rf'\b{re.escape(root)}', haystack))
        if hits:
            score += 2.0 + min(hits, 3) * 0.5
    return score


def select_passages(text: str, question: str, *, budget_chars: int, max_passages: int) -> list[Passage]:
    """The passages of `text` most relevant to `question`, in document
    order, within a character budget. If nothing in the document shares a
    word with the question, the opening passages are returned: the document
    was retrieved for a reason (semantic similarity, or the user pinned
    it), and its opening is the best single guess at what it is about."""
    passages = split_passages(text or '')
    if not passages:
        return []
    roots = question_roots(question)
    for passage in passages:
        passage.score = _score(passage.text, roots)

    by_relevance = sorted(range(len(passages)), key=lambda i: (-passages[i].score, i))
    if passages[by_relevance[0]].score == 0:
        by_relevance = list(range(len(passages)))

    chosen: list[int] = []
    used = 0
    for index in by_relevance:
        if len(chosen) >= max_passages:
            break
        size = len(passages[index].text)
        if chosen and used + size > budget_chars:
            continue
        chosen.append(index)
        used += size
    return [passages[i] for i in sorted(chosen)]
