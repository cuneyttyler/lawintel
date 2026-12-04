from django.shortcuts import get_object_or_404
from rest_framework import permissions, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import plans
from apps.api.sse import sse_response
from apps.api.throttling import ScopedThrottle

from . import providers
from .models import AIProviderConfig, ChatMessage, ChatSession, CitationReport
from .providers import ProviderError
from .serializers import AIProviderConfigSerializer, ChatSessionDetailSerializer, ChatSessionSerializer
from .services import stream_answer


def _own_sessions(request):
    """The conversations this request may touch: a signed-in user's own, or,
    for a visitor, the ownerless ones (a visitor knows a session by its id;
    there is no list of them)."""
    if request.user.is_authenticated:
        return ChatSession.objects.filter(owner=request.user)
    return ChatSession.objects.filter(owner__isnull=True)


class ChatSessionViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.AllowAny]
    serializer_class = ChatSessionSerializer

    def get_queryset(self):
        qs = _own_sessions(self.request)
        return qs.none() if self.action == 'list' and not self.request.user.is_authenticated else qs

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return ChatSessionDetailSerializer
        return super().get_serializer_class()

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user if self.request.user.is_authenticated else None)




class CitationReportView(APIView):
    """POST /chat/messages/<id>/report/ {marker?, note?} — the user says an
    answer cites something wrongly. The answer and its sources are copied
    into the report, so it can still be reviewed after the chat is deleted."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, message_id):
        message = get_object_or_404(
            ChatMessage, id=message_id, session__owner=request.user, role=ChatMessage.Role.ASSISTANT,
        )
        question = (
            message.session.messages.filter(role=ChatMessage.Role.USER, created_at__lte=message.created_at)
            .order_by('-created_at').values_list('content', flat=True).first() or ''
        )
        report = CitationReport.objects.create(
            reporter=request.user, message=message,
            marker=str(request.data.get('marker') or '').strip()[:50],
            note=str(request.data.get('note') or '').strip()[:2000],
            question=question, answer=message.content, citations=message.citations,
            verification=message.verification,
        )
        return Response({'id': str(report.id)}, status=201)


class ChatAskStreamView(APIView):
    """SSE stream for one question in a session:

        user_message -> retrieving* -> sources -> token* -> done -> saved
                                                         -> error -> saved?

    The session's earlier messages go to the model as conversation
    history. The assistant's message is stored when the stream ends,
    however it ends: a complete answer with its verification result, or —
    if the provider failed or the client went away mid-answer — whatever
    text had arrived, marked incomplete. A question with no answer text at
    all stores nothing for the assistant.

    Each question counts against the month's allowance (402 when it is used
    up). It is given back if no answer from the model came of it: nothing
    relevant was found, no provider is configured, or the provider failed
    before writing anything.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedThrottle]
    throttle_scope = 'ai'

    def post(self, request, session_id):
        session = get_object_or_404(_own_sessions(request), id=session_id)
        question = (request.data.get('question') or '').strip()
        if not question:
            return Response({'detail': 'question alanı zorunludur.'}, status=400)
        mode = request.data.get('mode') or (
            request.user.default_response_mode if request.user.is_authenticated else 'plain'
        )
        plans.consume_for_request(request, plans.CHAT)

        history = [
            {'role': m.role, 'content': m.content}
            for m in session.messages.order_by('created_at').only('role', 'content')
        ]
        user_msg = ChatMessage.objects.create(session=session, role=ChatMessage.Role.USER, content=question)
        if not session.title:
            session.title = question[:60]
            session.save(update_fields=['title'])

        country = session.scope_document.source.country_id if session.scope_document else None

        def event_stream():
            yield {'type': 'user_message', 'id': str(user_msg.id)}
            state = {'text': '', 'citations': [], 'verification': {}, 'complete': False, 'grounded': False}
            saved = []

            def save():
                if saved or not state['text'].strip():
                    return
                saved.append(ChatMessage.objects.create(
                    session=session, role=ChatMessage.Role.ASSISTANT, content=state['text'],
                    citations=state['citations'], verification=state['verification'],
                    incomplete=not state['complete'],
                ))
                session.save(update_fields=['updated_at'])

            try:
                for event in stream_answer(
                    question, mode=mode, country=country, history=history,
                    scope_document=session.scope_document, scope_matter=session.scope_matter,
                    scope_upload=session.scope_upload,
                ):
                    kind = event['type']
                    if kind == 'sources':
                        state['citations'] = event['citations']
                    elif kind == 'token':
                        state['text'] += event['text']
                    elif kind == 'done':
                        state.update(text=event['full_text'], citations=event['citations'],
                                     verification=event.get('verification') or {}, complete=True,
                                     grounded=bool(event.get('grounded')))
                    elif kind == 'error':
                        state['text'] = event.get('partial', '')
                        # `partial` and `citations` are for this function,
                        # not the client, which has already received both.
                        event = {k: v for k, v in event.items() if k not in ('partial', 'citations')}
                    if kind in ('done', 'error'):
                        # Stored before the client hears the outcome: a page
                        # reloaded the moment the answer ends must find it.
                        save()
                    yield event
            finally:
                # Also reached when the client disconnects mid-stream (the
                # generator is closed) with nothing stored yet.
                save()
                if not state['grounded'] and not (state['text'].strip() and not state['complete']):
                    plans.refund_for_request(request, plans.CHAT)
            # Outside the `finally`: a generator that yields while being
            # closed raises RuntimeError. Only a still-connected client is told.
            if saved:
                yield {'type': 'saved', 'id': str(saved[0].id), 'incomplete': saved[0].incomplete}

        return sse_response(request, event_stream())


# --- Admin panel: AI provider configuration -------------------------------
# Direct feedback: "add an admin panel with settings for our cloud API...
# give several options - OpenAI, Anthropic, Google, MistralAI etc." All
# three views below are IsAdminUser-only (request.user.is_staff) — this is
# a credential management surface, not a user-facing setting.

class AIProviderListView(APIView):
    """Static — the 4 supported providers are a code-level fact (each needs
    its own integration in apps.rag.providers), not something to derive
    from anywhere at runtime."""

    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        return Response([{'value': v, 'label': l} for v, l in AIProviderConfig.Provider.choices])


class AIProviderModelsView(APIView):
    """Real models the given key can actually use, fetched live from the
    provider's own API — not a hardcoded list that goes stale the moment a
    provider ships something new (same reasoning as ChamberListView/
    NormTypeListView in apps.documents.views). The key is passed directly
    in this one request, not persisted — the admin panel calls this before
    the config is saved, to populate the model dropdown."""

    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        provider = request.query_params.get('provider', '')
        api_key = request.query_params.get('api_key', '')
        if not provider or not api_key:
            return Response({'detail': 'provider ve api_key gereklidir.'}, status=400)
        try:
            models = providers.list_models(provider, api_key)
        except ProviderError as exc:
            return Response({'detail': f'Sağlayıcıdan model listesi alınamadı: {exc}'}, status=400)
        except Exception as exc:
            return Response({'detail': f'Beklenmeyen hata: {exc}'}, status=502)
        return Response({'models': models})


class AIProviderConfigView(APIView):
    """GET the active config (key masked); POST to save a new one and make
    it active (AIProviderConfig.save() deactivates any previous row)."""

    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        config = AIProviderConfig.objects.filter(is_active=True).first()
        if config is None:
            return Response(None)
        return Response(AIProviderConfigSerializer(config).data)

    def post(self, request):
        serializer = AIProviderConfigSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return Response(AIProviderConfigSerializer(instance).data, status=201)
