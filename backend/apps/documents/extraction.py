"""Structured facts read from a document's own text, by rule, without a
model: the numbers, dates and headings Turkish decisions and laws are
written with. And the checks that decide whether a crawled text is a
document at all, and whether it agrees with what the source's listing
said about it.

Everything here is a heuristic over formats observed on the sources
(UYAP Emsal, Yargıtay, Danıştay, AYM, mevzuat.gov.tr). A field that cannot
be read is left out rather than guessed; `outcome` in particular is a hint
read from the ruling's wording, shown as such.
"""

import re
from datetime import date

# --- text --------------------------------------------------------------------

_SPACES_RE = re.compile(r'[ \t   ]+')


def clean_text(text: str) -> str:
    """Line breaks normalised, non-breaking and repeated spaces made single,
    lines trimmed, runs of blank lines cut to one."""
    if not text:
        return ''
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    lines = [_SPACES_RE.sub(' ', line).strip() for line in text.split('\n')]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


# --- shared patterns -----------------------------------------------------------

_I = '[İIi]'          # capital dotted/dotless I, and lower i, as the sources mix them
_DATE = r'(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{4})'
_NUMBER = r'(\d{4})\s*/\s*(\d{1,7})'


def _date(match, start: int = 1) -> date | None:
    try:
        day, month, year = (int(match.group(start + i)) for i in range(3))
        return date(year, month, day)
    except (ValueError, TypeError):
        return None


def _number(match, start: int = 1) -> str:
    return f'{match.group(start)}/{int(match.group(start + 1))}'


def _first(patterns, text):
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            return match
    return None


# --- decisions --------------------------------------------------------------------

# "Esas-Karar No: 2026/850 Esas - 2026/633", a line some courts put first.
_COMBINED_RE = re.compile(rf'Esas\s*-\s*Karar\s*No\s*:?\s*{_NUMBER}\s*(?:Esas)?\s*-\s*{_NUMBER}', re.IGNORECASE)
_ESAS_PATTERNS = [
    re.compile(rf'(?<![-\w])(?:ESAS|DOSYA|Esas|Dosya)\s*(?:NO|No|NUMARASI|Numarası|SAYISI|Sayısı)\s*[:.]?\s*{_NUMBER}'),
    re.compile(rf'Başvuru\s+Numarası\s*:?\s*{_NUMBER}'),
    re.compile(rf'{_NUMBER}\s*E\s*\.'),
]
_KARAR_PATTERNS = [
    # Not the "Karar No" inside "Esas-Karar No".
    re.compile(rf'(?<![-\w])(?<!-\s)(?:KARAR|Karar)\s*(?:NO|No|NUMARASI|Numarası|SAYISI|Sayısı)\s*[:.]?\s*{_NUMBER}'),
    re.compile(rf'{_NUMBER}\s*K\s*\.'),
]
_DECISION_DATE_PATTERNS = [
    re.compile(rf'(?:KARAR|Karar)\s*TAR{_I}H{_I}\s*:?\s*{_DATE}', re.IGNORECASE),
]
# In an appeal decision the heading also describes the decision under
# review ("İNCELENEN KARARIN MAHKEMESİ ... TARİHİ ... NUMARASI ...", "İLK
# DERECE MAHKEMESİ ..."), with its own date and numbers. That block is set
# aside when reading the court's own.
_REVIEWED_BLOCK_RE = re.compile(
    r'(?:İNCELENEN\s+KARARIN|İLK\s+DERECE\s+MAHKEMES[İI]|İSTİNAF\s+İNCELEMES[İI]\s+YAPILAN)'
    r'[^\n]*(?:\n(?![^\n]*(?:DAVACI|DAVALI|BAŞKAN|DAVA\s*:))[^\n]*){0,5}',
    re.IGNORECASE,
)
_FILING_DATE_RE = re.compile(rf'DAVA\s*TAR{_I}H{_I}\s*:?\s*{_DATE}', re.IGNORECASE)
# How one court system prints dates: "Tue Oct 14 00:00:00 TRT 2025".
_MONTHS = {m: i + 1 for i, m in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split())}
_JAVA_DATE_RE = re.compile(r'(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})\s+[\d:]+\s+\w+\s+(\d{4})')
_FILING_JAVA_RE = re.compile(rf'DAVA\s*TAR{_I}H{_I}\s*:?\s*{_JAVA_DATE_RE.pattern}', re.IGNORECASE)
_CASE_TYPE_RE = re.compile(r'^\s*DAVA(?:\s*TÜRÜ)?\s*:\s*(.{3,200}?)\s*$', re.MULTILINE)
_COURT_RE = re.compile(r'^(?:T\.\s*C\.\s*\n)?((?:[^\n]{2,60}\n){1,3}?[^\n]*(?:MAHKEMES[İI]|DA[İI]RES[İI]|KURULU|BÖLÜM|GENEL KURUL)[^\n]*)', re.MULTILINE)

