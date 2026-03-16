"""API routes for querying file scores within a scan."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from contextpilot.api.models import FileScore, Scan, get_db

router = APIRouter()

# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class FileScoreSchema(BaseModel):
    """Public representation of a file score record."""

    id: int
    scan_id: int
    rel_path: str
    extension: Optional[str]
    token_count: int
    relevance_score: float
    summary: Optional[str]

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "/scan/{scan_id}",
    response_model=list[FileScoreSchema],
    summary="List files for a scan",
    description=(
        "Returns all file score records for the given scan, ordered by "
        "relevance score descending. Supports optional filtering by minimum score."
    ),
)
def list_files_for_scan(
    scan_id: int,
    min_score: float = Query(
        0.0, ge=0.0, le=1.0, description="Filter files with score ≥ this value."
    ),
    limit: int = Query(200, ge=1, le=1000, description="Maximum records to return."),
    offset: int = Query(0, ge=0, description="Pagination offset."),
    db: Session = Depends(get_db),
) -> list[FileScore]:
    """Return file score records for a specific scan.

    Args:
        scan_id: Numeric scan identifier.
        min_score: Minimum relevance score filter (inclusive).
        limit: Page size.
        offset: Pagination offset.
        db: Database session.

    Returns:
        List of :class:`~contextpilot.api.models.FileScore` records.

    Raises:
        HTTPException: 404 if the scan does not exist.
    """
    scan_row = db.query(Scan).filter(Scan.id == scan_id).first()
    if scan_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found")

    return (
        db.query(FileScore)
        .filter(FileScore.scan_id == scan_id, FileScore.relevance_score >= min_score)
        .order_by(FileScore.relevance_score.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get(
    "/{file_id}",
    response_model=FileScoreSchema,
    summary="Get a single file score record",
    description="Returns metadata and relevance score for a specific file record.",
)
def get_file(file_id: int, db: Session = Depends(get_db)) -> FileScore:
    """Return a single file score record by its primary key.

    Args:
        file_id: Numeric file score identifier.
        db: Database session.

    Returns:
        :class:`~contextpilot.api.models.FileScore` record.

    Raises:
        HTTPException: 404 if the record does not exist.
    """
    record = db.query(FileScore).filter(FileScore.id == file_id).first()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File record not found")
    return record


@router.patch(
    "/{file_id}/score",
    response_model=FileScoreSchema,
    summary="Override a file's relevance score",
    description=(
        "Allows the user to manually adjust a file's relevance score. "
        "Useful for correcting AI scoring errors before re-exporting the bundle."
    ),
)
def update_file_score(
    file_id: int,
    score: float = Query(..., ge=0.0, le=1.0, description="New relevance score [0.0 – 1.0]."),
    db: Session = Depends(get_db),
) -> FileScore:
    """Manually override the relevance score for a file.

    Args:
        file_id: Numeric file score identifier.
        score: New relevance score in [0.0, 1.0].
        db: Database session.

    Returns:
        Updated :class:`~contextpilot.api.models.FileScore`.

    Raises:
        HTTPException: 404 if the record does not exist.
    """
    record = db.query(FileScore).filter(FileScore.id == file_id).first()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File record not found")

    record.relevance_score = round(score, 4)
    db.commit()
    db.refresh(record)
    return record
