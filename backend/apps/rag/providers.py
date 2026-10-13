"""Multi-provider LLM abstraction (product.md, direct feedback: admin-
configurable provider/model/key instead of hardcoded Anthropic). Two
operations per provider: `list_models` (for the admin panel's model
dropdown — real models the given key can actually use, not a hand-maintained
list that goes stale the moment a provider ships something new) and
`stream_chat` (what apps.rag.services.stream_answer actually calls to
generate an answer).

Anthropic goes through the `anthropic` SDK (already a project dependency,
already proven working). OpenAI/Google/Mistral go through direct httpx calls
against each provider's own public REST API rather than adding three more
heavy SDK dependencies — consistent with how apps/search/adapters.py talks
to government sites directly rather than through wrapper libraries, and
keeps this dev machine's chronic disk-space constraint (docs/product.md
§14.2) from getting worse for three SDKs whose only job here is "make one
HTTP call."

Honesty note: these are built against each provider's public, stable,
widely-documented REST API contract (OpenAI Chat Completions, Google Gemini
generateContent, Mistral's OpenAI-compatible endpoint) — not verified live
in this session the way the reverse-engineered government endpoints
elsewhere in this codebase were, since that would need real API keys for
all three. Each function fails loudly (raises with the provider's own error
body) rather than silently degrading, so a wrong assumption surfaces
immediately against a real key instead of masquerading as success.
"""

import json
from collections.abc import Iterator

import httpx

_TIMEOUT = 30.0
_STREAM_TIMEOUT = 120.0
_MAX_TOKENS = 4096


class ProviderError(Exception):
    """Raised with the provider's own error message where possible, so a
    misconfigured key/model surfaces a real diagnostic, not a generic 500."""


# --- Anthropic ---------------------------------------------------------

def _anthropic_list_models(api_key: str) -> list[str]:
    resp = httpx.get(
        'https://api.anthropic.com/v1/models',
        headers={'x-api-key': api_key, 'anthropic-version': '2023-06-01'},
        timeout=_TIMEOUT,
    )
    if resp.status_code != 200:
        raise ProviderError(resp.text)
    return [m['id'] for m in resp.json().get('data', [])]


def _anthropic_stream_chat(api_key: str, model: str, system: str, user_message: str) -> Iterator[str]:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    with client.messages.stream(
        model=model, max_tokens=_MAX_TOKENS, system=system,
        messages=[{'role': 'user', 'content': user_message}],
    ) as stream:
        yield from stream.text_stream


# --- OpenAI --------------------------------------------------------------

def _openai_list_models(api_key: str) -> list[str]:
    resp = httpx.get(
        'https://api.openai.com/v1/models',
        headers={'Authorization': f'Bearer {api_key}'},
        timeout=_TIMEOUT,
    )
    if resp.status_code != 200:
        raise ProviderError(resp.text)
    # Chat-capable models only, by convention of OpenAI's own model id
    # scheme — the endpoint returns everything including embeddings/
    # moderation/whisper models, which aren't valid chat targets.
    ids = [m['id'] for m in resp.json().get('data', [])]
    return sorted(mid for mid in ids if any(p in mid for p in ('gpt', 'o1', 'o3', 'o4', 'chatgpt')))


def _openai_stream_chat(api_key: str, model: str, system: str, user_message: str) -> Iterator[str]:
    with httpx.stream(
        'POST', 'https://api.openai.com/v1/chat/completions',
        headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
        json={
            'model': model, 'stream': True, 'max_tokens': _MAX_TOKENS,
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user_message}],
        },
        timeout=_STREAM_TIMEOUT,
    ) as resp:
        if resp.status_code != 200:
            resp.read()
            raise ProviderError(resp.text)
        for line in resp.iter_lines():
            if not line.startswith('data:'):
                continue
            payload = line[len('data:'):].strip()
            if payload == '[DONE]':
                return
            chunk = json.loads(payload)
            delta = chunk.get('choices', [{}])[0].get('delta', {})
            if text := delta.get('content'):
                yield text


