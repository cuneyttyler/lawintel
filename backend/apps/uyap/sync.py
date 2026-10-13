"""What happens to data the browser extension pushes (technical.md §12.3).

Every function here is an idempotent upsert: the extension re-sends
whatever it currently sees in UYAP and this module works out what is new,
what changed and what is gone. Alongside storing the data it keeps the
rest of the app in step — a new dosya gets a matter, a hearing gets a task,
a document seen for the first time gets a notification.
"""

import base64
import io
import zipfile
from datetime import timedelta
from xml.etree import ElementTree

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.accounts.models import Notification
from apps.practice.models import Deadline, Matter

from .models import CaseDocumentSync, CaseEvent, CaseFile, CaseHearing

HEARING_REMINDER_OFFSETS = [7, 1]
_MAX_UDF_BYTES = 20 * 1024 * 1024
_MAX_UDF_XML_BYTES = 60 * 1024 * 1024   # content.xml once decompressed


def _matter_for(case_file: CaseFile) -> Matter | None:
    return case_file.matters.order_by('created_at').first()


def _matter_link(case_file: CaseFile) -> str:
    matter = _matter_for(case_file)
    return f'/dosyalarim/{matter.id}' if matter else '/dosyalarim'


def _label(case_file: CaseFile) -> str:
    return ' '.join(filter(None, [case_file.mahkeme, case_file.uyap_dosya_no]))


# --- case files --------------------------------------------------------------

@transaction.atomic
def sync_case_files(owner, dosyalar: list[dict]) -> list[CaseFile]:
    synced = []
    for item in dosyalar:
        dosya_no = (item.get('uyap_dosya_no') or '').strip()
        if not dosya_no:
            continue
        defaults = {
            'mahkeme': item.get('mahkeme', ''),
            'dosya_turu': item.get('dosya_turu', ''),
            'raw_payload': item.get('raw_payload', {}),
        }
        # The list endpoint does not always carry the parties; only replace
        # them when the extension actually sent some.
        if item.get('taraflar'):
            defaults['taraflar'] = item['taraflar']
        case_file, created = CaseFile.objects.update_or_create(
            owner=owner, uyap_dosya_no=dosya_no, defaults=defaults,
        )
        if created:
            # Every dosya is worked on as a matter; make one so it shows up
            # in Dosyalarım without the lawyer having to create it. They
            # can merge it into a matter they already keep by hand.
            Matter.objects.create(
                owner=owner, case_file=case_file, title=_label(case_file) or dosya_no,
                stage=Matter.Stage.DURUSMA_BEKLENIYOR,
            )
        synced.append(case_file)
    return synced


def sync_parties(case_file: CaseFile, parties: list[dict]) -> int:
    cleaned = [
        {'rol': str(p.get('rol', '')).strip(), 'ad': str(p.get('ad', '')).strip()}
        for p in parties if str(p.get('ad', '')).strip()
    ]
    case_file.taraflar = cleaned
    case_file.save(update_fields=['taraflar', 'last_synced_at'])
    return len(cleaned)


# --- hearings ----------------------------------------------------------------

def _hearing_title(case_file: CaseFile, hearing: CaseHearing) -> str:
    return f"Duruşma — {_label(case_file)}{f' ({hearing.note})' if hearing.note else ''}"[:255]


def _upsert_hearing_task(case_file: CaseFile, hearing: CaseHearing) -> None:
    due = timezone.localtime(hearing.hearing_date).date()
    task = Deadline.objects.filter(hearing=hearing).first()
    if task is None:
        Deadline.objects.create(
            owner=case_file.owner, matter=_matter_for(case_file), hearing=hearing,
            title=_hearing_title(case_file, hearing), due_date=due,
            source=Deadline.Source.AUTO, reminder_offsets=HEARING_REMINDER_OFFSETS,
        )
        return
    changed = []
    if task.due_date != due:
        task.due_date = due
        # A hearing the lawyer had ticked off or dismissed is live again
        # once it has a new date.
        task.status = Deadline.Status.PENDING
        changed += ['due_date', 'status']
    title = _hearing_title(case_file, hearing)
    if task.title != title:
        task.title = title
        changed.append('title')
    if changed:
        task.save(update_fields=changed)


