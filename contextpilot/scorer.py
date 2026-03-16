"""AI-powered relevance scorer using the Claude API with exponential backoff."""

from __future__ import annotations

import json
import logging
import math
import os
import re
import time
from typing import Optional

from contextpilot.scanner import FileInfo

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
_DEFAULT_MODEL = "claude-sonnet-4-20250514"
_MAX_RETRIES = 5
_BASE_DELAY = 1.0  # seconds
_MAX_DELAY = 60.0  # seconds
_CONTENT_PREVIEW_TOKENS = 400  # characters to include in the scoring prompt


def _truncate(text: str, max_chars: int = _CONTENT_PREVIEW_TOKENS * 4) -> str:
    """Return the first *max_chars* characters of *text*, with ellipsis if truncated."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n... [truncated]"


def _build_prompt(task: str, file_info: FileInfo) -> str:
    """Construct the relevance-scoring prompt sent to Claude.

    Args:
        task: Natural-language description of the developer's current task.
        file_info: Metadata and content of the file being scored.

    Returns:
        A prompt string that instructs Claude to return a JSON object with
        a ``score`` (float 0.0–1.0) and a ``reason`` (string).
    """
    preview = _truncate(file_info.content)
    return f"""You are an expert code relevance assistant.

Task the developer is working on:
<task>
{task}
</task>

File to evaluate:
- Path: {file_info.rel_path}
- Extension: {file_info.extension}
- Token count: {file_info.token_count}

File content (may be truncated):
<content>
{preview}
</content>

Rate how relevant this file is to the task on a scale from 0.0 (completely irrelevant) to 1.0 (critically important).

Respond with ONLY valid JSON in this exact format:
{{"score": <float 0.0-1.0>, "reason": "<one sentence explanation>"}}"""


def _heuristic_score(task: str, file_info: FileInfo) -> float:
    """Offline fallback: keyword-based relevance estimate.

    Uses simple token overlap between the task words and the file path +
    content. Returns a float in [0.0, 1.0].

    Args:
        task: Developer's task description.
        file_info: File metadata.

    Returns:
        Heuristic relevance score.
    """
    task_words = set(re.findall(r"\w+", task.lower()))
    if not task_words:
        return 0.5

    path_words = set(re.findall(r"\w+", file_info.rel_path.lower()))
    content_words = set(re.findall(r"\w+", file_info.content[:2000].lower()))
    candidate_words = path_words | content_words

    overlap = task_words & candidate_words
    score = len(overlap) / len(task_words)

    # Boost test files slightly when the task mentions "test"
    if "test" in task_words and file_info.extension in {".py", ".ts", ".js"}:
        if "test" in file_info.rel_path.lower() or "spec" in file_info.rel_path.lower():
            score = min(1.0, score + 0.15)

    return round(min(1.0, score), 4)


class Scorer:
    """Scores files by relevance to a developer task via the Claude API.

    Falls back to a keyword-heuristic when no API key is available or when
    all retries are exhausted.

    Args:
        api_key: Anthropic API key. Reads ``ANTHROPIC_API_KEY`` from the
            environment when not provided.
        model: Claude model identifier.
        max_retries: Number of retry attempts with exponential back-off.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = _DEFAULT_MODEL,
        max_retries: int = _MAX_RETRIES,
    ) -> None:
        self._api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self._model = model
        self._max_retries = max_retries
        self._client: Optional[object] = None

        if self._api_key:
            try:
                import anthropic  # type: ignore[import-untyped]

                self._client = anthropic.Anthropic(api_key=self._api_key)
                logger.debug("Claude API client initialised (model=%s)", model)
            except ImportError:
                logger.warning(
                    "anthropic package not installed; falling back to heuristic scoring. "
                    "Install with: pip install anthropic"
                )
        else:
            logger.info("No ANTHROPIC_API_KEY found; using offline heuristic scorer.")

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def score_file(self, task: str, file_info: FileInfo) -> tuple[float, str]:
        """Score a single file for relevance to *task*.

        Args:
            task: Natural-language description of the developer's task.
            file_info: The file to score.

        Returns:
            A ``(score, reason)`` tuple where *score* ∈ [0.0, 1.0] and
            *reason* is a brief human-readable explanation.
        """
        if self._client is None:
            score = _heuristic_score(task, file_info)
            return score, "Offline heuristic (no API key)"

        return self._score_with_api(task, file_info)

    def score_files(
        self, task: str, files: list[FileInfo], progress_callback=None
    ) -> list[FileInfo]:
        """Score a list of files in-place and return them sorted by score descending.

        Args:
            task: Developer's task description.
            files: Files to score (mutated in-place).
            progress_callback: Optional callable(completed, total) for progress reporting.

        Returns:
            The same list, sorted by ``relevance_score`` descending.
        """
        total = len(files)
        for i, file_info in enumerate(files):
            score, reason = self.score_file(task, file_info)
            file_info.relevance_score = score
            logger.debug("Scored %s → %.2f  (%s)", file_info.rel_path, score, reason)
            if progress_callback:
                progress_callback(i + 1, total)

        files.sort(key=lambda f: f.relevance_score, reverse=True)
        return files

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _score_with_api(self, task: str, file_info: FileInfo) -> tuple[float, str]:
        """Call the Claude API with exponential back-off retry logic.

        Args:
            task: Task description.
            file_info: File to score.

        Returns:
            ``(score, reason)`` tuple.
        """
        prompt = _build_prompt(task, file_info)
        delay = _BASE_DELAY

        for attempt in range(1, self._max_retries + 1):
            try:
                import anthropic  # type: ignore[import-untyped]

                assert self._client is not None
                message = self._client.messages.create(  # type: ignore[union-attr]
                    model=self._model,
                    max_tokens=128,
                    messages=[{"role": "user", "content": prompt}],
                )
                raw = message.content[0].text.strip()
                return self._parse_response(raw, file_info)

            except Exception as exc:  # noqa: BLE001
                is_rate_limit = "rate" in str(exc).lower() or "429" in str(exc)
                is_last = attempt == self._max_retries

                if is_last:
                    logger.warning(
                        "All %d attempts failed for %s (%s); using heuristic fallback.",
                        self._max_retries,
                        file_info.rel_path,
                        exc,
                    )
                    break

                jitter = delay * 0.1
                sleep_time = min(delay + jitter, _MAX_DELAY)
                logger.debug(
                    "Attempt %d/%d failed for %s (%s). Retrying in %.1fs …",
                    attempt,
                    self._max_retries,
                    file_info.rel_path,
                    exc,
                    sleep_time,
                )
                time.sleep(sleep_time)
                delay = min(delay * 2, _MAX_DELAY)

        # Fallback after exhausted retries
        score = _heuristic_score(task, file_info)
        return score, "Heuristic fallback (API error)"

    @staticmethod
    def _parse_response(raw: str, file_info: FileInfo) -> tuple[float, str]:
        """Parse the JSON response from Claude.

        Args:
            raw: Raw text returned by the API.
            file_info: Used only for logging on parse failure.

        Returns:
            ``(score, reason)`` extracted from the JSON, or a default on error.
        """
        # Strip markdown code blocks if present
        cleaned = re.sub(r"```(?:json)?", "", raw).strip()
        try:
            data = json.loads(cleaned)
            score = float(data.get("score", 0.5))
            score = max(0.0, min(1.0, score))
            reason = str(data.get("reason", ""))
            return round(score, 4), reason
        except (json.JSONDecodeError, ValueError, TypeError):
            logger.warning("Could not parse API response for %s: %r", file_info.rel_path, raw)
            return 0.5, "Parse error; defaulted to 0.5"
