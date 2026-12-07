"""One small interface to a language model, for structured (JSON) answers.

Default is a local Ollama server (free, nothing leaves the computer). With ANTHROPIC_API_KEY or
OPENAI_API_KEY in .env, AI_PROVIDER=auto uses that instead. AI_PROVIDER=off disables AI features.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings

log = logging.getLogger(__name__)


class AIUnavailable(RuntimeError):
    """No provider configured or reachable; the message is shown to the user."""


@dataclass(frozen=True)
class Provider:
    name: str  # ollama | anthropic | openai
    model: str
    local: bool


def provider(settings: Settings) -> Provider | None:
    choice = settings.ai_provider.strip().lower()
    if choice == "off":
        return None
    has_anthropic = bool(settings.anthropic_api_key.get_secret_value())
    has_openai = bool(settings.openai_api_key.get_secret_value() and settings.openai_model)
    if choice == "anthropic" or (choice == "auto" and has_anthropic):
        return Provider("anthropic", settings.anthropic_model, local=False)
    if choice == "openai" or (choice == "auto" and has_openai):
        return Provider("openai", settings.openai_model, local=False)
    return Provider("ollama", settings.ollama_model, local=True)


def ollama_available(settings: Settings, client: httpx.Client | None = None) -> bool:
    http = client or httpx.Client(timeout=2)
    try:
        response = http.get(settings.ollama_base_url.rstrip("/") + "/api/tags")
        return response.status_code == 200
    except httpx.HTTPError:
        return False
    finally:
        if client is None:
            http.close()


def complete_json(
    settings: Settings,
    system: str,
    prompt: str,
    schema: dict[str, Any],
    *,
    http: httpx.Client | None = None,
) -> Any:
    """Ask the configured model for JSON matching `schema` and return it parsed."""
    chosen = provider(settings)
    if chosen is None:
        raise AIUnavailable("IA desligada (AI_PROVIDER=off no .env)")
    if chosen.name == "anthropic":
        return _anthropic(settings, chosen.model, system, prompt, schema)
    own = http is None
    client = http or httpx.Client(timeout=180)
    try:
        if chosen.name == "openai":
            return _openai(settings, client, chosen.model, system, prompt, schema)
        return _ollama(settings, client, chosen.model, system, prompt, schema)
    finally:
        if own:
            client.close()


def _ollama(
    settings: Settings,
    client: httpx.Client,
    model: str,
    system: str,
    prompt: str,
    schema: dict[str, Any],
) -> Any:
    url = settings.ollama_base_url.rstrip("/") + "/api/chat"
    body = {
        "model": model,
        "stream": False,
        "format": schema,
        "options": {"temperature": 0},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    try:
        response = client.post(url, json=body)
    except httpx.HTTPError as exc:
        raise AIUnavailable(
            "Ollama não respondeu. Instale em https://ollama.com, rode "
            f"`ollama pull {model}` e deixe o Ollama aberto."
        ) from exc
    if response.status_code == 404:
        raise AIUnavailable(f"Modelo {model} não encontrado no Ollama: rode `ollama pull {model}`")
    if response.status_code >= 400:
        raise AIUnavailable(f"Ollama respondeu {response.status_code}")
    return json.loads(response.json()["message"]["content"])


def _openai(
    settings: Settings,
    client: httpx.Client,
    model: str,
    system: str,
    prompt: str,
    schema: dict[str, Any],
) -> Any:
    response = client.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.openai_api_key.get_secret_value()}"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": schema, "strict": True},
            },
        },
    )
    if response.status_code >= 400:
        raise AIUnavailable(f"OpenAI respondeu {response.status_code}")
    return json.loads(response.json()["choices"][0]["message"]["content"])


def _anthropic(
    settings: Settings, model: str, system: str, prompt: str, schema: dict[str, Any]
) -> Any:
    import anthropic

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())
    try:
        response = client.beta.messages.create(
            model=model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # retry a safety refusal on another model, server-side
        )
    except anthropic.AuthenticationError as exc:
        raise AIUnavailable("Chave da Anthropic inválida (ANTHROPIC_API_KEY)") from exc
    except anthropic.RateLimitError as exc:
        raise AIUnavailable("Limite de uso da Anthropic atingido; tente mais tarde") from exc
    except anthropic.APIStatusError as exc:
        raise AIUnavailable(f"Anthropic respondeu {exc.status_code}") from exc
    except anthropic.APIConnectionError as exc:
        raise AIUnavailable("Sem conexão com a Anthropic") from exc
    if response.stop_reason == "refusal":
        raise AIUnavailable("O modelo recusou este pedido")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)
