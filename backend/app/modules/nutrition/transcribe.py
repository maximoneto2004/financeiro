"""Speech to text. Local faster-whisper by default; OpenAI's API only if its key is set.

The audio is written to a temporary file only while it is transcribed, then deleted.
"""

from __future__ import annotations

import importlib.util
import logging
import os
import tempfile
import threading
from dataclasses import dataclass
from functools import cache
from typing import Any

import httpx

from app.config import Settings

log = logging.getLogger(__name__)
_lock = threading.Lock()


class TranscribeUnavailable(RuntimeError):
    """No speech-to-text available; the message tells the user how to enable one."""


@dataclass(frozen=True)
class Transcriber:
    name: str  # local | openai
    model: str
    local: bool


def local_available() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def transcriber(settings: Settings) -> Transcriber | None:
    choice = settings.transcribe_provider.strip().lower()
    if choice == "off":
        return None
    has_openai = bool(settings.openai_api_key.get_secret_value())
    if choice == "local" or (choice == "auto" and local_available()):
        return Transcriber("local", settings.whisper_model, local=True)
    if choice == "openai" or (choice == "auto" and has_openai):
        return Transcriber("openai", settings.openai_transcribe_model, local=False)
    return None


HOW_TO = (
    "Para transcrever áudio no seu computador, instale o Whisper local: no terminal, dentro de "
    "backend, rode `.venv/Scripts/pip install -e .[audio]` (Windows) ou "
    "`.venv/bin/pip install -e '.[audio]'`. Na primeira vez ele baixa o modelo (cerca de 500 MB). "
    "Enquanto isso, você pode digitar o que comeu."
)


def transcribe(settings: Settings, audio: bytes, suffix: str = ".webm") -> str:
    chosen = transcriber(settings)
    if chosen is None:
        raise TranscribeUnavailable(HOW_TO)
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(audio)
        if chosen.name == "local":
            return _local(chosen.model, path)
        return _openai(settings, chosen.model, path)
    finally:
        os.unlink(path)  # health data: never keep the recording


@cache
def _model(name: str) -> Any:
    from faster_whisper import WhisperModel

    return WhisperModel(name, device="cpu", compute_type="int8")


def _local(model: str, path: str) -> str:
    if not local_available():
        raise TranscribeUnavailable(HOW_TO)
    with _lock:  # one transcription at a time keeps memory in check
        segments, _info = _model(model).transcribe(path, language="pt", vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()


def _openai(settings: Settings, model: str, path: str) -> str:
    with open(path, "rb") as fh:
        files = {"file": (os.path.basename(path), fh)}
        try:
            response = httpx.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.openai_api_key.get_secret_value()}"},
                data={"model": model, "language": "pt"},
                files=files,
                timeout=120,
            )
        except httpx.HTTPError as exc:
            raise TranscribeUnavailable("Sem conexão com a OpenAI para transcrever") from exc
    if response.status_code >= 400:
        raise TranscribeUnavailable(f"OpenAI respondeu {response.status_code} ao transcrever")
    return str(response.json().get("text", "")).strip()
