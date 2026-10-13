"""The user's own documents and drafts: uploads (read, summarised, searched
against the index, asked about) and petitions in progress."""

import re
from collections import Counter

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, parsers, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts import plans
from apps.api.throttling import ScopedThrottle
from apps.documents.serializers import DocumentListSerializer
from apps.rag.providers import ProviderError
from apps.rag.services import ERROR_MESSAGES, NoProviderConfigured, generate
from apps.search.retrieval import attach_text, retrieve
from apps.search.text import extract_keywords
from apps.uyap.sync import UnreadableDocument

from . import drafting
from .extraction import UnsupportedFile, extract_text
from .models import Draft, PetitionTemplate, UploadedDocument
from .serializers import DraftSerializer, UploadedDocumentDetailSerializer, UploadedDocumentSerializer

ANALYSIS_PROMPT = """Sen bir hukuk bürosunda belge inceleyen bir asistansın. Yalnızca sana verilen belgeye dayan; belgede olmayan hiçbir bilgi ekleme.

Cevabını tam olarak şu biçimde ver:
ÖZET: Belgenin 3-5 cümlelik özeti.
KRONOLOJİ:
- GG.AA.YYYY: olay
- GG.AA.YYYY: olay
Belgede tarihli olay yoksa KRONOLOJİ başlığının altına hiçbir şey yazma. Tarihleri belgede yazdığı gibi kullan; tarih uydurma."""

_ANALYSIS_CHARS = 24000
_CHRONOLOGY_LINE = re.compile(r'^\s*[-•*]\s*(.+?)\s*[:—–]\s+(.+)$')


def _ai_error(exc) -> Response:
    if isinstance(exc, NoProviderConfigured):
        return Response({'detail': 'AI asistanı yapılandırılmamış.'}, status=503)
    return Response({'detail': ERROR_MESSAGES.get(exc.kind, ERROR_MESSAGES['unknown'])}, status=503)


def parse_analysis(reply: str) -> tuple[str, list[dict]]:
    head, _, tail = reply.partition('KRONOLOJİ')
    summary = re.sub(r'^\s*\**\s*ÖZET\s*\**\s*:\s*', '', head.strip(), flags=re.IGNORECASE).strip().strip('*').strip()
    chronology = []
    for line in tail.splitlines():
        match = _CHRONOLOGY_LINE.match(line)
        if match:
            chronology.append({'date': match.group(1).strip('* '), 'event': match.group(2).strip()})
    return summary, chronology


def key_terms(text: str, count: int = 10) -> str:
    """The document's most frequent meaningful words, as a search query —
    how "find precedents for this document" decides what to look up. Short
    words are left out: in a legal text they are mostly connective."""
    words = [word for word in extract_keywords(text[:40000]) if len(word) >= 5]
    return ' '.join(word for word, _ in Counter(words).most_common(count))


class UploadedDocumentViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.DestroyModelMixin, viewsets.GenericViewSet,
):
    """The user's own uploaded documents. Private to the owner; the file is
    never served back, only its extracted text."""

    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [parsers.MultiPartParser, parsers.JSONParser]
    throttle_scope = None   # set per action, on the ones that call the model

    def get_queryset(self):
        return UploadedDocument.objects.filter(owner=self.request.user)

    def get_serializer_class(self):
        return UploadedDocumentSerializer if self.action == 'list' else UploadedDocumentDetailSerializer

    def create(self, request, *args, **kwargs):
        upload = request.FILES.get('file')
        if upload is None:
            return Response({'file': ['Bir dosya seçin.']}, status=400)
        if upload.size > settings.UPLOAD_MAX_BYTES:
            limit = settings.UPLOAD_MAX_BYTES // (1024 * 1024)
            return Response({'file': [f'Dosya çok büyük (en fazla {limit} MB).']}, status=400)
        if not upload.name.lower().endswith(settings.UPLOAD_EXTENSIONS):
            return Response({'file': ['Yalnızca PDF, Word (.docx), UDF ve düz metin dosyaları yüklenebilir.']}, status=400)

        matter = None
        if request.data.get('matter'):
            matter = request.user.matters.filter(id=request.data['matter']).first()
            if matter is None:
                return Response({'matter': ['Geçersiz değer - obje bulunamadı.']}, status=400)

        data = upload.read()
        try:
            text = extract_text(upload.name, data)
            status = UploadedDocument.TextStatus.OK if text.strip() else UploadedDocument.TextStatus.EMPTY
        except UnsupportedFile as exc:
            return Response({'file': [str(exc)]}, status=400)
        except UnreadableDocument:
            text, status = '', UploadedDocument.TextStatus.FAILED

        plans.consume(request.user, plans.UPLOAD)
        upload.seek(0)
        document = UploadedDocument.objects.create(
            owner=request.user, matter=matter, original_name=upload.name[:255], size=upload.size,
            title=(request.data.get('title') or upload.name.rsplit('.', 1)[0])[:255],
            file=upload, full_text=text, text_status=status,
        )
        return Response(UploadedDocumentDetailSerializer(document).data, status=201)

    def perform_destroy(self, instance):
        instance.file.delete(save=False)   # the row going must take the stored file with it
        instance.delete()

    @action(detail=True, methods=['post'], throttle_classes=[ScopedThrottle], throttle_scope='ai')
    def analyze(self, request, pk=None):
        """Summary and chronology, generated once and kept."""
        document = self.get_object()
        if document.analyzed_at is None:
            if not document.full_text.strip():
                return Response({'detail': 'Bu belgenin metni okunamadığı için incelenemiyor.'}, status=400)
            plans.consume(request.user, plans.AI_DOCUMENT)
            try:
                reply, _model = generate(ANALYSIS_PROMPT, f'BELGE: {document.title}\n\n{document.full_text[:_ANALYSIS_CHARS]}')
            except (NoProviderConfigured, ProviderError) as exc:
                plans.refund(request.user, plans.AI_DOCUMENT)
                return _ai_error(exc)
            document.summary, document.chronology = parse_analysis(reply)
            if not document.summary:
                document.summary = reply.strip()[:2000]
            document.analyzed_at = timezone.now()
            document.save(update_fields=['summary', 'chronology', 'analyzed_at'])
        return Response(UploadedDocumentDetailSerializer(document).data)

    @action(detail=True, methods=['get'])
    def precedents(self, request, pk=None):
        """Decisions and legislation in the index that this document is
        about, found from its most frequent terms."""
        document = self.get_object()
        query = key_terms(document.full_text)
        results = retrieve(query, limit=10) if query else []
        attach_text(results)
        return Response({
            'query': query,
            'results': DocumentListSerializer(results, many=True, context={'query': ''}).data,
        })


