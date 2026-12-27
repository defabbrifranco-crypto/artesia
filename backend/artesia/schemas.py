"""Contratti dell'API: i corpi delle richieste in ingresso."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

STRICT = ConfigDict(extra="forbid")


class EntityCreate(BaseModel):
    model_config = STRICT

    kind: str
    data: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] | None = None


class EntityUpdate(BaseModel):
    model_config = STRICT

    data: dict[str, Any]
    tags: list[str] | None = None


class RelationCreate(BaseModel):
    model_config = STRICT

    target_id: int
    type: str
    note: str | None = None
    citation_id: int | None = None


class PersonalUpdate(BaseModel):
    model_config = STRICT

    rating: int | None = Field(default=None, ge=1, le=5)
    favorite: bool = False
    seen_at: date | None = None


class NoteCreate(BaseModel):
    model_config = STRICT

    body: str = Field(min_length=1, max_length=20000)


class TagsUpdate(BaseModel):
    model_config = STRICT

    tags: list[str]


class AssertionCreate(BaseModel):
    model_config = STRICT

    field: str = Field(min_length=1, max_length=64)
    value: str = Field(min_length=1, max_length=20000)
    source_id: int | None = None
    status: str = "documented"
    reliability: str | None = None
    note: str | None = None


class SourceCreate(BaseModel):
    model_config = STRICT

    title: str = Field(min_length=1, max_length=500)
    author: str | None = None
    publisher: str | None = None
    year: int | None = None
    url: str | None = None
    accessed_at: date | None = None
    source_type: str | None = None
    catalog_id: str | None = None
    reliability: str | None = None
    license: str | None = None
    notes: str | None = None


class SourceUpdate(BaseModel):
    model_config = STRICT

    title: str | None = Field(default=None, max_length=500)
    author: str | None = None
    publisher: str | None = None
    year: int | None = None
    url: str | None = None
    accessed_at: date | None = None
    source_type: str | None = None
    catalog_id: str | None = None
    reliability: str | None = None
    license: str | None = None
    notes: str | None = None


class PhotoUpdate(BaseModel):
    model_config = STRICT

    caption: str | None = None
    credit: str | None = None
    license: str | None = None
    is_primary: bool | None = None


class CollectionCreate(BaseModel):
    model_config = STRICT

    name: str = Field(min_length=1, max_length=255)
    description: str | None = None


class CollectionUpdate(BaseModel):
    model_config = STRICT

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None


class ItemCreate(BaseModel):
    model_config = STRICT

    entity_id: int
    note: str | None = None


class ItemNote(BaseModel):
    model_config = STRICT

    note: str | None = None


class VisitCreate(BaseModel):
    model_config = STRICT

    museum_id: int | None = None
    museum_name: str | None = None
    place_id: int | None = None
    city: str | None = None
    visit_date: date
    notes: str | None = None
    items: list[ItemCreate] = Field(default_factory=list)


class VisitUpdate(BaseModel):
    model_config = STRICT

    museum_id: int | None = None
    museum_name: str | None = None
    place_id: int | None = None
    city: str | None = None
    visit_date: date | None = None
    notes: str | None = None


class LoginRequest(BaseModel):
    model_config = STRICT

    password: str


class PasswordChange(BaseModel):
    model_config = STRICT

    current_password: str | None = None
    new_password: str = Field(min_length=1, max_length=256)
