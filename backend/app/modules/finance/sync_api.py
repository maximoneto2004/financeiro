"""Sync status and manual "Sincronizar agora"."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import SessionDep
from app.config import get_settings
from app.modules.finance.models import PluggyItemState, SyncRun, SyncStatus
from app.modules.finance.scheduler import next_run_at
from app.modules.finance.sync import SyncBusyError, last_success, make_client, run_sync

router = APIRouter(prefix="/api/finance/sync", tags=["finance"])

EXPIRY_WARNING = timedelta(days=30)


class SyncRunOut(BaseModel):
    id: int
    started_at: datetime
    finished_at: datetime | None
    status: SyncStatus
    items_synced: int
    new_transactions: int
    error: str | None


class ItemOut(BaseModel):
    item_id: str
    connector_name: str | None
    status: str | None
    execution_status: str | None
    error_code: str | None
    consent_expires_at: datetime | None
    last_updated_at: datetime | None
    checked_at: datetime
    last_synced_at: datetime | None
    last_error: str | None
    expired: bool
    expires_soon: bool


class SyncStatusOut(BaseModel):
    configured: bool
    item_count: int
    scheduler_enabled: bool
    sync_hour: int
    next_run_at: datetime | None
    last_success_at: datetime | None
    running: bool
    runs: list[SyncRunOut]
    items: list[ItemOut]


class SyncResultOut(BaseModel):
    run_id: int | None
    status: SyncStatus
    message: str


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _item_out(state: PluggyItemState) -> ItemOut:
    now = datetime.now(UTC)
    expires = _aware(state.consent_expires_at)
    expired = state.error_code in {"USER_AUTHORIZATION_EXPIRED", "USER_AUTHORIZATION_REVOKED"} or (
        expires is not None and expires <= now
    )
    return ItemOut(
        item_id=state.item_id,
        connector_name=state.connector_name,
        status=state.status,
        execution_status=state.execution_status,
        error_code=state.error_code,
        consent_expires_at=expires,
        last_updated_at=_aware(state.last_updated_at),
        checked_at=_aware(state.checked_at) or now,
        last_synced_at=_aware(state.last_synced_at),
        last_error=state.last_error,
        expired=expired,
        expires_soon=not expired and expires is not None and expires - now <= EXPIRY_WARNING,
    )


@router.get("/status", response_model=SyncStatusOut)
def sync_status(session: SessionDep) -> SyncStatusOut:
    settings = get_settings()
    configured_ids = settings.pluggy_item_id_list
    runs = session.scalars(
        select(SyncRun)
        .where(SyncRun.status != SyncStatus.SKIPPED)  # older versions recorded no-op runs
        .order_by(SyncRun.started_at.desc())
        .limit(10)
    ).all()
    states = session.scalars(
        select(PluggyItemState).where(PluggyItemState.item_id.in_(configured_ids))
    ).all()
    previous = last_success(session)
    return SyncStatusOut(
        configured=settings.pluggy_configured,
        item_count=len(configured_ids),
        scheduler_enabled=settings.scheduler_enabled,
        sync_hour=settings.sync_hour,
        next_run_at=next_run_at(),
        last_success_at=_aware(previous.started_at) if previous else None,
        running=any(r.status == SyncStatus.RUNNING for r in runs[:1]),
        runs=[SyncRunOut.model_validate(r, from_attributes=True) for r in runs],
        items=[_item_out(s) for s in states],
    )


@router.post("", response_model=SyncResultOut)
def sync_now(session: SessionDep) -> SyncResultOut:
    settings = get_settings()
    if not settings.pluggy_configured:
        raise HTTPException(
            400, "Pluggy não configurada: preencha PLUGGY_CLIENT_ID, SECRET e ITEM_IDS no .env"
        )
    client = make_client(settings)
    try:
        result = run_sync(session, client, settings)
    except SyncBusyError as exc:
        raise HTTPException(409, "Já existe uma sincronização em andamento") from exc
    finally:
        client.close()
    return SyncResultOut(run_id=result.run_id, status=result.status, message=result.message)
