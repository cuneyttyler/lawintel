import uuid

from django.conf import settings
from django.db import models

from .crypto import decrypt, encrypt


class AIProviderConfig(models.Model):
    """Which LLM provider/model/key the chat assistant (apps.rag.services)
    actually calls — admin-configurable (product.md, direct feedback: "add
    an admin panel with settings for our cloud API... give several options
    - OpenAI, Anthropic, Google, MistralAI") instead of hardcoded to
    Anthropic via the ANTHROPIC_API_KEY env var. Only one row is active at a
    time; save() enforces that so callers can just query is_active=True
    without a race between two "active" rows."""

    class Provider(models.TextChoices):
        ANTHROPIC = 'anthropic', 'Anthropic'
        OPENAI = 'openai', 'OpenAI'
        GOOGLE = 'google', 'Google (Gemini)'
        MISTRAL = 'mistral', 'Mistral AI'
        OPENROUTER = 'openrouter', 'OpenRouter'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    provider = models.CharField(max_length=20, choices=Provider.choices)
    model = models.CharField(max_length=100)
    # Encrypted at rest (apps.rag.crypto) — never serialized back to the
    # client in plaintext; API responses only ever show a masked hint.
    api_key_encrypted = models.TextField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.get_provider_display()} — {self.model}'

    def set_api_key(self, raw_key: str) -> None:
        self.api_key_encrypted = encrypt(raw_key)

    def get_api_key(self) -> str:
        return decrypt(self.api_key_encrypted)

    def masked_key_hint(self) -> str:
        try:
            raw = self.get_api_key()
        except ValueError:
            return '(çözülemedi)'
        return f'{"•" * 6}{raw[-4:]}' if len(raw) > 4 else '••••'

    def save(self, *args, **kwargs):
        if self.is_active:
            AIProviderConfig.objects.exclude(pk=self.pk).update(is_active=False)
        super().save(*args, **kwargs)


class ChatSession(models.Model):
    """A conversation. `scope_document` narrows retrieval to one decision/case
    file for the contextual-chat mode (product.md §5.1); null means global chat."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Null for a conversation held without signing in (a few are free);
    # such a session is reachable only by its unguessable id.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='chat_sessions', null=True, blank=True,
    )
    title = models.CharField(max_length=255, blank=True)
    scope_document = models.ForeignKey(
        'documents.Document', null=True, blank=True, on_delete=models.SET_NULL, related_name='+'
    )
    # Matter-scoped chat (product.md §8.1): retrieval also draws on the
    # matter's synced UYAP evrak, not just public karar/mevzuat.
    scope_matter = models.ForeignKey(
        'practice.Matter', null=True, blank=True, on_delete=models.SET_NULL, related_name='+'
    )
    # A chat about one of the user's own uploaded documents.
    scope_upload = models.ForeignKey(
        'practice.UploadedDocument', null=True, blank=True, on_delete=models.SET_NULL, related_name='+'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return self.title or str(self.id)


class ChatMessage(models.Model):
    class Role(models.TextChoices):
        USER = 'user', 'User'
        ASSISTANT = 'assistant', 'Assistant'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=20, choices=Role.choices)
    content = models.TextField()
    # [{document_id, title, chunk_text, url}, ...] — resolved sources shown to the
    # user per product.md §5.1 "show the retrieval, not just the answer"
    citations = models.JSONField(default=list, blank=True)
    # The result of checking the answer's references against its sources
    # (apps.rag.verification): {'status', 'issues', 'cited'}. Empty for
    # user messages and for the fixed replies that make no claims.
    verification = models.JSONField(default=dict, blank=True)
    # The answer stopped early — the provider failed or the user left —
    # and what is stored is only the part that had arrived.
    incomplete = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.role}: {self.content[:40]}'


class CitationReport(models.Model):
    """A user's report that an answer cites something wrongly. Holds its
    own copy of the question, answer and sources: the chat it came from may
    be deleted, and the account with it, before anyone reviews this."""

    class Status(models.TextChoices):
        OPEN = 'open', 'Açık'
        CONFIRMED = 'confirmed', 'Doğrulandı'
        REJECTED = 'rejected', 'Reddedildi'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='citation_reports'
    )
    message = models.ForeignKey(ChatMessage, null=True, blank=True, on_delete=models.SET_NULL, related_name='reports')
    # The citation marker the report is about (e.g. "2.1"); blank when it is about the answer as a whole.
    marker = models.CharField(max_length=50, blank=True)
    note = models.TextField(blank=True)
    question = models.TextField(blank=True)
    answer = models.TextField()
    citations = models.JSONField(default=list, blank=True)
    verification = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.marker or "yanıt"}: {self.note[:60]}'
