"""API routes for managing user settings."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from contextpilot.api.models import Settings, get_db

router = APIRouter()

# ---------------------------------------------------------------------------
# Default settings
# ---------------------------------------------------------------------------

_DEFAULTS: dict[str, str] = {
    "anthropic_api_key": "",
    "default_model": "claude-sonnet-4-20250514",
    "default_token_budget": "32000",
    "default_strip_comments": "false",
    "theme": "system",
}

# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class SettingSchema(BaseModel):
    """Public representation of a settings record."""

    key: str
    value: Optional[str]
    updated_at: datetime

    model_config = {"from_attributes": True}


class SettingUpsert(BaseModel):
    """Request body for creating or updating a setting."""

    value: Optional[str] = Field(
        None,
        description="New value for the setting. Pass null to reset to default.",
    )


class AllSettingsSchema(BaseModel):
    """All settings as a flat key-value map."""

    settings: dict[str, Optional[str]]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_or_default(db: Session, key: str) -> Settings:
    """Return the Settings row for *key*, creating it from defaults if absent.

    Args:
        db: Database session.
        key: Setting key.

    Returns:
        Existing or newly created :class:`~contextpilot.api.models.Settings` row.
    """
    row = db.query(Settings).filter(Settings.key == key).first()
    if row is None:
        default_val = _DEFAULTS.get(key)
        row = Settings(key=key, value=default_val)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "/",
    response_model=AllSettingsSchema,
    summary="Get all settings",
    description=(
        "Returns all stored user settings merged with built-in defaults. "
        "Sensitive fields like ``anthropic_api_key`` have their value masked."
    ),
)
def get_all_settings(db: Session = Depends(get_db)) -> dict:
    """Return all settings, initialising defaults for any missing keys.

    Args:
        db: Database session.

    Returns:
        Dict with a ``settings`` key mapping all known keys to their values.
    """
    result: dict[str, Optional[str]] = {}

    for key in _DEFAULTS:
        row = _get_or_default(db, key)
        # Mask API key — only indicate whether it is set
        if key == "anthropic_api_key" and row.value:
            result[key] = "***" + row.value[-4:]
        else:
            result[key] = row.value

    return {"settings": result}


@router.get(
    "/{key}",
    response_model=SettingSchema,
    summary="Get a specific setting",
    description="Returns the current value of a single setting by its key.",
)
def get_setting(key: str, db: Session = Depends(get_db)) -> Settings:
    """Return a single setting by key.

    Args:
        key: Setting key (e.g. ``'default_model'``).
        db: Database session.

    Returns:
        :class:`~contextpilot.api.models.Settings` record.

    Raises:
        HTTPException: 404 if the key is not recognised.
    """
    if key not in _DEFAULTS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown setting key: {key!r}. Valid keys: {sorted(_DEFAULTS)}",
        )
    return _get_or_default(db, key)


@router.put(
    "/{key}",
    response_model=SettingSchema,
    summary="Upsert a setting",
    description=(
        "Create or update a setting. Pass ``null`` for ``value`` to restore "
        "the built-in default."
    ),
)
def upsert_setting(
    key: str, body: SettingUpsert, db: Session = Depends(get_db)
) -> Settings:
    """Create or update a setting value.

    Args:
        key: Setting key.
        body: New value payload.
        db: Database session.

    Returns:
        Updated :class:`~contextpilot.api.models.Settings` row.

    Raises:
        HTTPException: 422 if the key is not in the known set.
    """
    if key not in _DEFAULTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown setting key: {key!r}. Valid keys: {sorted(_DEFAULTS)}",
        )

    row = db.query(Settings).filter(Settings.key == key).first()
    new_value = body.value if body.value is not None else _DEFAULTS.get(key)

    if row is None:
        row = Settings(key=key, value=new_value)
        db.add(row)
    else:
        row.value = new_value
        row.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(row)
    return row


@router.delete(
    "/{key}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Reset a setting to its default",
    description="Resets a setting to the built-in default value.",
)
def reset_setting(key: str, db: Session = Depends(get_db)) -> None:
    """Reset a setting to its built-in default.

    Args:
        key: Setting key.
        db: Database session.

    Raises:
        HTTPException: 404 if the key is unknown.
    """
    if key not in _DEFAULTS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown setting key: {key!r}",
        )

    row = db.query(Settings).filter(Settings.key == key).first()
    if row is not None:
        row.value = _DEFAULTS[key]
        db.commit()