@transaction.atomic
def sync_hearings(case_file: CaseFile, hearings: list[dict]) -> dict:
    """Brings the dosya's UYAP hearings in line with `hearings`, and their
    tasks with them. Hearings added by hand in the app are never touched.

    A hearing is matched to an existing one by UYAP's id when the extension
    sends one, otherwise by its exact date and time. With an id, a changed
    date is a reschedule: the same task moves, and the lawyer is told.
    Without one, a changed date is indistinguishable from one hearing being
    cancelled and another set, and is handled as exactly that."""
    existing = list(case_file.hearings.filter(source='uyap'))
    by_uyap_id = {h.uyap_hearing_id: h for h in existing if h.uyap_hearing_id}
    by_date = {h.hearing_date: h for h in existing}
    kept: set = set()
    created = rescheduled = 0

    for item in hearings:
        when = parse_datetime(str(item.get('hearing_date') or ''))
        if when is None:
            continue
        if timezone.is_naive(when):
            when = timezone.make_aware(when)
        uyap_id = str(item.get('uyap_hearing_id') or '').strip()
        note = str(item.get('note') or '')[:255]

        hearing = (by_uyap_id.get(uyap_id) if uyap_id else None) or by_date.get(when)
        if hearing is None or hearing.id in kept:
            hearing = CaseHearing.objects.create(
                case_file=case_file, uyap_hearing_id=uyap_id, hearing_date=when, note=note, source='uyap',
            )
            created += 1
        else:
            previous = hearing.hearing_date
            hearing.hearing_date, hearing.note = when, note
            if uyap_id:
                hearing.uyap_hearing_id = uyap_id
            hearing.save(update_fields=['hearing_date', 'note', 'uyap_hearing_id'])
            if previous != when:
                rescheduled += 1
                Notification.objects.create(
                    owner=case_file.owner, kind=Notification.Kind.HEARING,
                    title=f'Duruşma tarihi değişti — {_label(case_file)}',
                    body=(f'{timezone.localtime(previous):%d.%m.%Y %H:%M} tarihli duruşma '
                          f'{timezone.localtime(when):%d.%m.%Y %H:%M} tarihine alındı.'),
                    link=_matter_link(case_file),
                )
        kept.add(hearing.id)
        _upsert_hearing_task(case_file, hearing)

    removed = [h for h in existing if h.id not in kept]
    for hearing in removed:
        hearing.delete()   # its task goes with it (Deadline.hearing cascades)
    return {'synced': len(kept), 'created': created, 'rescheduled': rescheduled, 'removed': len(removed)}


# --- procedural history ------------------------------------------------------

@transaction.atomic
def sync_events(case_file: CaseFile, events: list[dict]) -> int:
    rows = []
    for item in events:
        description = str(item.get('description') or '').strip()
        if not description:
            continue
        when = parse_datetime(str(item.get('event_date') or '')) if item.get('event_date') else None
        if when is not None and timezone.is_naive(when):
            when = timezone.make_aware(when)
        rows.append(CaseEvent(case_file=case_file, event_date=when, description=description[:500]))
    case_file.events.all().delete()
    CaseEvent.objects.bulk_create(rows)
    return len(rows)


# --- documents ---------------------------------------------------------------

class UnreadableDocument(ValueError):
    """The bytes the extension sent could not be turned into text."""


