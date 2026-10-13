"""Shared keyword extraction/ranking (used by both own-index retrieval and
live adapters that need client-side filtering, e.g. AYM — see adapters.py).
Split out from retrieval.py to avoid a circular import: adapters.py cannot
import retrieval.py because retrieval.py imports adapters.py.
"""

import hashlib
import re

_DIGIT_RE = re.compile(r'\d+')
_WS_RE = re.compile(r'\s+')

# Turkish-diacritic folding for search matching. Real problem this fixes:
# every keyword/AND/OR match in this codebase was plain substring
# comparison, so a query typed without proper Turkish characters (extremely
# common — most keyboards/IMEs don't default to Turkish, and people type
# fast) could never match real content, which does have them: "guncellenmesi"
# is not a substring of "güncellenmesi" character-for-character. Python's
# str.lower() on 'İ' produces 'i̇' (i + combining dot), not plain 'i', so
# the Turkish letters are mapped to ASCII explicitly before the generic
# .lower() call rather than relying on casefold() to get this right.
_TURKISH_FOLD_MAP = str.maketrans({
    'İ': 'i', 'I': 'i', 'ı': 'i',
    'Ğ': 'g', 'ğ': 'g',
    'Ü': 'u', 'ü': 'u',
    'Ş': 's', 'ş': 's',
    'Ö': 'o', 'ö': 'o',
    'Ç': 'c', 'ç': 'c',
})


def normalize_turkish(text: str) -> str:
    """Diacritic-folded, lowercased form used for matching, never for
    display — "sözleşmesinin" and "sozlesmesinin" both normalize to
    "sozlesmesinin", so a query typed either way matches content stored
    either way."""
    return text.translate(_TURKISH_FOLD_MAP).lower()


def compute_content_hash(text: str) -> str:
    """Exact-duplicate detection (product.md §14.3, lawyer feedback #2):
    catches the same decision landing in the index twice (e.g. two
    overlapping seed keywords both surfacing it during a crawl, or a live
    query re-ingesting something already crawled under a slightly different
    external_id path). Digits are normalized to '#' so pagination artifacts
    or superficial reformatting of the same text still hash identically.

    This is exact/near-verbatim dedup only — it does NOT catch true "seri
    davalar" (serial lawsuits: same template, different party names), which
    need semantic similarity, not a text hash, to group. That's planned as
    part of the embedding work (product.md §14.2/§14.4), not this function.
    """
    normalized = _WS_RE.sub(' ', _DIGIT_RE.sub('#', text.lower())).strip()
    return hashlib.sha256(normalized.encode('utf-8')).hexdigest()


# Minimal Turkish/English stopword list so natural-language questions reduce
# to meaningful keywords instead of being matched as one literal substring.
# Written pre-normalized (ascii-folded) since extract_keywords compares
# against this after normalizing the query the same way.
_STOPWORDS = {
    've', 'veya', 'ile', 'bir', 'bu', 'su', 'de', 'da', 'ki', 'mi', 'mu',
    'ne', 'olur', 'olursa', 'icin', 'gibi', 'gore', 'olan', 'olarak', 'kadar', 'ise',
    'ya', 'yani', 'nasil', 'neden', 'nicin', 'hangi', 'var', 'yok', 'the', 'and', 'or', 'is', 'a', 'an',
}


def extract_keywords(query: str) -> list[str]:
    words = re.findall(r'\w+', normalize_turkish(query), flags=re.UNICODE)
    return [w for w in words if len(w) >= 3 and w not in _STOPWORDS]


def keyword_score(text: str, keywords: list[str]) -> int:
    # keywords are assumed already normalized (extract_keywords does this) —
    # only the haystack needs folding here.
    haystack = normalize_turkish(text)
    return sum(haystack.count(kw) for kw in keywords)
