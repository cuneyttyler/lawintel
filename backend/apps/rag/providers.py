"""Multi-provider LLM abstraction: the admin panel chooses provider, model
and key (AIProviderConfig); this module is the only place that knows how to
talk to each one. Two operations per provider:

- `list_models`: the models the given key can actually use, fetched live,
  for the admin panel's dropdown.
- `stream_chat`: a conversation in, text chunks out.

Anthropic goes through its SDK. OpenAI, Google and Mistral go through plain
httpx calls against each provider's public REST API rather than three more
SDK dependencies.

What has been run against a real key: Anthropic and Mistral. OpenAI and
Google are written against their documented contracts and have never been
exercised here; each raises ProviderError with the provider's own message
rather than degrading quietly, so a wrong assumption shows up on first use.
"""

import json
from collections.abc import Iterator

import httpx

_TIMEOUT = 30.0
_STREAM_TIMEOUT = 120.0
_MAX_TOKENS = 4096

Message = dict  # {'role': 'user' | 'assistant', 'content': str}


class ProviderError(Exception):
    """A provider call failed. `kind` says how, so callers can tell the
    user something useful and decide whether retrying makes sense:

    'auth'        the key was rejected (wrong, revoked, no access to the model)
    'rate_limit'  too many requests or quota exhausted
    'billing'     the provider account has no active subscription or credit
    'timeout'     no answer in time, or the connection dropped
    'unavailable' the provider reported a server-side failure
    'bad_request' the provider rejected the request itself (e.g. unknown model)
    'unknown'     anything else
    """

    def __init__(self, message: str, kind: str = 'unknown'):
        super().__init__(message)
        self.kind = kind


class _Truncated:
    """Yielded once, after the last text chunk, when the provider stopped
    because it hit the output limit rather than because it was finished."""

    def __repr__(self):
        return 'TRUNCATED'


TRUNCATED = _Truncated()


def _kind_for_status(status: int) -> str:
    if status in (401, 403):
        return 'auth'
    if status == 402:
        return 'billing'
    if status == 429:
        return 'rate_limit'
    if status in (400, 404, 422):
        return 'bad_request'
    if status >= 500:
        return 'unavailable'
    return 'unknown'


def _raise_for_response(resp: httpx.Response) -> None:
    if resp.status_code != 200:
        if not resp.is_closed and not resp.is_stream_consumed:
            resp.read()
        raise ProviderError(resp.text[:1000], _kind_for_status(resp.status_code))


def _translate_transport_errors(fn):
    """Network-level failures become ProviderError('timeout'/'unavailable')
    instead of leaking httpx exception types to callers."""

    def wrapper(*args, **kwargs):
        try:
            yield from fn(*args, **kwargs)
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError(f'Zaman aşımı: {exc}', 'timeout') from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f'Bağlantı hatası: {exc}', 'timeout') from exc

    return wrapper


def _get_models(url: str, **kwargs) -> dict:
    try:
        resp = httpx.get(url, timeout=_TIMEOUT, **kwargs)
    except httpx.TimeoutException as exc:
        raise ProviderError(f'Zaman aşımı: {exc}', 'timeout') from exc
    except httpx.HTTPError as exc:
        raise ProviderError(f'Bağlantı hatası: {exc}', 'timeout') from exc
    _raise_for_response(resp)
    return resp.json()


# --- Anthropic ---------------------------------------------------------

def _anthropic_list_models(api_key: str) -> list[str]:
    payload = _get_models(
        'https://api.anthropic.com/v1/models',
        headers={'x-api-key': api_key, 'anthropic-version': '2023-06-01'},
    )
    return [m['id'] for m in payload.get('data', [])]


def _anthropic_stream_chat(api_key: str, model: str, system: str, messages: list[Message]) -> Iterator:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key, timeout=_STREAM_TIMEOUT, max_retries=1)
    try:
        with client.messages.stream(
            model=model, max_tokens=_MAX_TOKENS, system=system, messages=messages,
        ) as stream:
            yield from stream.text_stream
            if stream.get_final_message().stop_reason == 'max_tokens':
                yield TRUNCATED
    except anthropic.AuthenticationError as exc:
        raise ProviderError(str(exc), 'auth') from exc
    except anthropic.PermissionDeniedError as exc:
        raise ProviderError(str(exc), 'auth') from exc
    except anthropic.RateLimitError as exc:
        raise ProviderError(str(exc), 'rate_limit') from exc
    except (anthropic.APITimeoutError, anthropic.APIConnectionError) as exc:
        raise ProviderError(str(exc), 'timeout') from exc
    except (anthropic.BadRequestError, anthropic.NotFoundError) as exc:
        raise ProviderError(str(exc), 'bad_request') from exc
    except anthropic.APIStatusError as exc:
        raise ProviderError(str(exc), _kind_for_status(exc.status_code)) from exc


