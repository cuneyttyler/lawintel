"""Checks an answer against the sources it was generated from.

The model is told to answer only from the passages it was given and to
mark each claim with the passage it came from. This module does not take
its word for it: after generation, every reference the answer makes that
can be checked mechanically is checked, and anything that does not hold up
is reported to the user next to the answer.

What is checked:
- every citation marker ([2] or [2.1]) points at a source and passage that
  was actually supplied;
- every case number (2021/7042) appears in a supplied source;
- every law number ("6098 sayılı") appears in a supplied source;
- every article reference ("madde 315", "m. 315", "315. madde") appears in
  a supplied source;
- an answer presented as grounded cites at least one passage.

What this cannot do: tell whether a sentence *correctly states* what its
cited passage says. That needs reading comprehension, and is what the
benchmark (apps.rag.benchmark) measures in aggregate. This catches the
failure that gets lawyers into trouble in public — a citation to something
that is not there.
"""

import re

from apps.search.text import normalize_turkish

MARKER_RE = re.compile(r'\[(\d{1,2})(?:\.(\d{1,2}))?\]')
_CASE_NUMBER_RE = re.compile(r'\b(?:19|20)\d{2}/\d{1,7}\b')
# Not preceded by a slash or digit: in "2019/4455 sayılı karar" the 4455 is
# half of a case number, not a law number.
_LAW_NUMBER_RE = re.compile(r'(?<![/\d])(\d{3,4})\s+sayılı', re.IGNORECASE)
_ARTICLE_RES = (
    re.compile(r'\b(?:madde|md|m)\.?\s*(\d{1,4})\b', re.IGNORECASE),
    re.compile(r"\b(\d{1,4})\s*(?:\.|['’]?\s?(?:inci|ıncı|uncu|üncü|nci|ncı|ncu|ncü))\s*madde", re.IGNORECASE),
)


def _source_text(citation: dict) -> str:
    parts = [citation.get('title', ''), citation.get('ref', '')]
    parts += [p.get('text', '') for p in citation.get('passages', [])]
    return '\n'.join(parts)


def _article_numbers(text: str) -> set[str]:
    return {m.group(1) for pattern in _ARTICLE_RES for m in pattern.finditer(text)}


def verify_answer(answer: str, citations: list[dict], *, grounded: bool = True) -> dict:
    """Returns {'status': 'ok' | 'issues', 'issues': [{'type', 'text', 'detail'}],
    'cited': ['1.2', ...]} — `cited` is the valid markers found, in order."""
    issues: list[dict] = []
    sources = {c['index']: c for c in citations}
    corpus = '\n'.join(_source_text(c) for c in citations)
    corpus_folded = normalize_turkish(corpus)

    cited: list[str] = []
    seen_markers: set[str] = set()
    for match in MARKER_RE.finditer(answer):
        label = match.group(0)
        if label in seen_markers:
            continue
        seen_markers.add(label)
        source = sources.get(int(match.group(1)))
        passage_no = match.group(2)
        if source is None:
            issues.append({'type': 'unknown_marker', 'text': label,
                           'detail': 'Yanıt, verilmemiş bir kaynağa atıf yapıyor.'})
        elif passage_no is not None and int(passage_no) > len(source.get('passages', [])):
            issues.append({'type': 'unknown_marker', 'text': label,
                           'detail': 'Yanıt, kaynağın verilmemiş bir bölümüne atıf yapıyor.'})
        else:
            cited.append(label.strip('[]'))

    for number in dict.fromkeys(_CASE_NUMBER_RE.findall(answer)):
        if number not in corpus:
            issues.append({'type': 'unverified_case_number', 'text': number,
                           'detail': 'Bu esas/karar numarası verilen kaynaklarda geçmiyor.'})

    for number in dict.fromkeys(_LAW_NUMBER_RE.findall(answer)):
        if not re.search(rf'\b{number}\s+sayili', corpus_folded):
            issues.append({'type': 'unverified_law_number', 'text': f'{number} sayılı',
                           'detail': 'Bu kanun numarası verilen kaynaklarda geçmiyor.'})

    known_articles = _article_numbers(corpus)
    for number in sorted(_article_numbers(answer) - known_articles, key=int):
        issues.append({'type': 'unverified_article', 'text': f'madde {number}',
                       'detail': 'Bu madde numarası verilen kaynaklarda geçmiyor.'})

    if grounded and citations and not cited:
        issues.append({'type': 'no_citations', 'text': '',
                       'detail': 'Yanıt hiçbir kaynağa atıf yapmıyor.'})

    return {'status': 'issues' if issues else 'ok', 'issues': issues, 'cited': cited}
