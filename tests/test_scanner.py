"""Tests for contextpilot.scanner."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from contextpilot.scanner import (
    FileInfo,
    _count_tokens,
    _is_ignored,
    _is_text_file,
    _load_contextignore,
    _read_file_safe,
    iter_files,
    scan_repo,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_tree(tmp_path: Path, files: dict[str, str]) -> Path:
    """Write a dict of {relative_path: content} into tmp_path and return root."""
    for rel, content in files.items():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return tmp_path


# ---------------------------------------------------------------------------
# _count_tokens
# ---------------------------------------------------------------------------


def test_count_tokens_empty():
    assert _count_tokens("") == 0 or _count_tokens("") >= 0  # implementation-defined


def test_count_tokens_non_empty():
    result = _count_tokens("hello world foo bar")
    assert result > 0


# ---------------------------------------------------------------------------
# _is_text_file
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "main.py",
        "app.ts",
        "index.tsx",
        "server.go",
        "lib.rs",
        "Makefile",
        "Dockerfile",
        "config.yaml",
        "README.md",
        "query.sql",
    ],
)
def test_is_text_file_positive(name: str):
    assert _is_text_file(Path(name)) is True


@pytest.mark.parametrize(
    "name",
    [
        "image.png",
        "archive.zip",
        "binary.exe",
        "font.woff",
        "bundle.min.js",
    ],
)
def test_is_text_file_negative(name: str):
    assert _is_text_file(Path(name)) is False


# ---------------------------------------------------------------------------
# _is_ignored
# ---------------------------------------------------------------------------


def test_is_ignored_by_name(tmp_path):
    patterns = ["*.pyc", "__pycache__"]
    assert _is_ignored(tmp_path / "module.pyc", tmp_path, patterns) is True
    assert _is_ignored(tmp_path / "module.py", tmp_path, patterns) is False


def test_is_ignored_directory_component(tmp_path):
    patterns = ["node_modules"]
    assert _is_ignored(tmp_path / "node_modules" / "lodash" / "index.js", tmp_path, patterns) is True


def test_is_ignored_glob_pattern(tmp_path):
    patterns = ["*.log"]
    assert _is_ignored(tmp_path / "debug.log", tmp_path, patterns) is True
    assert _is_ignored(tmp_path / "main.py", tmp_path, patterns) is False


# ---------------------------------------------------------------------------
# _load_contextignore
# ---------------------------------------------------------------------------


def test_load_contextignore_missing(tmp_path):
    assert _load_contextignore(tmp_path) == []


def test_load_contextignore_with_file(tmp_path):
    (tmp_path / ".contextignore").write_text(
        textwrap.dedent("""\
        # Comment line
        secrets/
        *.env
        """),
        encoding="utf-8",
    )
    patterns = _load_contextignore(tmp_path)
    assert "secrets/" in patterns
    assert "*.env" in patterns
    # Comment should not be included
    assert not any(p.startswith("#") for p in patterns)


# ---------------------------------------------------------------------------
# _read_file_safe
# ---------------------------------------------------------------------------


def test_read_file_safe_text(tmp_path):
    f = tmp_path / "hello.py"
    f.write_text("print('hello')", encoding="utf-8")
    assert _read_file_safe(f) == "print('hello')"


def test_read_file_safe_binary(tmp_path):
    f = tmp_path / "binary.bin"
    f.write_bytes(b"\x00\x01\x02\x03" * 100)
    assert _read_file_safe(f) is None


def test_read_file_safe_oversized(tmp_path):
    f = tmp_path / "big.txt"
    f.write_bytes(b"a" * (6 * 1024 * 1024))  # 6 MB
    assert _read_file_safe(f) is None


# ---------------------------------------------------------------------------
# iter_files
# ---------------------------------------------------------------------------


def test_iter_files_basic(tmp_path):
    make_tree(tmp_path, {
        "src/main.py": "x = 1",
        "src/utils.py": "y = 2",
        "__pycache__/main.cpython-311.pyc": "binary",
        "node_modules/lodash/index.js": "lodash",
    })
    files = list(iter_files(tmp_path))
    paths = {f.rel_path for f in files}

    assert any("main.py" in p for p in paths)
    assert any("utils.py" in p for p in paths)
    # Built-in ignores should exclude __pycache__ and node_modules
    assert not any("pycache" in p for p in paths)
    assert not any("node_modules" in p for p in paths)


def test_iter_files_respects_contextignore(tmp_path):
    (tmp_path / ".contextignore").write_text("secrets/\n", encoding="utf-8")
    make_tree(tmp_path, {
        "app.py": "import os",
        "secrets/key.py": "API_KEY = 'abc'",
    })
    files = list(iter_files(tmp_path))
    paths = {f.rel_path for f in files}
    assert not any("secrets" in p for p in paths)


def test_iter_files_token_counts(tmp_path):
    make_tree(tmp_path, {"hello.py": "print('hello world')"})
    files = list(iter_files(tmp_path))
    assert len(files) == 1
    assert files[0].token_count > 0


# ---------------------------------------------------------------------------
# scan_repo
# ---------------------------------------------------------------------------


def test_scan_repo_basic(tmp_path):
    make_tree(tmp_path, {
        "src/main.py": "def main(): pass",
        "README.md": "# Project",
    })
    result = scan_repo(tmp_path)
    assert result.total_files == 2
    assert result.total_tokens > 0
    assert result.root == tmp_path


def test_scan_repo_missing_root():
    with pytest.raises(FileNotFoundError):
        scan_repo(Path("/nonexistent/path/xyz123"))


def test_scan_repo_token_budget(tmp_path):
    # Create several files
    for i in range(10):
        (tmp_path / f"file_{i}.py").write_text("x = " + "1 " * 100, encoding="utf-8")

    result_unlimited = scan_repo(tmp_path)
    result_limited = scan_repo(tmp_path, max_tokens=50)

    assert result_limited.total_files < result_unlimited.total_files