def extract_udf_text(data: bytes) -> str:
    """Text of a UYAP document (.udf). A UDF file is a zip archive holding
    `content.xml`, whose <content> element carries the document's text;
    the other elements describe formatting. Written from the published
    description of the format — it has not yet been run against a file
    taken from a real UYAP session, which is part of the extension work
    still to do (docs/uyap.md)."""
    if len(data) > _MAX_UDF_BYTES:
        raise UnreadableDocument('Belge çok büyük.')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            # The size is read from the archive's index before anything is
            # decompressed: a few kilobytes of zip can claim gigabytes.
            if archive.getinfo('content.xml').file_size > _MAX_UDF_XML_BYTES:
                raise UnreadableDocument('Belge çok büyük.')
            xml = archive.read('content.xml')
    except (zipfile.BadZipFile, KeyError) as exc:
        raise UnreadableDocument('UDF dosyası açılamadı.') from exc
    # A UDF document declares no document type. One that does is refused
    # unparsed: entity declarations are how XML is made to expand without
    # bound or to reach for other files.
    if b'<!DOCTYPE' in xml[:4096].upper() or b'<!ENTITY' in xml.upper():
        raise UnreadableDocument('UDF içeriği okunamadı.')
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as exc:
        raise UnreadableDocument('UDF içeriği okunamadı.') from exc
    content = root if root.tag == 'content' else root.find('.//content')
    text = (content.text or '') if content is not None else ''
    return '\n'.join(line.rstrip() for line in text.replace('\r\n', '\n').split('\n')).strip()


def _document_text(item: dict) -> str | None:
    """The document's text from whatever the extension sent: plain text, or
    the UDF file itself, base64-encoded. None means "nothing usable"."""
    if item.get('full_text'):
        return str(item['full_text'])
    if item.get('udf_base64'):
        try:
            return extract_udf_text(base64.b64decode(item['udf_base64'], validate=True))
        except ValueError:   # not base64 (binascii.Error is one), or not a readable UDF
            return None
    return None


@transaction.atomic
def sync_documents(case_file: CaseFile, documents: list[dict]) -> dict:
    synced = 0
    new_titles = []
    unreadable = 0
    for item in documents:
        evrak_id = str(item.get('uyap_evrak_id') or '').strip()
        if not evrak_id:
            continue
        text = _document_text(item)
        if text is None and (item.get('udf_base64') or item.get('full_text')):
            unreadable += 1
        defaults = {'title': str(item.get('title') or '')[:500]}
        if text is not None:
            defaults['full_text'] = text   # never blank out text we already have
        _, created = CaseDocumentSync.objects.update_or_create(
            case_file=case_file, uyap_evrak_id=evrak_id, defaults=defaults,
        )
        synced += 1
        if created:
            new_titles.append(defaults['title'] or 'Adsız evrak')

    # One notification per sync, not per document: the first sync of a
    # dosya can bring dozens, and that is not news.
    first_sync = case_file.synced_documents.count() == len(new_titles)
    if new_titles and not first_sync:
        Notification.objects.create(
            owner=case_file.owner, kind=Notification.Kind.NEW_DOCUMENT,
            title=f'{len(new_titles)} yeni evrak — {_label(case_file)}' if len(new_titles) > 1
            else f'Yeni evrak — {_label(case_file)}',
            body='\n'.join(new_titles[:20]), link=_matter_link(case_file),
        )
    return {'synced': synced, 'new': len(new_titles), 'unreadable': unreadable}


# --- device status -----------------------------------------------------------

def record_success(device) -> None:
    device.last_success_at = timezone.now()
    device.last_error = ''
    device.last_error_at = None
    device.save(update_fields=['last_success_at', 'last_error', 'last_error_at'])


def record_error(device, message: str) -> None:
    """The extension could not read UYAP (it changed, the session expired,
    the request was refused). Stored on the device for the settings page,
    and the lawyer is notified — at most once a day, since the extension
    retries every few minutes."""
    now = timezone.now()
    device.last_error = message[:500]
    device.last_error_at = now
    device.save(update_fields=['last_error', 'last_error_at'])
    recently = Notification.objects.filter(
        owner=device.owner, kind=Notification.Kind.SYNC_PROBLEM, created_at__gte=now - timedelta(hours=24),
    ).exists()
    if not recently:
        Notification.objects.create(
            owner=device.owner, kind=Notification.Kind.SYNC_PROBLEM,
            title='UYAP senkronizasyonu çalışmıyor',
            body=f'"{device.name or "Cihaz"}" UYAP verilerini okuyamadı: {message[:300]}',
            link='/ayarlar',
        )
