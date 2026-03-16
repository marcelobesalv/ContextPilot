"""Tests for contextpilot.scorer."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from contextpilot.scanner import FileInfo
from contextpilot.scorer import Scorer, _build_prompt, _heuristic_score, _truncate


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_file(
    rel_path: str = "src/auth.py",
    content: str = "def login(): pass",
    relevance_score: float = 0.0,
) -> FileInfo:
    return FileInfo(
        path=Path(rel_path),
        rel_path=rel_path,
        content=content,
        token_count=len(content) // 4,
        size_bytes=len(content.encode()),
        extension=Path(rel_path).suffix,
        relevance_score=relevance_score,
    )


# ---------------------------------------------------------------------------
# _truncate
# ---------------------------------------------------------------------------


def test_truncate_short_string():
    text = "hello"
    assert _truncate(text, max_chars=100) == text


def test_truncate_long_string():
    text = "a" * 2000
    result = _truncate(text, max_chars=100)
    assert len(result) < len(text)
    assert result.endswith("[truncated]")


# ---------------------------------------------------------------------------
# _build_prompt
# ---------------------------------------------------------------------------


def test_build_prompt_contains_task():
    fi = make_file()
    prompt = _build_prompt("Fix the login bug", fi)
    assert "Fix the login bug" in prompt
    assert fi.rel_path in prompt


def test_build_prompt_contains_json_instruction():
    fi = make_file()
    prompt = _build_prompt("task", fi)
    assert '"score"' in prompt
    assert '"reason"' in prompt


# ---------------------------------------------------------------------------
# _heuristic_score
# ---------------------------------------------------------------------------


def test_heuristic_score_high_overlap():
    fi = make_file(content="def login(): authenticate(user, password)")
    score = _heuristic_score("implement login authentication", fi)
    assert 0.0 < score <= 1.0


def test_heuristic_score_zero_overlap():
    fi = make_file(content="def render_svg(): draw_circle()")
    score = _heuristic_score("implement login authentication", fi)
    # Might be 0 or very low
    assert 0.0 <= score <= 1.0


def test_heuristic_score_empty_task():
    fi = make_file()
    score = _heuristic_score("", fi)
    assert score == 0.5  # default for empty task


def test_heuristic_score_test_boost():
    fi = make_file(rel_path="tests/test_auth.py", content="def test_login(): assert True")
    score = _heuristic_score("write test for login", fi)
    assert 0.0 < score <= 1.0


# ---------------------------------------------------------------------------
# Scorer — offline mode (no API key)
# ---------------------------------------------------------------------------


class TestScorerOffline:
    def test_no_api_key_uses_heuristic(self):
        scorer = Scorer(api_key="")
        fi = make_file(content="def login(): pass")
        score, reason = scorer.score_file("login feature", fi)
        assert 0.0 <= score <= 1.0
        assert "heuristic" in reason.lower() or "offline" in reason.lower()

    def test_score_files_returns_sorted(self):
        scorer = Scorer(api_key="")
        files = [
            make_file("a.py", "random noise xyz"),
            make_file("b.py", "def login(): authenticate()"),
            make_file("c.py", "login auth user password"),
        ]
        result = scorer.score_files("login authentication", files)
        scores = [f.relevance_score for f in result]
        assert scores == sorted(scores, reverse=True)

    def test_score_files_progress_callback(self):
        scorer = Scorer(api_key="")
        files = [make_file(f"file_{i}.py") for i in range(3)]
        calls = []
        scorer.score_files("task", files, progress_callback=lambda c, t: calls.append((c, t)))
        assert len(calls) == 3
        assert calls[-1] == (3, 3)


# ---------------------------------------------------------------------------
# Scorer — API mode (mocked)
# ---------------------------------------------------------------------------


class TestScorerWithMockedAPI:
    def _make_scorer_with_mock(self, response_text: str) -> tuple[Scorer, MagicMock]:
        """Return a Scorer whose anthropic client is mocked."""
        scorer = Scorer.__new__(Scorer)
        scorer._api_key = "fake-key"
        scorer._model = "claude-sonnet-4-20250514"
        scorer._max_retries = 3

        mock_client = MagicMock()
        mock_message = MagicMock()
        mock_message.content = [MagicMock(text=response_text)]
        mock_client.messages.create.return_value = mock_message
        scorer._client = mock_client

        return scorer, mock_client

    def test_successful_api_response(self):
        payload = json.dumps({"score": 0.85, "reason": "Highly relevant auth code"})
        scorer, mock_client = self._make_scorer_with_mock(payload)
        fi = make_file()
        score, reason = scorer.score_file("login feature", fi)
        assert score == pytest.approx(0.85)
        assert "auth" in reason.lower()

    def test_score_clamped_to_unit_interval(self):
        payload = json.dumps({"score": 1.5, "reason": "Too high"})
        scorer, _ = self._make_scorer_with_mock(payload)
        fi = make_file()
        score, _ = scorer.score_file("task", fi)
        assert score <= 1.0

    def test_json_in_markdown_fence(self):
        payload = '```json\n{"score": 0.7, "reason": "good match"}\n```'
        scorer, _ = self._make_scorer_with_mock(payload)
        fi = make_file()
        score, reason = scorer.score_file("task", fi)
        assert score == pytest.approx(0.7)

    def test_malformed_json_falls_back_to_05(self):
        scorer, _ = self._make_scorer_with_mock("not valid json at all")
        fi = make_file()
        score, reason = scorer.score_file("task", fi)
        assert score == pytest.approx(0.5)

    def test_api_exception_retries_then_falls_back(self):
        scorer = Scorer.__new__(Scorer)
        scorer._api_key = "fake-key"
        scorer._model = "claude-sonnet-4-20250514"
        scorer._max_retries = 2

        mock_client = MagicMock()
        mock_client.messages.create.side_effect = RuntimeError("API down")
        scorer._client = mock_client

        fi = make_file(content="def login(): pass")
        with patch("time.sleep"):  # Skip actual sleeps
            score, reason = scorer.score_file("login task", fi)

        assert 0.0 <= score <= 1.0
        assert "fallback" in reason.lower() or "error" in reason.lower()
        assert mock_client.messages.create.call_count == 2
