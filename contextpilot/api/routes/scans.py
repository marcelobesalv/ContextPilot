"""API routes for managing repository scans."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from contextpilot.api.models import FileScore, Scan, get_db
from contextpilot.compressor import compress
from contextpilot.exporter import export_markdown
from contextpilot.scanner import scan_repo
from contextpilot.scorer import Scorer

router = APIRouter()

# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class ScanRequest(BaseModel):
    """Request body for initiating a new scan."""

    repository_path: str = Field(
        ...,
        description="Absolute or relative path to the repository root.",
        examples=["/home/user/my-project"],
    )
    task: str = Field(
        ...,
        min_length=3,
        description="Natural-language description of the current development task.",
        examples=["Add OAuth2 login with Google"],
    )
    token_budget: Optional[int] = Field(
        None,
        gt=0,
        description="Hard token limit for the generated bundle (e.g. 32000).",
    )
    strip_comments: bool = Field(
        False, description="Whether to strip comments from source files before bundling."
    )
    top_n: Optional[int] = Field(
        None,
        gt=0,
        description="Limit output to the top N files by relevance score.",
    )
    offline: bool = Field(
        False,
        description="Use keyword heuristics instead of the Claude API for scoring.",
    )


class ScanSummary(BaseModel):
    """Summary representation of a scan record."""

    id: int
    repository_path: str
    task: str
    scorer_model: Optional[str]
    total_files: int
    included_full: int
    included_summary: int
    dropped: int
    total_tokens: int
    output_path: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class ScanDetail(ScanSummary):
    """Detailed scan record including file scores."""

    files: list["FileSummary"]

    model_config = {"from_attributes": True}


class FileSummary(BaseModel):
    """Summary of a single file score within a scan."""

    id: int
    rel_path: str
    extension: Optional[str]
    token_count: int
    relevance_score: float
    summary: Optional[str]

    model_config = {"from_attributes": True}


ScanDetail.model_rebuild()

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _run_scan(
    db: Session,
    scan_id: int,
    repo_root: Path,
    task: str,
    token_budget: Optional[int],
    strip_comments: bool,
    top_n: Optional[int],
    offline: bool,
) -> None:
    """Background worker that performs scanning, scoring and exporting.

    Args:
        db: Database session.
        scan_id: ID of the :class:`~contextpilot.api.models.Scan` row to update.
        repo_root: Repository root directory.
        task: Task description.
        token_budget: Optional token limit.
        strip_comments: Strip comments flag.
        top_n: Optional file limit.
        offline: Skip AI scoring.
    """
    scan_row = db.query(Scan).filter(Scan.id == scan_id).first()
    if scan_row is None:
        return

    try:
        scan_result = scan_repo(repo_root)
        api_key = None if offline else os.environ.get("ANTHROPIC_API_KEY")
        scorer = Scorer(api_key=api_key)
        files = scan_result.files

        scorer.score_files(task, files)

        if top_n:
            files = files[:top_n]

        compression = compress(files, token_budget=token_budget, strip_comments_flag=strip_comments)

        # Persist file scores
        for f in files:
            db.add(
                FileScore(
                    scan_id=scan_id,
                    rel_path=f.rel_path,
                    extension=f.extension,
                    token_count=f.token_count,
                    relevance_score=f.relevance_score,
                    summary=f.summary,
                )
            )

        # Write bundle
        output_dir = Path(os.path.expanduser("~/.contextpilot/bundles"))
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"scan_{scan_id}.md"
        export_markdown(task, scan_result, compression, output_path)

        scan_row.total_files = scan_result.total_files
        scan_row.included_full = compression.included_full
        scan_row.included_summary = compression.included_summary
        scan_row.dropped = compression.dropped
        scan_row.total_tokens = compression.total_tokens
        scan_row.output_path = str(output_path)
        scan_row.scorer_model = scorer._model if scorer._client else None

        db.commit()

    except Exception as exc:  # noqa: BLE001
        db.rollback()
        # Update scan with error marker
        if scan_row:
            scan_row.scorer_model = f"error: {str(exc)[:200]}"
            db.commit()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post(
    "/",
    response_model=ScanSummary,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a new repository scan",
    description=(
        "Initiates a background scan of the specified repository. "
        "The scan is scored asynchronously — poll ``GET /api/scans/{id}`` "
        "to check progress."
    ),
)
def create_scan(
    body: ScanRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Scan:
    """Accept a scan request and kick off background processing.

    Args:
        body: Scan parameters.
        background_tasks: FastAPI background task runner.
        db: Database session (injected).

    Returns:
        The newly created :class:`~contextpilot.api.models.Scan` row.
    """
    repo_root = Path(body.repository_path).resolve()
    if not repo_root.exists():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Repository path does not exist: {repo_root}",
        )

    scan_row = Scan(
        repository_path=str(repo_root),
        task=body.task,
        scorer_model="pending",
    )
    db.add(scan_row)
    db.commit()
    db.refresh(scan_row)

    background_tasks.add_task(
        _run_scan,
        db,
        scan_row.id,
        repo_root,
        body.task,
        body.token_budget,
        body.strip_comments,
        body.top_n,
        body.offline,
    )

    return scan_row


@router.get(
    "/",
    response_model=list[ScanSummary],
    summary="List all scans",
    description="Returns all scan records ordered by creation time (newest first).",
)
def list_scans(
    limit: int = Query(50, ge=1, le=500, description="Maximum number of records to return."),
    offset: int = Query(0, ge=0, description="Number of records to skip."),
    db: Session = Depends(get_db),
) -> list[Scan]:
    """Return a paginated list of scans.

    Args:
        limit: Page size.
        offset: Pagination offset.
        db: Database session.

    Returns:
        List of :class:`~contextpilot.api.models.Scan` records.
    """
    return (
        db.query(Scan)
        .order_by(Scan.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get(
    "/{scan_id}",
    response_model=ScanDetail,
    summary="Get a scan by ID",
    description="Returns a scan record with all associated file scores.",
)
def get_scan(scan_id: int, db: Session = Depends(get_db)) -> Scan:
    """Return a single scan by ID.

    Args:
        scan_id: Numeric scan identifier.
        db: Database session.

    Returns:
        :class:`~contextpilot.api.models.Scan` with nested file scores.

    Raises:
        HTTPException: 404 if the scan does not exist.
    """
    scan_row = db.query(Scan).filter(Scan.id == scan_id).first()
    if scan_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found")
    return scan_row


@router.delete(
    "/{scan_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a scan",
    description="Permanently deletes a scan and all associated file score records.",
)
def delete_scan(scan_id: int, db: Session = Depends(get_db)) -> None:
    """Delete a scan and its child records.

    Args:
        scan_id: Numeric scan identifier.
        db: Database session.

    Raises:
        HTTPException: 404 if the scan does not exist.
    """
    scan_row = db.query(Scan).filter(Scan.id == scan_id).first()
    if scan_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found")

    db.delete(scan_row)
    db.commit()


@router.get(
    "/{scan_id}/bundle",
    summary="Download context bundle",
    description="Returns the raw Markdown content of the generated context bundle.",
)
def get_bundle(scan_id: int, db: Session = Depends(get_db)) -> dict:
    """Return the raw bundle content for a scan.

    Args:
        scan_id: Numeric scan identifier.
        db: Database session.

    Returns:
        Dict with ``path`` and ``content`` keys.

    Raises:
        HTTPException: 404 if the scan or bundle file does not exist.
    """
    scan_row = db.query(Scan).filter(Scan.id == scan_id).first()
    if scan_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found")

    if not scan_row.output_path or not Path(scan_row.output_path).exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bundle file not yet generated or missing",
        )

    content = Path(scan_row.output_path).read_text(encoding="utf-8")
    return {"path": scan_row.output_path, "content": content}
