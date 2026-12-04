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
    'ya', 'yani', 'nasil', 'neden', 'nicin', 'hangi', 'var', 'yok',
    # What a question is built from rather than what it is about.
    'nedir', 'midir', 'mudur', 'nelerdir', 'peki', 'acaba', 'lutfen', 'hakkinda', 'ilgili',
    'yapabilir', 'yapabilirim', 'yapmali', 'yapmaliyim', 'olabilir', 'olmali', 'gerekir', 'gerekiyor',
    'edilir', 'edebilir', 'bunun', 'bunu', 'sunu', 'onun', 'bana', 'ben', 'biz', 'siz',
    # Common legal boilerplate terms that appear in almost every decision
    # but don't help distinguish the specific legal topic.
    'durumunda', 'maddesinde', 'maddelerde', 'uyarinca', 'gore', 'itibariyle',
    'kapsaminda', 'dair', 'iliskin', 'hakkinda', 'cevir', 'duzenleyen',
    'duzenlenmis', 'uygulanmasi', 'uygulanmasina', 'getirilmis', 'ongorulen',
    'karar', 'kararda', 'kararin', 'mahkeme', 'mahkemesince', 'dava',
    'davaci', 'davali', 'itiraz', 'itirazina', 'temiz', 'sonuc', 'sonuclanmis',
    'bulunmasi', 'bulunmamasi', 'gosterilmesi', 'gerekmesi', 'yukumluluk',
    'yukumlulugu', 'sorumluluk', 'sorunlulugu', 'yasak', 'yasaklanmasi',
    'izin', 'izni', 'ruhsat', 'lisans', 'onay', 'tahkim', 'arabuluculuk',
}
# No English stopwords: folded, "is" is the Turkish word "iş" (work), which
# is about as far from noise as a legal query term gets.


def extract_keywords(query: str) -> list[str]:
    words = re.findall(r'\w+', normalize_turkish(query), flags=re.UNICODE)
    return [w for w in words if len(w) >= 3 and w not in _STOPWORDS]


_NON_LEXEME_RE = re.compile(r'[^0-9a-z]')
_MAX_QUERY_TERMS = 12

# Common Turkish inflectional endings, already diacritic-folded (so "sı",
# "si", "su", "sü" are all "si"/"su"), longest first. Plural, possessive
# and the genitive/accusative/dative/locative/ablative case endings.
_SUFFIXES = (
    'lerinin', 'larinin', 'lerinde', 'larinda', 'lerinden', 'larindan',
    'lerin', 'larin', 'leri', 'lari', 'sinin', 'sunun', 'sinde', 'sunda', 'sinden', 'sundan',
    'nin', 'nun', 'den', 'dan', 'ten', 'tan', 'ler', 'lar', 'yi', 'yu', 'ye', 'ya',
    'si', 'su', 'in', 'un', 'de', 'da', 'te', 'ta', 'i', 'u', 'e', 'a',
)
_MIN_ROOT = 4


def root_of(folded: str) -> str:
    """A crude root for prefix matching: the folded word with one common
    inflectional ending removed, as long as at least four letters remain.
    PostgreSQL's Turkish stemmer is not consistent enough on its own —
    "sözleşmelerin" stems to "sözleşme" but "sözleşmesi" to "sözleşmes" —
    so a query for one would miss the other. Matching words that *start
    with* this root covers both. It over-matches a little ("vergi" also
    finds "vergilendirme"); ranking, not matching, is what orders results.
    Numbers are returned unchanged."""
    if folded.isdigit():
        return folded
    for suffix in _SUFFIXES:
        if folded.endswith(suffix) and len(folded) - len(suffix) >= _MIN_ROOT:
            return folded[: -len(suffix)]
    return folded


def query_terms(query: str) -> list[tuple[str, str]]:
    """The words of a query that are worth searching for, as (as typed,
    folded) pairs: stopwords and one-letter words dropped, duplicates
    removed, capped so a pasted paragraph does not become a hundred-term
    query. The folded form contains only [0-9a-z], which also makes it safe
    to place inside a tsquery."""
    terms: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in re.findall(r'\w+', query, flags=re.UNICODE):
        folded = _NON_LEXEME_RE.sub('', normalize_turkish(raw))
        if len(folded) < 2 or folded in _STOPWORDS or folded in seen:
            continue
        seen.add(folded)
        terms.append((raw, folded))
        if len(terms) >= _MAX_QUERY_TERMS:
            break
    return terms