# --- Mistral (OpenAI-compatible chat completions API) --------------------

def _mistral_list_models(api_key: str) -> list[str]:
    resp = httpx.get(
        'https://api.mistral.ai/v1/models',
        headers={'Authorization': f'Bearer {api_key}'},
        timeout=_TIMEOUT,
    )
    if resp.status_code != 200:
        raise ProviderError(resp.text)
    return sorted(m['id'] for m in resp.json().get('data', []))


def _mistral_stream_chat(api_key: str, model: str, system: str, user_message: str) -> Iterator[str]:
    with httpx.stream(
        'POST', 'https://api.mistral.ai/v1/chat/completions',
        headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
        json={
            'model': model, 'stream': True, 'max_tokens': _MAX_TOKENS,
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user_message}],
        },
        timeout=_STREAM_TIMEOUT,
    ) as resp:
        if resp.status_code != 200:
            resp.read()
            raise ProviderError(resp.text)
        for line in resp.iter_lines():
            if not line.startswith('data:'):
                continue
            payload = line[len('data:'):].strip()
            if payload == '[DONE]':
                return
            chunk = json.loads(payload)
            delta = chunk.get('choices', [{}])[0].get('delta', {})
            if text := delta.get('content'):
                yield text


# --- Google (Gemini API) --------------------------------------------------

def _google_list_models(api_key: str) -> list[str]:
    resp = httpx.get(
        'https://generativelanguage.googleapis.com/v1beta/models',
        params={'key': api_key},
        timeout=_TIMEOUT,
    )
    if resp.status_code != 200:
        raise ProviderError(resp.text)
    models = resp.json().get('models', [])
    # Only models that actually support chat generation — the endpoint also
    # lists embedding/vision-only/etc. models under the same list.
    return sorted(
        m['name'].removeprefix('models/')
        for m in models
        if 'generateContent' in m.get('supportedGenerationMethods', [])
    )


def _google_stream_chat(api_key: str, model: str, system: str, user_message: str) -> Iterator[str]:
    with httpx.stream(
        'POST',
        f'https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent',
        params={'key': api_key, 'alt': 'sse'},
        headers={'Content-Type': 'application/json'},
        json={
            'contents': [{'role': 'user', 'parts': [{'text': user_message}]}],
            'systemInstruction': {'parts': [{'text': system}]},
            'generationConfig': {'maxOutputTokens': _MAX_TOKENS},
        },
        timeout=_STREAM_TIMEOUT,
    ) as resp:
        if resp.status_code != 200:
            resp.read()
            raise ProviderError(resp.text)
        for line in resp.iter_lines():
            if not line.startswith('data:'):
                continue
            payload = line[len('data:'):].strip()
            if not payload:
                continue
            chunk = json.loads(payload)
            for candidate in chunk.get('candidates', []):
                for part in candidate.get('content', {}).get('parts', []):
                    if text := part.get('text'):
                        yield text


_LIST_MODELS = {
    'anthropic': _anthropic_list_models,
    'openai': _openai_list_models,
    'google': _google_list_models,
    'mistral': _mistral_list_models,
}

_STREAM_CHAT = {
    'anthropic': _anthropic_stream_chat,
    'openai': _openai_stream_chat,
    'google': _google_stream_chat,
    'mistral': _mistral_stream_chat,
}


def list_models(provider: str, api_key: str) -> list[str]:
    fn = _LIST_MODELS.get(provider)
    if fn is None:
        raise ProviderError(f'Bilinmeyen sağlayıcı: {provider}')
    return fn(api_key)


def stream_chat(provider: str, api_key: str, model: str, system: str, user_message: str) -> Iterator[str]:
    fn = _STREAM_CHAT.get(provider)
    if fn is None:
        raise ProviderError(f'Bilinmeyen sağlayıcı: {provider}')
    yield from fn(api_key, model, system, user_message)
