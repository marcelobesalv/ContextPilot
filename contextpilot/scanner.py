"""Repository scanner: walks a repo, respects .contextignore, counts tokens."""

from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

# tiktoken is optional; fall back to a simple word-based estimator
try:
    import tiktoken

    _ENCODER = tiktoken.get_encoding("cl100k_base")

    def _count_tokens(text: str) -> int:  # type: ignore[misc]
        return len(_ENCODER.encode(text))

except ImportError:  # pragma: no cover
    def _count_tokens(text: str) -> int:
        """Rough token estimate when tiktoken is unavailable (≈ 4 chars per token)."""
        return max(1, len(text) // 4)


# ---------------------------------------------------------------------------
# Default patterns that are always ignored
# ---------------------------------------------------------------------------
_BUILTIN_IGNORES: list[str] = [
    # Version control
    ".git",
    ".svn",
    ".hg",
    # Python artefacts
    "__pycache__",
    "*.pyc",
    "*.pyo",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "*.egg-info",
    "dist",
    "build",
    ".venv",
    "venv",
    "env",
    # JS / Node
    "node_modules",
    ".next",
    "dist",
    ".nuxt",
    # IDE / editors
    ".idea",
    ".vscode",
    "*.swp",
    # OS
    ".DS_Store",
    "Thumbs.db",
    # Misc large / binary
    "*.lock",
    "*.log",
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.ico",
    "*.svg",
    "*.woff",
    "*.woff2",
    "*.ttf",
    "*.eot",
    "*.mp4",
    "*.mov",
    "*.zip",
    "*.tar",
    "*.gz",
    "*.bz2",
]

# File extensions considered as source code / text
_TEXT_EXTENSIONS: set[str] = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".go",
    ".rs",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".rb",
    ".php",
    ".swift",
    ".kt",
    ".scala",
    ".sh",
    ".bash",
    ".zsh",
    ".fish",
    ".ps1",
    ".r",
    ".R",
    ".sql",
    ".graphql",
    ".gql",
    ".proto",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".json",
    ".jsonc",
    ".xml",
    ".html",
    ".htm",
    ".css",
    ".scss",
    ".sass",
    ".less",
    ".md",
    ".mdx",
    ".rst",
    ".txt",
    ".env.example",
    ".gitignore",
    ".gitattributes",
    "Makefile",
    "Dockerfile",
    ".dockerfile",
    ".tf",
    ".hcl",
    ".lua",
    ".ex",
    ".exs",
    ".clj",
    ".cljs",
    ".dart",
    ".jl",
    ".m",
    ".mm",
}


@dataclass
class FileInfo:
    """Metadata about a single scanned file."""

    path: Path
    """Absolute path to the file."""

    rel_path: str
    """Path relative to the repository root."""

    content: str
    """Raw text content of the file."""

    token_count: int
    """Estimated token count for LLM context budgeting."""

    size_bytes: int
    """File size in bytes."""

    extension: str
    """File extension (e.g. '.py')."""

    relevance_score: float = 0.0
    """Relevance score in [0.0, 1.0] assigned by the scorer."""

    summary: Optional[str] = None
    """Optional one-sentence summary for compressed output."""


@dataclass
class ScanResult:
    """Aggregated result of a repository scan."""

    root: Path
    """Absolute path to the scanned repository root."""

    files: list[FileInfo] = field(default_factory=list)
    """All files discovered during the scan."""

    total_tokens: int = 0
    """Sum of token counts across all files."""

    ignored_count: int = 0
    """Number of files / directories that were skipped."""

    @property
    def total_files(self) -> int:
        """Total number of files included in the scan."""
        return len(self.files)


def _load_contextignore(root: Path) -> list[str]:
    """Load patterns from ``<root>/.contextignore``, stripping comments.

    Args:
        root: Repository root directory.

    Returns:
        List of gitignore-style glob patterns.
    """
    ignore_file = root / ".contextignore"
    if not ignore_file.exists():
        return []

    patterns: list[str] = []
    for line in ignore_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            patterns.append(stripped)
    return patterns