# --- OpenAI-compatible chat completions (OpenAI, Mistral) ----------------

def _openai_style_stream(url: str, api_key: str, model: str, system: str, messages: list[Message]) -> Iterator:
    with httpx.stream(
        'POST', url,
        headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
        json={
            'model': model, 'stream': True, 'max_tokens': _MAX_TOKENS,
            'messages': [{'role': 'system', 'content': system}, *messages],
        },
        timeout=_STREAM_TIMEOUT,
    ) as resp:
        _raise_for_response(resp)
        truncated = False
        for line in resp.iter_lines():
            if not line.startswith('data:'):
                continue
            payload = line[len('data:'):].strip()
            if payload == '[DONE]':
                break
            choice = (json.loads(payload).get('choices') or [{}])[0]
            if text := (choice.get('delta') or {}).get('content'):
                yield text
            if choice.get('finish_reason') == 'length':
                truncated = True
        if truncated:
            yield TRUNCATED


def _openai_list_models(api_key: str) -> list[str]:
    payload = _get_models('https://api.openai.com/v1/models', headers={'Authorization': f'Bearer {api_key}'})
    # Chat-capable models only, by convention of OpenAI's own model id
    # scheme — the endpoint returns everything including embeddings/
    # moderation/whisper models, which aren't valid chat targets.
    ids = [m['id'] for m in payload.get('data', [])]
    return sorted(mid for mid in ids if any(p in mid for p in ('gpt', 'o1', 'o3', 'o4', 'chatgpt')))


@_translate_transport_errors
def _openai_stream_chat(api_key: str, model: str, system: str, messages: list[Message]) -> Iterator:
    yield from _openai_style_stream('https://api.openai.com/v1/chat/completions', api_key, model, system, messages)


def _mistral_list_models(api_key: str) -> list[str]:
    payload = _get_models('https://api.mistral.ai/v1/models', headers={'Authorization': f'Bearer {api_key}'})
    return sorted(m['id'] for m in payload.get('data', []))


def _openrouter_list_models(api_key: str) -> list[str]:
    payload = _get_models('https://openrouter.ai/api/v1/models', headers={'Authorization': f'Bearer {api_key}'})
    return sorted(m['id'] for m in payload.get('data', []))


@_translate_transport_errors
def _openrouter_stream_chat(api_key: str, model: str, system: str, messages: list[Message]) -> Iterator:
    yield from _openai_style_stream('https://openrouter.ai/api/v1/chat/completions', api_key, model, system, messages)


@_translate_transport_errors
def _mistral_stream_chat(api_key: str, model: str, system: str, messages: list[Message]) -> Iterator:
    yield from _openai_style_stream('https://api.mistral.ai/v1/chat/completions', api_key, model, system, messages)


# --- Google (Gemini API) --------------------------------------------------

def _google_list_models(api_key: str) -> list[str]:
    payload = _get_models('https://generativelanguage.googleapis.com/v1beta/models', params={'key': api_key})
    # Only models that actually support chat generation — the endpoint also
    # lists embedding/vision-only/etc. models under the same list.
    return sorted(
        m['name'].removeprefix('models/')
        for m in payload.get('models', [])
        if 'generateContent' in m.get('supportedGenerationMethods', [])
    )


@_translate_transport_errors
def _google_stream_chat(api_key: str, model: str, system: str, messages: list[Message]) -> Iterator:
    contents = [
        {'role': 'model' if m['role'] == 'assistant' else 'user', 'parts': [{'text': m['content']}]}
        for m in messages
    ]
    with httpx.stream(
        'POST',
        f'https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent',
        params={'key': api_key, 'alt': 'sse'},
        headers={'Content-Type': 'application/json'},
        json={
            'contents': contents,
            'systemInstruction': {'parts': [{'text': system}]},
            'generationConfig': {'maxOutputTokens': _MAX_TOKENS},
        },
        timeout=_STREAM_TIMEOUT,
    ) as resp:
        _raise_for_response(resp)
        truncated = False
        for line in resp.iter_lines():
            if not line.startswith('data:'):
                continue
            payload = line[len('data:'):].strip()
            if not payload:
                continue
            for candidate in json.loads(payload).get('candidates', []):
                for part in (candidate.get('content') or {}).get('parts', []):
                    if text := part.get('text'):
                        yield text
                if candidate.get('finishReason') == 'MAX_TOKENS':
                    truncated = True
        if truncated:
            yield TRUNCATED