# The ruling's wording, most specific first. Read from the ruling section
# only (after "HÜKÜM", "GEREĞİ DÜŞÜNÜLDÜ" or "SONUÇ"), where it states what
# was decided rather than what a lower court did.
_OUTCOMES = [
    ('kısmen kabul', re.compile(r'KISMEN\s+KABUL', re.IGNORECASE)),
    ('ihlal', re.compile(r'İHLAL\s+ED[İI]LD[İI]Ğ[İI]NE|ihlal\s+edildiğine', re.IGNORECASE)),
    ('kabul edilemez', re.compile(r'KABUL\s+ED[İI]LEMEZ', re.IGNORECASE)),
    ('bozma', re.compile(r'BOZULMASINA', re.IGNORECASE)),
    ('onama', re.compile(r'ONANMASINA', re.IGNORECASE)),
    ('kaldırma', re.compile(r'KALDIRILMASINA', re.IGNORECASE)),
    ('iptal', re.compile(r'[İI]PTAL[İI]NE', re.IGNORECASE)),
    ('düşme', re.compile(r'DÜŞMES[İI]NE', re.IGNORECASE)),
    ('ret', re.compile(r'RED+[İI]NE|REDD[İI]NE', re.IGNORECASE)),
    ('kabul', re.compile(r'KABULÜNE', re.IGNORECASE)),
]
_RULING_START_RE = re.compile(r'(HÜKÜM\s*:|H\s*Ü\s*K\s*Ü\s*M|GEREĞ[İI]\s+DÜŞÜNÜLDÜ|SONUÇ\s*:|\bKARAR\s*:)', re.IGNORECASE)
_REMEDIES = [
    ('istinaf yolu açık', re.compile(r'[İI]ST[İI]NAF\s+(?:KANUN\s+)?YOLU(?:\s+\w+)?\s+AÇIK|istinaf\s+(?:kanun\s+)?yolu\s+açık', re.IGNORECASE)),
    ('temyiz yolu açık', re.compile(r'TEMY[İI]Z\s+(?:KANUN\s+)?YOLU(?:\s+\w+)?\s+AÇIK|temyiz\s+yolu\s+açık', re.IGNORECASE)),
    ('kesin', re.compile(r'KES[İI]N\s+OLMAK\s+ÜZERE|kesin\s+olarak', re.IGNORECASE)),
]

# "6098 sayılı Türk Borçlar Kanunu", "2577 sayılı İdari Yargılama Usulü Kanunu"
_LAW_RE = re.compile(
    r'(\d{3,4})\s+sayılı\s+((?:[A-ZÇĞİÖŞÜ][\wçğıöşüÇĞİÖŞÜ’\']*\s+){0,8}?'
    r'(?:Kanunu|Kanun|Kanunun|Kararnamesi|Yönetmeliği|Tüzüğü))\b'
)
# "TBK m. 344", "HMK'nın 297. maddesi", "İİK md. 68"
_CODES = 'TBK|TMK|HMK|İİK|TTK|TCK|CMK|İYUK|BK|MK|HUMK|AY|Anayasa'
_CODE_ARTICLE_RE = re.compile(
    rf'\b({_CODES})(?:[’\'][a-zçğıöşü]+)?\s*(?:m\.|md\.|madde\s*)\s*(\d{{1,4}})'
    rf'|\b({_CODES})(?:[’\'][a-zçğıöşü]+)?\s+(\d{{1,4}})\.\s*madde',
)
# "Yargıtay 3. HD'nin 2019/4455 E., 2020/123 K." and the like
_CITED_DECISION_RE = re.compile(rf'{_NUMBER}\s*E(?:sas)?\s*\.?\s*,?\s*(?:ve\s+)?{_NUMBER}\s*K(?:arar)?\b')


