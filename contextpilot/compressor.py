"""Context compressor: strips noise, summarises low-relevance files, enforces token budgets."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

from contextpilot.scanner import FileInfo, _count_tokens

logger = logging.getLogger(__name__)

# Score below which a file is eligible for summarisation instead of full inclusion
_SUMMARY_THRESHOLD = 0.35

# Score below which a file is dropped entirely (when budget is tight)
_DROP_THRESHOLD = 0.15

# ---------------------------------------------------------------------------
# Comment strippers (per language family)
# ---------------------------------------------------------------------------

# Patterns: (compiled_regex, replacement)
_INLINE_COMMENT_PATTERNS: dict[str, re.Pattern[str]] = {
    "hash": re.compile(r"(?m)^\s*#.*$"),  # Python, Ruby, Shell, YAML
    "slashslash": re.compile(r"(?m)^\s*//.*$"),  # JS, TS, Go, Java, C#, Rust, Swift
    "slashstar": re.compile(r"/\*.*?\*/", re.DOTALL),  # C-style block comments
    "html": re.compile(r"<!--.*?-->", re.DOTALL),  # HTML/XML/SVG comments
    "dash_dash": re.compile(r"(?m)--.*$"),  # SQL line comments
}

# Map extension → set of applicable patterns
_EXT_TO_PATTERNS: dict[str, list[str]] = {
    ".py": ["hash"],
    ".rb": ["hash"],
    ".sh": ["hash"],
    ".bash": ["hash"],
    ".zsh": ["hash"],
    ".yml": ["hash"],
    ".yaml": ["hash"],
    ".toml": ["hash"],
    ".js": ["slashslash", "slashstar"],
    ".jsx": ["slashslash", "slashstar"],
    ".ts": ["slashslash", "slashstar"],
    ".tsx": ["slashslash", "slashstar"],
    ".java": ["slashslash", "slashstar"],
    ".cs": ["slashslash", "slashstar"],
    ".go": ["slashslash", "slashstar"],
    ".rs": ["slashslash", "slashstar"],
    ".swift": ["slashslash", "slashstar"],
    ".kt": ["slashslash", "slashstar"],
    ".c": ["slashslash", "slashstar"],
    ".cpp": ["slashslash", "slashstar"],
    ".h": ["slashslash", "slashstar"],
    ".hpp": ["slashslash", "slashstar"],
    ".php": ["slashslash", "slashstar", "hash"],
    ".html": ["html"],
    ".htm": ["html"],
    ".xml": ["html"],
    ".sql": ["dash_dash", "slashstar"],
}

# Blank-line collapse pattern
_MULTI_BLANK = re.compile(r"\n{3,}")


def strip_comments(content: str, extension: str) -> str:
    """Remove comments from *content* based on the file's *extension*.

    Preserves shebang lines (``#!``) and string literals are NOT parsed,
    so this is a best-effort heuristic rather than a full AST transform.

    Args:
        content: Raw file content.
        extension: File extension (e.g. ``'.py'``).

    Returns:
        Content with comments removed and excess blank lines collapsed.
    """
    pattern_keys = _EXT_TO_PATTERNS.get(extension.lower(), [])
    result = content

    for key in pattern_keys:
        pattern = _INLINE_COMMENT_PATTERNS[key]
        result = pattern.sub("", result)

    # Collapse 3+ consecutive blank lines → 2
    result = _MULTI_BLANK.sub("\n\n", result)
    return result.strip()


def _make_summary(file_info: FileInfo) -> str:
    """Generate a compact placeholder for a low-relevance file.

    Args:
        file_info: File to summarise.

    Returns:
        A short markdown snippet describing the file's path, size and score.
    """
    if file_info.summary:
        return f"[Summary] {file_info.rel_path}: {file_info.summary}"

    first_non_empty = next(
        (line.strip() for line in file_info.content.splitlines() if line.strip()),
        "",
    )
    snippet = first_non_empty[:120] + ("…" if len(first_non_empty) > 120 else "")
    return (
        f"[Low relevance – {file_info.rel_path}]  "
        f"score={file_info.relevance_score:.2f}  "
        f"tokens≈{file_info.token_count}  "
        f'first-line: "{snippet}"'
    )


@dataclass
class CompressionResult:
    """Output of a compression pass."""

    sections: list[tuple[str, str]]
    """List of (rel_path, content_or_summary) pairs in priority order."""

    total_tokens: int
    """Estimated token count of the compressed output."""

    included_full: int
    """Number of files included with full content."""

    included_summary: int
    """Number of files included as summaries."""

    dropped: int
    """Number of files dropped entirely."""


def compress(
    files: list[FileInfo],
    token_budget: Optional[int] = None,
    strip_comments_flag: bool = False,
    summary_threshold: float = _SUMMARY_THRESHOLD,
    drop_threshold: float = _DROP_THRESHOLD,
) -> CompressionResult:
    """Compress a sorted list of scored files to fit within a token budget.

    The algorithm works in three passes:

    1. **Strip comments** (optional) – reduces token counts before budgeting.
    2. **Categorise** – files are labelled *full*, *summary*, or *drop* based
       on their relevance score and the remaining token budget.
    3. **Budget enforcement** – if a token budget is provided, drop or
       summarise files from the bottom of the ranked list until the budget is
       met.

    Args:
        files: Files sorted by relevance_score descending (highest first).
        token_budget: Maximum total tokens allowed in the output, or *None*
            for no limit.
        strip_comments_flag: When *True*, strip comments from every file
            before token counting.
        summary_threshold: Files with ``relevance_score < summary_threshold``
            are included as one-line summaries rather than full content.
        drop_threshold: Files with ``relevance_score < drop_threshold`` are
            omitted entirely.

    Returns:
        :class:`CompressionResult` with all sections and statistics.
    """
    sections: list[tuple[str, str]] = []
    total_tokens = 0
    included_full = 0
    included_summary = 0
    dropped = 0

    for file_info in files:
        content = file_info.content

        if strip_comments_flag:
            content = strip_comments(content, file_info.extension)

        token_count = _count_tokens(content)

        # --- Score-based categorisation ---
        if file_info.relevance_score < drop_threshold:
            dropped += 1
            logger.debug("Dropped (low score): %s", file_info.rel_path)
            continue

        use_summary = file_info.relevance_score < summary_threshold

        # --- Budget enforcement ---
        if token_budget is not None:
            remaining = token_budget - total_tokens
            if remaining <= 0:
                dropped += 1
                continue

            if not use_summary and token_count > remaining:
                # Try summary first
                summary_text = _make_summary(file_info)
                summary_tokens = _count_tokens(summary_text)
                if summary_tokens <= remaining:
                    sections.append((file_info.rel_path, summary_text))
                    total_tokens += summary_tokens
                    included_summary += 1
                else:
                    dropped += 1
                logger.debug(
                    "Budget: switched %s to summary (need %d, have %d)",
                    file_info.rel_path,
                    token_count,
                    remaining,
                )
                continue

        if use_summary:
            text = _make_summary(file_info)
            sections.append((file_info.rel_path, text))
            total_tokens += _count_tokens(text)
            included_summary += 1
        else:
            sections.append((file_info.rel_path, content))
            total_tokens += token_count
            included_full += 1

    return CompressionResult(
        sections=sections,
        total_tokens=total_tokens,
        included_full=included_full,
        included_summary=included_summary,
        dropped=dropped,
    )