def _is_ignored(path: Path, root: Path, patterns: list[str]) -> bool:
    """Return *True* if *path* should be excluded from the scan.

    Args:
        path: Absolute path to check.
        root: Repository root.
        patterns: Combined list of ignore patterns (builtin + user).

    Returns:
        True when any pattern matches any component of the relative path.
    """
    try:
        rel = str(path.relative_to(root))
    except ValueError:
        return False

    parts = Path(rel).parts
    name = path.name

    for pattern in patterns:
        # Strip trailing slash (directory pattern)
        dir_pattern = pattern.rstrip("/")
        # Match against file name
        if fnmatch.fnmatch(name, dir_pattern):
            return True
        # Match against any path component
        for part in parts:
            if fnmatch.fnmatch(part, dir_pattern):
                return True
        # Match against the full relative path
        if fnmatch.fnmatch(rel, dir_pattern):
            return True
    return False


def _is_text_file(path: Path) -> bool:
    """Return *True* if *path* looks like a text / source file.

    Args:
        path: Path to the file.

    Returns:
        True when the extension is in the allow-list or the name has no
        extension but is a known config file.
    """
    # Exclude minified files even if their extension is in _TEXT_EXTENSIONS
    name = path.name
    if name.endswith(".min.js") or name.endswith(".min.css"):
        return False
    suffix = path.suffix.lower()
    if suffix in _TEXT_EXTENSIONS:
        return True
    # Some files have no extension (Makefile, Dockerfile …)
    if not suffix and path.name in {
        "Makefile",
        "makefile",
        "GNUmakefile",
        "Dockerfile",
        "Procfile",
        "Vagrantfile",
        "Brewfile",
    }:
        return True
    return False


def _read_file_safe(path: Path, max_bytes: int = 5 * 1024 * 1024) -> Optional[str]:
    """Read a file as UTF-8 text, returning *None* on binary / decode errors.

    Args:
        path: Path to the file.
        max_bytes: Maximum number of bytes to read (default 5 MB).

    Returns:
        File contents as a string, or *None* if the file cannot be decoded.
    """
    try:
        size = path.stat().st_size
        if size > max_bytes:
            return None
        raw = path.read_bytes()
        # Quick binary detection: look for null bytes in the first 8 KB
        if b"\x00" in raw[:8192]:
            return None
        return raw.decode("utf-8", errors="strict")
    except (OSError, UnicodeDecodeError):
        return None


def iter_files(root: Path, extra_patterns: Optional[list[str]] = None) -> Iterator[FileInfo]:
    """Yield :class:`FileInfo` objects for every scannable file under *root*.

    Args:
        root: Repository root directory.
        extra_patterns: Additional ignore patterns supplied by the caller.

    Yields:
        FileInfo for each file that passes the ignore filters.
    """
    user_patterns = _load_contextignore(root)
    all_patterns = _BUILTIN_IGNORES + user_patterns + (extra_patterns or [])

    for dirpath, dirnames, filenames in os.walk(root, topdown=True):
        current = Path(dirpath)

        # Prune ignored directories in-place so os.walk skips them entirely
        dirnames[:] = [
            d
            for d in dirnames
            if not _is_ignored(current / d, root, all_patterns)
        ]

        for filename in filenames:
            file_path = current / filename
            if _is_ignored(file_path, root, all_patterns):
                continue
            if not _is_text_file(file_path):
                continue

            content = _read_file_safe(file_path)
            if content is None:
                continue

            token_count = _count_tokens(content)
            size_bytes = file_path.stat().st_size
            rel_path = str(file_path.relative_to(root))

            yield FileInfo(
                path=file_path,
                rel_path=rel_path,
                content=content,
                token_count=token_count,
                size_bytes=size_bytes,
                extension=file_path.suffix.lower(),
            )


def scan_repo(
    root: Path,
    extra_patterns: Optional[list[str]] = None,
    max_tokens: Optional[int] = None,
) -> ScanResult:
    """Walk an entire repository and collect :class:`FileInfo` objects.

    Args:
        root: Repository root directory (must exist).
        extra_patterns: Additional ignore patterns.
        max_tokens: If set, stop collecting files once this budget is reached.

    Returns:
        :class:`ScanResult` with all discovered files and summary statistics.

    Raises:
        FileNotFoundError: If *root* does not exist.
    """
    if not root.exists():
        raise FileNotFoundError(f"Repository root not found: {root}")

    result = ScanResult(root=root)
    accumulated_tokens = 0

    for file_info in iter_files(root, extra_patterns):
        if max_tokens is not None and accumulated_tokens + file_info.token_count > max_tokens:
            result.ignored_count += 1
            continue

        result.files.append(file_info)
        accumulated_tokens += file_info.token_count

    result.total_tokens = accumulated_tokens
    return result
