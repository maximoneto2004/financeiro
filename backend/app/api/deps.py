"""Shared dependencies and query filters."""

from enum import StrEnum
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db import get_session

SessionDep = Annotated[Session, Depends(get_session)]


class OwnerFilter(StrEnum):
    """PF / PJ / Tudo filter used by every report."""

    ALL = "all"
    PF = "PF"
    PJ = "PJ"
