"""Text out of an uploaded file. Four formats: PDF, Word (.docx), UYAP's
own .udf, and plain text. The result is the text and nothing else — no
layout, no images.

A PDF made by scanning paper has pages but no text; that comes back as an
empty string, which the caller reports as "no text found" rather than as a
failure. Reading such files needs OCR, which is not done here.
"""

import io
import zipfile
from pathlib import PurePath

from apps.uyap.sync import UnreadableDocument, extract_udf_text

# Zip-based formats can expand enormously; refuse anything implausible for
# a legal document rather than try to read it.
_MAX_UNCOMPRESSED_BYTES = 80 * 1024 * 1024
_MAX_PDF_PAGES = 2000


class UnsupportedFile(ValueError):
    """Not one of the formats we read."""


def _check_zip(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(info.file_size for info in archive.infolist()) > _MAX_UNCOMPRESSED_BYTES:
                raise UnreadableDocument('Dosya açıldığında çok büyük.')
    except zipfile.BadZipFile as exc:
        raise UnreadableDocument('Dosya bozuk veya beklenen biçimde değil.') from exc


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(''):
            raise UnreadableDocument('PDF parola korumalı.')
        if len(reader.pages) > _MAX_PDF_PAGES:
            raise UnreadableDocument('PDF çok uzun.')
        return '\n\n'.join((page.extract_text() or '').strip() for page in reader.pages).strip()
    except UnreadableDocument:
        raise
    except (PyPdfError, ValueError, KeyError, OSError, RecursionError) as exc:
        raise UnreadableDocument('PDF okunamadı.') from exc


def _docx(data: bytes) -> str:
    import docx

    _check_zip(data)
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:   # python-docx raises several unrelated types for a malformed file
        raise UnreadableDocument('Word dosyası okunamadı.') from exc
    lines = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            lines.append(' | '.join(cell.text.strip() for cell in row.cells))
    return '\n'.join(lines).strip()


def _txt(data: bytes) -> str:
    for encoding in ('utf-8-sig', 'cp1254'):   # cp1254: Windows Turkish, what older tools write
        try:
            return data.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    raise UnreadableDocument('Metin dosyasının kodlaması tanınmadı.')


def _udf(data: bytes) -> str:
    _check_zip(data)
    return extract_udf_text(data)


_READERS = {'.pdf': _pdf, '.docx': _docx, '.udf': _udf, '.txt': _txt}


def extract_text(filename: str, data: bytes) -> str:
    """Raises UnsupportedFile for a format we do not read and
    UnreadableDocument for a file we should be able to read but cannot."""
    reader = _READERS.get(PurePath(filename).suffix.lower())
    if reader is None:
        raise UnsupportedFile('Yalnızca PDF, Word (.docx), UDF ve düz metin dosyaları yüklenebilir.')
    # NUL bytes cannot be stored in a PostgreSQL text column.
    return reader(data).replace('\x00', '')
