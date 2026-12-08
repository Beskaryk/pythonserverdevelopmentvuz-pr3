"""Схемы входных данных Pydantic."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

SqliteInt = Annotated[int, Field(ge=-(2**63), le=2**63 - 1)]


class BodyModel(BaseModel):
    """Строгая проверка JSON-тела."""

    model_config = ConfigDict(extra="forbid", strict=True)


class QueryModel(BaseModel):
    """Проверка параметров строки запроса."""

    model_config = ConfigDict(extra="forbid")


class ParticipantCreate(BodyModel):
    timestamp: SqliteInt
    locale: str
    platform: str


class CommandCreate(BodyModel):
    timestamp: SqliteInt
    content: str
    participant: SqliteInt
    state: str = "pending"
    enqueued: SqliteInt | None = None
    video: str | None = None


class ParticipantFilters(QueryModel):
    identifier: SqliteInt | None = None
    timestamp: SqliteInt | None = None
    locale: str | None = None
    platform: str | None = None


class CommandFilters(QueryModel):
    identifier: SqliteInt | None = None
    timestamp: SqliteInt | None = None
    content: str | None = None
    participant: SqliteInt | None = None
    state: str | None = None
    enqueued: SqliteInt | None = None


class OutputFilters(QueryModel):
    identifier: SqliteInt | None = None
    timestamp: SqliteInt | None = None
    result: str | None = None
    state: str | None = None
    exception: str | None = None
    command: SqliteInt | None = None


class IdentifierQuery(QueryModel):
    identifier: SqliteInt
