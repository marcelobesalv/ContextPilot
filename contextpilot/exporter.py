"""Context bundle exporter: generates context.md and other output formats."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from contextpilot.compressor import CompressionResult
from contextpilot.scanner import ScanResult


_FENCE_LANG: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".c": "c",
    ".cpp": "cpp",
    ".h": "c",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".json": "json",
    ".sql": "sql",
    ".html": "html",
    ".css": "css",
    ".scss": "scss",
    ".md": "markdown",
    ".mdx": "markdown",
    ".graphql": "graphql",
    ".tf": "hcl",
}


def _fence_lang(rel_path: str) -> str:
    """Determine the markdown fence language identifier for a path.

    Args:
        rel_path: Relative path of the file (e.g. ``'src/main.py'``).

    Returns:
        Language tag string for the fenced code block.
    """
    ext = Path(rel_path).suffix.lower()
    return _FENCE_LANG.get(ext, "")


def build_header(
    task: str,
    scan: ScanResult,
    compression: CompressionResult,
    model: Optional[str] = None,
) -> str:
    """Build the YAML front-matter / markdown header for a context bundle.

    Args:
        task: Developer's task description.
        scan: Original scan result (for repo path and totals).
        compression: Compression result (for statistics).
        model: Claude model used for scoring (optional).

    Returns:
        Formatted markdown header string.
    """
    now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    model_line = f"scorer_model: {model}" if model else "scorer_model: heuristic"

    return f"""---
generated_at: {now}
repository: {scan.root.name}
task: "{task}"
{model_line}
total_files_scanned: {scan.total_files}
files_included_full: {compression.included_full}
files_included_summary: {compression.included_summary}
files_dropped: {compression.dropped}
estimated_tokens: {compression.total_tokens}
---

# ContextPilot Bundle

**Task:** {task}

**Generated:** {now}

**Stats:** {compression.included_full} full files · {compression.included_summary} summaries · {compression.dropped} dropped · ~{compression.total_tokens:,} tokens

---

"""


def export_markdown(
    task: str,
    scan: ScanResult,
    compression: CompressionResult,
    output_path: Path,
    model: Optional[str] = None,
) -> None:
    """Write the context bundle as a Markdown file.

    Each file section is wrapped in a fenced code block with the appropriate
    language tag. Low-relevance summaries are shown as blockquotes.

    Args:
        task: Developer's task description.
        scan: Original scan result.
        compression: Compression result with sections.
        output_path: Destination ``.md`` file path.
        model: Scorer model name for the header.
    """
    header = build_header(task, scan, compression, model)
    parts = [header]

    for rel_path, content in compression.sections:
        lang = _fence_lang(rel_path)
        is_summary = content.startswith("[Low relevance") or content.startswith("[Summary]")

        parts.append(f"## `{rel_path}`\n")

        if is_summary:
            parts.append(f"> {content}\n\n")
        else:
            fence = f"```{lang}" if lang else "```"
            parts.append(f"{fence}\n{content}\n```\n\n")

    output_path.write_text("".join(parts), encoding="utf-8")


def export_json(
    task: str,
    scan: ScanResult,
    compression: CompressionResult,
    output_path: Path,
    model: Optional[str] = None,
) -> None:
    """Write the context bundle as a JSON file for programmatic consumption.

    Args:
        task: Developer's task description.
        scan: Original scan result.
        compression: Compression result.
        output_path: Destination ``.json`` file path.
        model: Scorer model name.
    """
    now = datetime.now(tz=timezone.utc).isoformat()
    payload = {
        "generated_at": now,
        "repository": str(scan.root),
        "task": task,
        "scorer_model": model or "heuristic",
        "stats": {
            "total_files_scanned": scan.total_files,
            "files_included_full": compression.included_full,
            "files_included_summary": compression.included_summary,
            "files_dropped": compression.dropped,
            "estimated_tokens": compression.total_tokens,
        },
        "sections": [
            {"path": path, "content": content}
            for path, content in compression.sections
        ],
    }
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
