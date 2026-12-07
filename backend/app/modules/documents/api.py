"""Documents API: expiry dates with reminders and an optional attached file (kept locally)."""

from __future__ import annotations

import base64
import binascii
import re
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import clock
from app.api.deps import SessionDep
from app.config import get_settings
from app.modules.documents.models import Document
from app.modules.documents.seed import clear_demo
from app.modules.documents.status import days_left, status

router = APIRouter(prefix="/api/documents", tags=["documents"])

KINDS = ["Documento", "Garantia", "Seguro", "Contrato", "Veículo", "Imóvel", "Saúde", "Outro"]
MAX_FILE_BYTES = 15 * 1024 * 1024
ALLOWED_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".heic": "image/heic",
}


class DocumentIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: str = Field(default="Documento", min_length=1, max_length=30)
    holder: str | None = Field(default=None, max_length=60)
    number_hint: str | None = Field(default=None, max_length=40)
    issued_on: date | None = None
    expires_on: date | None = None
    remind_days: int = Field(default=30, ge=0, le=365)
    location: str | None = Field(default=None, max_length=120)
    notes: str | None = None
    archived: bool = False


class DocumentOut(DocumentIn):
    id: int
    demo: bool
    status: str
    days_left: int | None
    file_name: str | None


def _out(doc: Document) -> DocumentOut:
    today = clock.today()
    return DocumentOut(
        id=doc.id,
        name=doc.name,
        kind=doc.kind,
        holder=doc.holder,
        number_hint=doc.number_hint,
        issued_on=doc.issued_on,
        expires_on=doc.expires_on,
        remind_days=doc.remind_days,
        location=doc.location,
        notes=doc.notes,
        archived=doc.archived,
        demo=doc.demo,
        status=status(doc, today),
        days_left=days_left(doc, today),
        file_name=_display_name(doc.file_name),
    )


def _display_name(stored: str | None) -> str | None:
    return stored.split("-", 1)[1] if stored and "-" in stored else stored


def _get(session: SessionDep, doc_id: int) -> Document:
    doc = session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Documento não encontrado")
    return doc


@router.get("/kinds")
def kinds(session: SessionDep) -> list[str]:
    used = set(session.scalars(select(Document.kind).distinct()))
    return KINDS + sorted(used - set(KINDS))


@router.get("", response_model=list[DocumentOut])
def list_documents(session: SessionDep, archived: bool = False) -> list[DocumentOut]:
    docs = list(session.scalars(select(Document).where(Document.archived.is_(archived))))
    order = {"expired": 0, "expiring": 1, "ok": 2, "none": 3}
    out = [_out(d) for d in docs]
    out.sort(key=lambda d: (order[d.status], d.expires_on or date.max, d.name.lower()))
    return out


@router.post("", response_model=DocumentOut, status_code=201)
def create_document(body: DocumentIn, session: SessionDep) -> DocumentOut:
    clear_demo(session)
    doc = Document(**body.model_dump() | {"name": body.name.strip()})
    session.add(doc)
    session.commit()
    return _out(doc)


@router.put("/{doc_id}", response_model=DocumentOut)
def update_document(doc_id: int, body: DocumentIn, session: SessionDep) -> DocumentOut:
    doc = _get(session, doc_id)
    for key, value in body.model_dump().items():
        setattr(doc, key, value)
    doc.name = doc.name.strip()
    session.commit()
    return _out(doc)


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: int, session: SessionDep) -> Response:
    doc = _get(session, doc_id)
    _remove_file(doc)
    session.delete(doc)
    session.commit()
    return Response(status_code=204)


# -- attachment ---------------------------------------------------------------------------------


def _folder() -> Path:
    folder = Path(get_settings().documents_dir)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _remove_file(doc: Document) -> None:
    if doc.file_name:
        (_folder() / doc.file_name).unlink(missing_ok=True)
        doc.file_name = None


class FileIn(BaseModel):
    file_name: str = Field(min_length=1, max_length=150)
    content_base64: str


@router.put("/{doc_id}/file", response_model=DocumentOut)
def upload_file(doc_id: int, body: FileIn, session: SessionDep) -> DocumentOut:
    doc = _get(session, doc_id)
    try:
        content = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(422, "Arquivo inválido") from exc
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, "Arquivo grande demais (máximo 15 MB)")
    safe = re.sub(r"[^\w.\- ]", "_", Path(body.file_name).name).strip() or "arquivo"
    if Path(safe).suffix.lower() not in ALLOWED_TYPES:
        raise HTTPException(415, "Envie um PDF ou uma imagem (PNG, JPG, WEBP, HEIC)")
    _remove_file(doc)
    stored = f"{doc.id}-{safe}"
    (_folder() / stored).write_bytes(content)
    doc.file_name = stored
    session.commit()
    return _out(doc)


@router.get("/{doc_id}/file")
def download_file(doc_id: int, session: SessionDep) -> FileResponse:
    doc = _get(session, doc_id)
    path = _folder() / doc.file_name if doc.file_name else None
    if path is None or not path.is_file():
        raise HTTPException(404, "Nenhum arquivo anexado")
    media = ALLOWED_TYPES.get(path.suffix.lower())
    return FileResponse(
        path,
        filename=_display_name(doc.file_name),
        media_type=media or "application/octet-stream",
        content_disposition_type="inline" if media else "attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{doc_id}/file", response_model=DocumentOut)
def delete_file(doc_id: int, session: SessionDep) -> DocumentOut:
    doc = _get(session, doc_id)
    _remove_file(doc)
    session.commit()
    return _out(doc)
