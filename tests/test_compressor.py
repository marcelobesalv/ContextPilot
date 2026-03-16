"""Tests for contextpilot.compressor."""

from __future__ import annotations

from pathlib import Path

import pytest

from contextpilot.compressor import (
    CompressionResult,
    _make_summary,
    compress,
    strip_comments,
)
from contextpilot.scanner import FileInfo


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_file(
    rel_path: str = "src/app.py",
    content: str = "def hello(): pass",
    relevance_score: float = 0.8,
) -> FileInfo:
    return FileInfo(
        path=Path(rel_path),
        rel_path=rel_path,
        content=content,
        token_count=len(content) // 4 + 1,
        size_bytes=len(content.encode()),
        extension=Path(rel_path).suffix,
        relevance_score=relevance_score,
    )


# ---------------------------------------------------------------------------
# strip_comments
# ---------------------------------------------------------------------------


class TestStripComments:
    def test_python_hash_comments(self):
        code = "# Comment\nx = 1  # inline\n"
        result = strip_comments(code, ".py")
        assert "# Comment" not in result
        assert "x = 1" in result

    def test_js_slash_comments(self):
        code = "// Comment\nconst x = 1;\n"
        result = strip_comments(code, ".js")
        assert "// Comment" not in result
        assert "const x" in result

    def test_c_block_comments(self):
        code = "/* block */\nint x = 0;\n"
        result = strip_comments(code, ".c")
        assert "block" not in result
        assert "int x" in result

    def test_html_comments(self):
        code = "<!-- comment -->\n<div>hello</div>\n"
        result = strip_comments(code, ".html")
        assert "comment" not in result
        assert "<div>" in result

    def test_sql_dash_comments(self):
        code = "-- select all\nSELECT * FROM users;\n"
        result = strip_comments(code, ".sql")
        assert "-- select all" not in result
        assert "SELECT" in result

    def test_unknown_extension_no_change(self):
        code = "# this stays\nx = 1"
        result = strip_comments(code, ".unknown_xyz")
        assert "# this stays" in result

    def test_multi_blank_lines_collapsed(self):
        code = "x = 1\n\n\n\n\ny = 2"
        result = strip_comments(code, ".py")
        # Should have at most 2 consecutive newlines
        assert "\n\n\n" not in result


# ---------------------------------------------------------------------------
# _make_summary
# ---------------------------------------------------------------------------


class TestMakeSummary:
    def test_uses_predefined_summary(self):
        fi = make_file()
        fi.summary = "Handles authentication logic"
        result = _make_summary(fi)
        assert "Handles authentication logic" in result

    def test_generates_from_first_line(self):
        fi = make_file(content="def login(): pass\ndef logout(): pass")
        fi.summary = None
        result = _make_summary(fi)
        assert fi.rel_path in result
        assert "def login" in result or fi.rel_path in result

    def test_includes_score_and_tokens(self):
        fi = make_file(relevance_score=0.25)
        fi.summary = None
        result = _make_summary(fi)
        assert "0.25" in result or "score" in result.lower()


# ---------------------------------------------------------------------------
# compress
# ---------------------------------------------------------------------------


class TestCompress:
    def test_high_score_files_included_full(self):
        files = [make_file("a.py", "x = 1" * 10, relevance_score=0.9)]
        result = compress(files)
        assert result.included_full == 1
        assert result.included_summary == 0
        assert result.dropped == 0

    def test_low_score_files_summarised(self):
        files = [make_file("a.py", "x = 1" * 10, relevance_score=0.2)]
        result = compress(files, summary_threshold=0.35)
        assert result.included_summary == 1
        assert result.included_full == 0

    def test_very_low_score_files_dropped(self):
        files = [make_file("a.py", "x = 1", relevance_score=0.05)]
        result = compress(files, drop_threshold=0.15)
        assert result.dropped == 1
        assert result.included_full == 0
        assert result.included_summary == 0

    def test_token_budget_respected(self):
        # Create files that together would exceed the budget
        big_content = "token " * 200  # ~200 tokens each
        files = [
            make_file(f"file_{i}.py", big_content, relevance_score=0.9 - i * 0.05)
            for i in range(10)
        ]
        result = compress(files, token_budget=500)
        assert result.total_tokens <= 500 + 50  # Allow small overshoot from summary tokens

    def test_strip_comments_flag(self):
        content = "# Big comment block\n" * 50 + "x = 1\n"
        files = [make_file("a.py", content, relevance_score=0.9)]

        result_no_strip = compress(files[:], strip_comments_flag=False)
        files2 = [make_file("a.py", content, relevance_score=0.9)]
        result_strip = compress(files2, strip_comments_flag=True)

        # Stripped version should have fewer tokens
        assert result_strip.total_tokens <= result_no_strip.total_tokens

    def test_empty_files_list(self):
        result = compress([])
        assert result.included_full == 0
        assert result.included_summary == 0
        assert result.dropped == 0
        assert result.total_tokens == 0

    def test_sections_in_order(self):
        files = [
            make_file("high.py", "important code", relevance_score=0.9),
            make_file("mid.py", "medium code", relevance_score=0.6),
        ]
        result = compress(files)
        # First section should be the high-relevance file
        assert result.sections[0][0] == "high.py"
        assert result.sections[1][0] == "mid.py"

    def test_result_type(self):
        files = [make_file()]
        result = compress(files)
        assert isinstance(result, CompressionResult)
        assert isinstance(result.sections, list)