# --- stand-in for browser tests ------------------------------------------

def _fake_stream_chat(api_key: str, model: str, system: str, messages: list[Message]) -> Iterator:
    """A deterministic "model" so the browser tests can exercise the chat
    screen — streaming, citation markers, the verification notice —
    without a provider account. Only reachable when settings.AI_FAKE_PROVIDER
    is on, which only the e2e settings do. It answers from the first
    passage it was given, in the Markdown real models write, and misbehaves
    on request: a question containing "uydur" gets an invented case number,
    one containing "hata" fails, one containing "liste" gets headings and lists."""
    last = messages[-1]['content']
    # The one-shot prompts (summary, document analysis, draft section) are
    # recognised by their instructions and answered in the format each asks for.
    if 'KRONOLOJİ' in system:
        yield 'ÖZET: Belgede bir alacak talebi anlatılmaktadır.\nKRONOLOJİ:\n- 14.03.2023: İhtarname gönderildi\n- 02.05.2023: Dava açıldı'
        return
    if 'UYUŞMAZLIK:' in system:
        yield 'ÖZET: Deneme özeti: karar kira ilişkisine dairdir.\nUYUŞMAZLIK: Kira sözleşmesinden doğan uyuşmazlık.\nSONUÇ: Bozma'
        return
    if 'AÇIKLAMALAR bölümünü yaz' in system:
        yield '1. Davalı, kira bedelini ödememiştir.\n2. Yargıtay 2019/4455 E. sayılı kararı da bu yöndedir.'
        return
    question = last.rsplit('SORU: ', 1)[-1].rsplit('SON SORU: ', 1)[-1]
    if 'ARAMA SORGUSU' in last:
        yield question.split('\n')[0].strip()
        return
    if 'hata' in question.lower():
        yield 'Yanıtın ilk kısmı. '
        raise ProviderError('simulated outage', 'unavailable')
    turn = sum(1 for m in messages if m['role'] == 'user')
    if 'liste' in question.lower():
        yield '## Kısa cevap\n\nÜç nokta var:\n\n'
        yield '- **Birinci** nokta [1.1]\n- *İkinci* nokta\n  - Alt nokta\n\n'
        yield '1. Önce `ihtar` çekilir\n2. Sonra süre beklenir\n\n---\n\nTablo | kullanılmaz\n'
        return
    yield f'({turn}. soru) Kaynaklara göre '
    yield '**ilgili hüküm** şöyledir [1.1]. '
    if 'uydur' in question.lower():
        yield 'Ayrıca Yargıtay 2019/4455 E. sayılı kararı da aynı yöndedir. '
    yield 'Ayrıntı için kaynağı inceleyin [1].'


_LIST_MODELS = {
    'anthropic': _anthropic_list_models,
    'openai': _openai_list_models,
    'google': _google_list_models,
    'mistral': _mistral_list_models,
    'openrouter': _openrouter_list_models,
}

_STREAM_CHAT = {
    'anthropic': _anthropic_stream_chat,
    'openai': _openai_stream_chat,
    'google': _google_stream_chat,
    'mistral': _mistral_stream_chat,
    'openrouter': _openrouter_stream_chat,
}


def list_models(provider: str, api_key: str) -> list[str]:
    fn = _LIST_MODELS.get(provider)
    if fn is None:
        raise ProviderError(f'Bilinmeyen sağlayıcı: {provider}', 'bad_request')
    return fn(api_key)


def stream_chat(provider: str, api_key: str, model: str, system: str, messages: list[Message]) -> Iterator:
    """Yields the answer as text chunks; may yield TRUNCATED once at the end.
    `messages` is the conversation, oldest first, ending with a user turn."""
    if provider == 'fake':
        from django.conf import settings

        if not getattr(settings, 'AI_FAKE_PROVIDER', False):
            raise ProviderError('The fake provider is only available to the browser tests.', 'bad_request')
        yield from _fake_stream_chat(api_key, model, system, messages)
        return
    fn = _STREAM_CHAT.get(provider)
    if fn is None:
        raise ProviderError(f'Bilinmeyen sağlayıcı: {provider}', 'bad_request')
    yield from fn(api_key, model, system, messages)


def complete(provider: str, api_key: str, model: str, system: str, messages: list[Message]) -> str:
    """The whole answer as one string, for short internal calls."""
    return ''.join(chunk for chunk in stream_chat(provider, api_key, model, system, messages) if isinstance(chunk, str))