class DraftViewSet(viewsets.ModelViewSet):
    """Petition drafts. Created from a template and a set of values, then
    edited freely; `body` is the whole text."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = DraftSerializer
    throttle_scope = None   # set per action, on the one that calls the model

    def get_queryset(self):
        return Draft.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        template = serializer.validated_data.get('template')
        values = serializer.validated_data.get('values') or {}
        body = serializer.validated_data.get('body') or (drafting.render_template(template, values) if template else '')
        serializer.save(owner=self.request.user, body=body)

    @action(detail=False, methods=['post'])
    def suggest_precedents(self, request):
        """Precedents for a dispute described in words, each with the line
        to cite it by."""
        query = str(request.data.get('query') or '').strip()
        if not query:
            return Response({'query': ['Uyuşmazlığı birkaç kelimeyle yazın.']}, status=400)
        documents = drafting.suggest_precedents(query)
        attach_text(documents)
        rows = DocumentListSerializer(documents, many=True, context={'query': ''}).data
        for row, document in zip(rows, documents):
            row['citation_line'] = drafting.citation_line(document)
        return Response({'results': rows})

    @action(detail=False, methods=['post'], throttle_classes=[ScopedThrottle], throttle_scope='ai')
    def draft_section(self, request):
        """An AI-written "AÇIKLAMALAR" section from the facts given, citing
        retrieved precedents, with its references checked."""
        facts = str(request.data.get('facts') or '').strip()
        if len(facts) < 20:
            return Response({'facts': ['Olayı en az birkaç cümleyle anlatın.']}, status=400)
        plans.consume(request.user, plans.DRAFT_SECTION)
        try:
            return Response(drafting.draft_section(facts, str(request.data.get('request') or '')))
        except (NoProviderConfigured, ProviderError) as exc:
            plans.refund(request.user, plans.DRAFT_SECTION)
            return _ai_error(exc)

    @action(detail=True, methods=['get'])
    def export(self, request, pk=None):
        draft = self.get_object()
        kind = request.query_params.get('type', 'docx')
        name = re.sub(r'[^\w\- ]', '', draft.title, flags=re.UNICODE).strip() or 'dilekce'
        if kind == 'docx':
            data, content_type = drafting.to_docx(draft.title, draft.body), (
                'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        elif kind == 'udf':
            data, content_type = drafting.to_udf(draft.body), 'application/octet-stream'
        elif kind == 'txt':
            data, content_type = draft.body.encode('utf-8'), 'text/plain; charset=utf-8'
        else:
            return Response({'type': ['docx, udf veya txt olmalı.']}, status=400)
        response = HttpResponse(data, content_type=content_type)
        # RFC 5987, so a Turkish title survives as the file name.
        from urllib.parse import quote

        response['Content-Disposition'] = (
            f'attachment; filename="dilekce.{kind}"; filename*=UTF-8\'\'{quote(name)}.{kind}'
        )
        return response


__all__ = ['DraftViewSet', 'PetitionTemplate', 'UploadedDocumentViewSet']