def _outcome(text: str) -> str:
    starts = list(_RULING_START_RE.finditer(text))
    ruling = text[starts[-1].start():] if starts else text[-3000:]
    ruling = ruling[:4000]
    best = None
    for label, pattern in _OUTCOMES:
        match = pattern.search(ruling)
        if match and (best is None or match.start() < best[1]):
            best = (label, match.start())
    return best[0] if best else ''


def extract_decision(text: str) -> dict:
    """What a decision says about itself. Keys are present only when read."""
    head = _REVIEWED_BLOCK_RE.sub('\n', text[:2500])
    facts: dict = {}
    if match := _COMBINED_RE.search(head):
        facts['esas_no'], facts['karar_no'] = _number(match, 1), _number(match, 3)
    if 'esas_no' not in facts and (match := _first(_ESAS_PATTERNS, head)):
        facts['esas_no'] = _number(match)
    if 'karar_no' not in facts and (match := _first(_KARAR_PATTERNS, head)):
        facts['karar_no'] = _number(match)
    if match := _first(_DECISION_DATE_PATTERNS, head):
        if parsed := _date(match):
            facts['decision_date'] = parsed.isoformat()
    if match := _FILING_DATE_RE.search(head):
        if parsed := _date(match):
            facts['filing_date'] = parsed.isoformat()
    elif match := _FILING_JAVA_RE.search(head):
        try:
            facts['filing_date'] = date(int(match.group(3)), _MONTHS[match.group(1)], int(match.group(2))).isoformat()
        except ValueError:
            pass
    if match := _CASE_TYPE_RE.search(head):
        facts['case_type'] = match.group(1).strip(' .;')
    if match := _COURT_RE.search(head):
        court = re.sub(r'"?İçtihat Metni"?|\bT\.\s*C\.', ' ', match.group(1))
        # "D A N I Ş T A Y" -> "DANIŞTAY": letters spaced out for emphasis.
        court = re.sub(r'\b(?:[A-ZÇĞİÖŞÜ] ){2,}[A-ZÇĞİÖŞÜ]\b', lambda m: m.group(0).replace(' ', ''), court)
        facts['court'] = ' '.join(court.split())[:200]
    if outcome := _outcome(text):
        facts['outcome'] = outcome
    tail = text[-2500:]
    for label, pattern in _REMEDIES:
        if pattern.search(tail):
            facts['remedy'] = label
            break

    laws, seen = [], set()
    for match in _LAW_RE.finditer(text):
        number = match.group(1)
        if number not in seen:
            seen.add(number)
            laws.append({'number': number, 'name': ' '.join(match.group(2).split())})
    if laws:
        facts['cited_laws'] = laws[:40]

    articles, seen = [], set()
    for match in _CODE_ARTICLE_RE.finditer(text):
        code, article = (match.group(1), match.group(2)) if match.group(1) else (match.group(3), match.group(4))
        ref = f'{code} m. {int(article)}'
        if ref not in seen:
            seen.add(ref)
            articles.append(ref)
    if articles:
        facts['cited_articles'] = articles[:60]

    own = {facts.get('esas_no'), facts.get('karar_no')}
    decisions, seen = [], set()
    for match in _CITED_DECISION_RE.finditer(text):
        esas, karar = _number(match, 1), _number(match, 3)
        if esas in own or (esas, karar) in seen:
            continue
        seen.add((esas, karar))
        decisions.append({'esas_no': esas, 'karar_no': karar})
    if decisions:
        facts['cited_decisions'] = decisions[:60]
    return facts


# --- legislation ---------------------------------------------------------------

_LAW_NUMBER_RE = re.compile(r'Kanun\s*Numarası\s*:\s*(\d{1,5})', re.IGNORECASE)
_ADOPTED_RE = re.compile(rf'Kabul\s*Tarihi\s*:\s*{_DATE}', re.IGNORECASE)
_GAZETTE_RE = re.compile(rf'Resm[îi]\s*Gazete\s*:?\s*Tarih\s*:\s*{_DATE}\s*Sayı\s*:\s*(\d{{1,6}})', re.IGNORECASE)
_ARTICLE_RE = re.compile(r'^\s*(?:MADDE|Madde)\s+(\d{1,4}(?:/[A-Za-zÇĞİÖŞÜ])?|[A-ZÇĞİÖŞÜ]{1,4})\s*[-–—]', re.MULTILINE)
_PROVISIONAL_RE = re.compile(r'^\s*(GEÇİCİ|EK)\s+MADDE\s+(\d{1,4})\s*[-–—]', re.MULTILINE)


