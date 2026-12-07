"""Send a PDF to the user's own WhatsApp through a UAZAPI instance they configured.

UAZAPI: POST {base}/send/media with header `token: <instance token>` and a JSON body
{number, type: "document", file: <base64 data URI>, docName, text}. Checked against the public
docs on 2026-12-07; confirm with your instance if the provider changes the API.
"""

from __future__ import annotations

import base64
import re

import httpx

from app.config import Settings


class WhatsAppError(RuntimeError):
    pass


def normalize_number(number: str) -> str:
    """Digits only, with country code (55 for Brazil is added to 10-11 digit numbers)."""
    digits = re.sub(r"\D", "", number)
    if len(digits) in (10, 11):
        digits = "55" + digits
    return digits


def send_document(
    settings: Settings,
    content: bytes,
    filename: str,
    caption: str,
    client: httpx.Client | None = None,
) -> str | None:
    """Send the file; returns the provider's message id when it gives one."""
    if not settings.whatsapp_configured:
        raise WhatsAppError("WhatsApp não configurado: preencha UAZAPI_* no .env")
    payload = {
        "number": normalize_number(settings.whatsapp_report_number),
        "type": "document",
        "file": "data:application/pdf;base64," + base64.b64encode(content).decode(),
        "docName": filename,
        "mimetype": "application/pdf",
        "text": caption,
    }
    url = settings.uazapi_base_url.rstrip("/") + "/send/media"
    headers = {"token": settings.uazapi_token.get_secret_value(), "Accept": "application/json"}
    own = client is None
    http = client or httpx.Client(timeout=60)
    try:
        response = http.post(url, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        raise WhatsAppError(f"Falha de conexão com a UAZAPI: {type(exc).__name__}") from exc
    finally:
        if own:
            http.close()
    if response.status_code >= 400:
        detail = response.text[:200].replace(settings.uazapi_token.get_secret_value(), "***")
        raise WhatsAppError(f"UAZAPI respondeu {response.status_code}: {detail}")
    try:
        data = response.json()
    except ValueError:
        return None
    message_id = data.get("messageid") or data.get("id") if isinstance(data, dict) else None
    return str(message_id) if message_id else None
