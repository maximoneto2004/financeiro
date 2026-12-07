"""Google OAuth (installed-app flow with a loopback redirect) and Calendar API v3 over httpx.

Docs: https://developers.google.com/identity/protocols/oauth2/native-app and
https://developers.google.com/calendar/api/v3/reference. Only the read-only calendar scope.
Tokens stay in the local database (app_meta), never in logs.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.config import Settings
from app.core_models import AppMeta

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3"
SCOPES = "https://www.googleapis.com/auth/calendar.readonly"
TOKEN_KEY = "agenda_google_token"
PENDING_KEY = "agenda_oauth_pending"


class GoogleError(RuntimeError):
    pass


class AuthExpired(GoogleError):
    """The refresh token was revoked or expired: the user has to connect again."""


def redirect_uri(settings: Settings) -> str:
    return settings.api_base_url.rstrip("/") + "/api/agenda/oauth/callback"


def _meta(session: Session, key: str) -> dict[str, Any] | None:
    row = session.get(AppMeta, key)
    return json.loads(row.value) if row else None


def _save(session: Session, key: str, data: dict[str, Any] | None) -> None:
    row = session.get(AppMeta, key)
    if data is None:
        if row is not None:
            session.delete(row)
            session.flush()
        return
    if row is None:
        session.add(AppMeta(key=key, value=json.dumps(data)))
    else:
        row.value = json.dumps(data)
    session.flush()


def auth_url(session: Session, settings: Settings) -> str:
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    _save(session, PENDING_KEY, {"state": state, "verifier": verifier, "at": time.time()})
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": redirect_uri(settings),
        "response_type": "code",
        "scope": SCOPES,
        "access_type": "offline",
        "prompt": "consent",  # always return a refresh token
        "state": state,
        "code_challenge": challenge.decode(),
        "code_challenge_method": "S256",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def finish_auth(
    session: Session, settings: Settings, code: str, state: str, http: httpx.Client | None = None
) -> None:
    pending = _meta(session, PENDING_KEY)
    if not pending or not secrets.compare_digest(pending["state"], state):
        raise GoogleError("Pedido de conexão inválido ou expirado; tente conectar de novo")
    if time.time() - pending["at"] > 900:
        raise GoogleError("O pedido de conexão expirou; tente de novo")
    data = _token_request(
        settings,
        {
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri(settings),
            "code_verifier": pending["verifier"],
        },
        http,
    )
    if "refresh_token" not in data:
        raise GoogleError("O Google não devolveu um token de acesso contínuo; tente de novo")
    _save(session, PENDING_KEY, None)
    _store(session, data, data["refresh_token"])


def _store(session: Session, data: dict[str, Any], refresh_token: str) -> None:
    _save(
        session,
        TOKEN_KEY,
        {
            "refresh_token": refresh_token,
            "access_token": data["access_token"],
            "expires_at": time.time() + int(data.get("expires_in", 3600)) - 60,
        },
    )


def _token_request(
    settings: Settings, body: dict[str, str], http: httpx.Client | None
) -> dict[str, Any]:
    payload = {
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret.get_secret_value(),
        **body,
    }
    try:
        if http is None:
            response = httpx.post(TOKEN_URL, data=payload, timeout=30)
        else:
            response = http.post(TOKEN_URL, data=payload)
    except httpx.HTTPError as exc:
        raise GoogleError("Sem conexão com o Google") from exc
    if response.status_code in (400, 401):
        error = response.json().get("error", "") if response.content else ""
        if error == "invalid_grant":
            raise AuthExpired("A autorização do Google expirou ou foi revogada; conecte de novo")
        raise GoogleError(f"O Google recusou o pedido ({error or response.status_code})")
    if response.status_code >= 400:
        raise GoogleError(f"O Google respondeu {response.status_code}")
    result: dict[str, Any] = response.json()
    return result


def connected(session: Session) -> bool:
    return _meta(session, TOKEN_KEY) is not None


def disconnect(session: Session) -> None:
    _save(session, TOKEN_KEY, None)


class CalendarClient:
    def __init__(self, session: Session, settings: Settings, http: httpx.Client | None = None):
        self.session = session
        self.settings = settings
        self.http = http or httpx.Client(timeout=30)
        self._own_http = http is None

    def close(self) -> None:
        if self._own_http:
            self.http.close()

    def _access_token(self) -> str:
        token = _meta(self.session, TOKEN_KEY)
        if token is None:
            raise AuthExpired("Agenda não conectada")
        if time.time() < token["expires_at"]:
            return str(token["access_token"])
        try:
            data = _token_request(
                self.settings,
                {"grant_type": "refresh_token", "refresh_token": token["refresh_token"]},
                self.http,
            )
        except AuthExpired:
            disconnect(self.session)
            self.session.commit()
            raise
        _store(self.session, data, data.get("refresh_token", token["refresh_token"]))
        self.session.commit()
        return str(data["access_token"])

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self._access_token()}"}
        try:
            response = self.http.get(f"{API}{path}", params=params, headers=headers)
        except httpx.HTTPError as exc:
            raise GoogleError("Sem conexão com o Google Agenda") from exc
        if response.status_code == 401:
            raise AuthExpired("O Google recusou o acesso; conecte a agenda de novo")
        if response.status_code >= 400:
            raise GoogleError(f"Google Agenda respondeu {response.status_code}")
        result: dict[str, Any] = response.json()
        return result

    def _paged(self, path: str, params: dict[str, Any]) -> Iterator[dict[str, Any]]:
        token: str | None = None
        while True:
            page = self._get(path, {**params, **({"pageToken": token} if token else {})})
            yield from page.get("items", [])
            token = page.get("nextPageToken")
            if not token:
                return

    def calendars(self) -> Iterator[dict[str, Any]]:
        return self._paged("/users/me/calendarList", {"maxResults": 250})

    def events(self, calendar_id: str, time_min: str, time_max: str) -> Iterator[dict[str, Any]]:
        from urllib.parse import quote

        return self._paged(
            f"/calendars/{quote(calendar_id, safe='')}/events",
            {
                "timeMin": time_min,
                "timeMax": time_max,
                "singleEvents": "true",  # expand recurring events
                "orderBy": "startTime",
                "maxResults": 250,
            },
        )