def keyword_score(text: str, keywords: list[str]) -> int:
    # keywords are assumed already normalized (extract_keywords does this) —
    # only the haystack needs folding here.
    haystack = normalize_turkish(text)
    return sum(haystack.count(kw) for kw in keywords)


# --- LLM-based keyword extraction ---

_KEYWORD_EXTRACTION_PROMPT = """Sen bir hukuki arama uzmanısın. Verilen doğal dil sorgusundan, hukuki veritabanında arama yapmak için en ilgili anahtar kelimeleri çıkar.

Kurallar:
1. Sadece hukuki konuyla ilgili TEKNİK TERİMLER ve SPESİFİK KAVRAMLAR seç
2. Stop words, bağlaçlar, yaygın fiiller KESİNLİKLE KALDIR (ve, veya, ile, bir, bu, durumunda, hakkında, neden, nasıl, ne, nedir, mi, mu, gibi, göre, olan, olarak, kadar, ise, ya, yani)
3. Çok genel hukuk terimlerini KALDIR (karar, mahkeme, dava, davacı, davalı, itiraz, sonuç, yükümlülük, sorumluluk, yasa, madde, kanun, anayasa)
4. SORGUNUN ODAK KONUSUNU BELİRLEYEN spesifik terimleri KORU
5. En fazla 8 anahtar kelime döndür, önem sırasına göre
6. Çıktıyı SADECE JSON dizi formatında ver: ["kelime1", "kelime2", ...]

Örnekler:

SORGU: "web sitesinden para kazanma durumunda vergi ödenmemesi"
ANAHTAR KELİMELER: ["web sitesi", "kazanç", "vergi", "vergi kaçırma", "gelir vergisi", "e-ticaret", "dijital gelir", "beyanname verme"]

SORGU: "kiracı kira ödemediğinde ne yapmalıyım"
ANAHTAR KELİMELER: ["kira sözleşmesi", "kira borcu", "tahliye", "icra", "tahliye davası", "kira bedeli", "teminat", "teslim"]

SORGU: "işveren işçiyi nedenlerle işten çıkardı"
ANAHTAR KELİMELER: ["işten çıkarma", "geçerli neden", "işçi hakları", "iş sözleşmesinin feshi", "işveren yetkisi", "iş hukuku", "tazminat", "işten çıkarma davası"]

SORGU: "şirket kurmak için ne gerekir"
ANAHTAR KELİMELER: ["şirket kuruluşu", "ticaret sicili", "sözleşme", "şirket türleri", "limited şirket", "anonim şirket", "kurucu", "sermaye"]

SORGU: "{query}"
ANAHTAR KELİMELER:"""


def extract_keywords_llm(query: str, provider: str | None = None, api_key: str | None = None, model: str | None = None) -> list[str]:
    """Extract precise search keywords from a natural language query using an LLM.
    Falls back to rule-based extract_keywords if LLM is unavailable.
    """
    try:
        from apps.rag.providers import complete
        from apps.rag.services import _active_provider
        
        # Use provided or active provider
        if provider is None or api_key is None or model is None:
            active = _active_provider()
            if active is None:
                return extract_keywords(query)
            provider, api_key, model = active
        
        prompt = _KEYWORD_EXTRACTION_PROMPT.format(query=query)
        response = complete(provider, api_key, model, "", [{'role': 'user', 'content': prompt}]).strip()
        
        # Parse JSON array from response
        import json
        try:
            keywords = json.loads(response)
            if isinstance(keywords, list):
                # Normalize and validate
                normalized = []
                seen = set()
                for kw in keywords:
                    if isinstance(kw, str):
                        folded = normalize_turkish(kw)
                        if folded and folded not in seen and len(folded) >= 2:
                            seen.add(folded)
                            normalized.append(folded)
                if normalized:
                    return normalized[:8]
        except json.JSONDecodeError:
            pass
    except Exception:
        pass
    
    # Fallback to rule-based extraction
    return extract_keywords(query)


# Backwards compatible alias - by default use rule-based for speed
# LLM extraction can be enabled via settings or explicit call
extract_keywords_for_search = extract_keywords