def extract_legislation(text: str) -> dict:
    head = text[:3000]
    facts: dict = {}
    if match := _LAW_NUMBER_RE.search(head):
        facts['law_number'] = match.group(1)
    if match := _ADOPTED_RE.search(head):
        if parsed := _date(match):
            facts['adopted_on'] = parsed.isoformat()
    if match := _GAZETTE_RE.search(head):
        if parsed := _date(match):
            facts['gazette_date'] = parsed.isoformat()
        facts['gazette_number'] = match.group(4)
    return facts


def split_articles(text: str) -> list[tuple[str, str]]:
    """(article number, article text) in order. "Geçici Madde 2" is
    "Geçici 2", "Ek Madde 1" is "Ek 1". A number seen twice keeps its first
    text (a later one is usually an amendment note repeating it)."""
    marks = [(m.start(), m.group(1)) for m in _ARTICLE_RE.finditer(text)]
    # Not str.capitalize(): it turns "GEÇİCİ" into "Geçi̇ci̇", with combining dots.
    kinds = {'GEÇİCİ': 'Geçici', 'EK': 'Ek'}
    marks += [(m.start(), f'{kinds[m.group(1)]} {m.group(2)}') for m in _PROVISIONAL_RE.finditer(text)]
    marks.sort()
    articles, seen = [], set()
    for i, (start, number) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        body = text[start:end].strip()
        if number not in seen and len(body) > 10:
            seen.add(number)
            articles.append((number, body[:20000]))
    return articles


# --- validity --------------------------------------------------------------------

_ERROR_PAGE_RE = re.compile(
    r'Oturum zaman aşımı|Sayfa bulunamadı|Request Rejected|Access Denied|Bir hata oluştu|'
    r'The requested URL was rejected|captcha', re.IGNORECASE,
)
_LEGAL_WORDS_RE = re.compile(r'\b(KARAR|HÜKÜM|Kanun|KANUN|MADDE|Madde|DAVA|davacı|Başvuru|esas|ESAS)', re.IGNORECASE)
MIN_DECISION_CHARS = 300
MIN_LEGISLATION_CHARS = 150


def rejection_reason(text: str, doc_type: str) -> str:
    """Why this text is not a document worth storing, or '' if it is."""
    stripped = text.strip()
    minimum = MIN_DECISION_CHARS if doc_type == 'decision' else MIN_LEGISLATION_CHARS
    if len(stripped) < minimum:
        return f'metin çok kısa ({len(stripped)} karakter)'
    if len(stripped) < 5000 and _ERROR_PAGE_RE.search(stripped):
        return 'metin bir hata sayfası'
    if re.search(r'<(html|body|div|script)\b', stripped[:5000], re.IGNORECASE):
        return 'metin HTML olarak kalmış'
    if not _LEGAL_WORDS_RE.search(stripped):
        return 'metinde karar ya da mevzuat ifadesi yok'
    return ''


def compare_with_listing(facts: dict, *, esas_no: str, karar_no: str, decision_date, text: str = '') -> list[str]:
    """Where the text and the source's listing disagree, by field. A listing
    value that appears anywhere in the heading as such a number or date is
    not a disagreement: headings also carry the dates and numbers of the
    decision under review, of the written reasons, and so on."""
    head = (text or '')[:2500]
    numbers = {_number(m) for m in re.finditer(_NUMBER, head)}
    dates = {d.isoformat() for m in re.finditer(_DATE, head) if (d := _date(m))}
    issues = []
    if facts.get('esas_no') and esas_no and facts['esas_no'] != _normal_number(esas_no) \
            and _normal_number(esas_no) not in numbers:
        issues.append('esas_no')
    if facts.get('karar_no') and karar_no and facts['karar_no'] != _normal_number(karar_no) \
            and _normal_number(karar_no) not in numbers:
        issues.append('karar_no')
    if facts.get('decision_date') and decision_date and facts['decision_date'] != str(decision_date) \
            and str(decision_date) not in dates:
        issues.append('decision_date')
    return issues


def _normal_number(value: str) -> str:
    match = re.search(_NUMBER, value or '')
    return _number(match) if match else (value or '')
