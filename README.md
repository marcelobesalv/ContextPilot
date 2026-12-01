# ContextPilot

[![PyPI version](https://img.shields.io/pypi/v/contextpilot.svg)](https://pypi.org/project/contextpilot/)
[![Python versions](https://img.shields.io/pypi/pyversions/contextpilot.svg)](https://pypi.org/project/contextpilot/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![CI](https://github.com/your-org/contextpilot/actions/workflows/contextpilot-review.yml/badge.svg)](https://github.com/your-org/contextpilot/actions)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

> **Stop copy-pasting code into AI chats. Let ContextPilot build the perfect context bundle.**

ContextPilot analyzes your repository, ranks every file by relevance to your current task using Claude AI, and generates an optimized `context.md` bundle that fits inside your LLM's context window — with a one-click web dashboard for visual exploration.


---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         ContextPilot                                 │
│                                                                       │
│  ┌──────────┐    scan     ┌───────────┐    score    ┌─────────────┐  │
│  │   CLI    │────────────►│  Scanner  │────────────►│   Scorer    │  │
│  │ (Typer)  │             │ (walker + │             │ (Claude API │  │
│  └──────────┘             │  ignore)  │             │  + fallback)│  │
│       │                   └─────┬─────┘             └──────┬──────┘  │
│       │                         │ FileInfo[]                │         │
│       │                   ┌─────▼──────────────────────────▼──────┐  │
│       │                   │           Compressor                   │  │
│       │                   │  (strip comments · summarise · budget) │  │
│       │                   └─────────────────┬─────────────────────┘  │
│       │                                     │ CompressionResult       │
│       │                   ┌─────────────────▼──────────────────────┐ │
│       │                   │              Exporter                   │ │
│       │                   │        context.md  /  .json             │ │
│       │                   └─────────────────────────────────────────┘ │
│       │                                                               │
│  ┌────▼──────────────────────────────────────────────────────────┐   │
│  │  serve                FastAPI + SQLite + React Dashboard       │   │
│  │                                                                │   │
│  │  /api/scans  ──►  POST scan  ──►  background worker           │   │
│  │  /api/files  ──►  query + override scores                     │   │
│  │  /api/settings ►  API key, model, defaults                    │   │
│  │                                                                │   │
│  │  React (Vite + Tailwind + shadcn/ui)                          │   │
│  │  FileTree heatmap · ContextPreview (copy) · ScanHistory       │   │
│  └────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Quick Start

### CLI (no API key required)

```bash
# Install
pip install contextpilot

# Scan your repo (offline — keyword heuristics)
contextpilot scan --task "Add OAuth2 login"

# With Claude AI scoring (best results)
export ANTHROPIC_API_KEY=sk-ant-...
contextpilot scan --task "Fix memory leak in websocket handler"

# Hard token budget + strip comments
contextpilot scan --task "Refactor auth module" --budget 32000 --strip-comments

# Top 20 most relevant files only
contextpilot scan --task "Write unit tests for the API" --top 20

# Output JSON instead of Markdown
contextpilot scan --task "Review security" --json --output review.json
```

### Web Dashboard

```bash
# Install server extras
pip install "contextpilot[server]"

# Launch dashboard at http://localhost:8000
contextpilot serve

# Custom port with auto-reload (dev mode)
contextpilot serve --port 8080 --reload
```

Then open **http://localhost:8000** to:
- Submit scan tasks via the UI
- Browse the relevance heatmap file tree
- Override individual file scores
- One-click copy the context bundle

---

## Installation

```bash
# Minimal (CLI + heuristic scoring)
pip install contextpilot

# With Claude AI scoring
pip install "contextpilot[ai]"

# With web server
pip install "contextpilot[server]"

# With accurate token counting (tiktoken)
pip install "contextpilot[tokens]"

# Everything
pip install "contextpilot[all]"
```

**Python 3.10+ required.**

---

## Configuration

| Environment Variable | Default | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Anthropic API key for Claude scoring |
| `CONTEXTPILOT_DATABASE_URL` | `~/.contextpilot/contextpilot.db` | SQLite database path |
| `CONTEXTPILOT_CORS_ORIGINS` | `http://localhost:5173,...` | Allowed CORS origins for the API |
| `CONTEXTPILOT_SQL_ECHO` | `0` | Set to `1` to log all SQL queries |

---

## `.contextignore`

Place a `.contextignore` file in your repo root to exclude files and directories (same syntax as `.gitignore`):

```gitignore
# Secrets
.env
secrets/

# Large data
data/
*.csv

# Generated files
dist/
*.min.js
```

Copy `.contextignore.example` from this repo to get started.

---

## GitHub Actions Integration

Add to your PR workflow to automatically post a context bundle comment:

```yaml
# .github/workflows/contextpilot-review.yml
# (already included in this repository)
```

The workflow:
1. Installs ContextPilot from source
2. Derives the task from the PR title + body
3. Generates a 24k-token context bundle
4. Posts it as a collapsible comment on the PR
5. Uploads the full bundle as a workflow artifact

Set `ANTHROPIC_API_KEY` as a repository secret for AI scoring, or leave it unset to use offline heuristics.

---

## Development

```bash
# Clone and set up
git clone https://github.com/your-org/contextpilot
cd contextpilot
pip install -e ".[all]"

# Run tests
pytest

# Run tests with coverage
pytest --cov=contextpilot --cov-report=html

# Lint
ruff check contextpilot/ tests/
ruff format contextpilot/ tests/

# Start web UI dev server (in a separate terminal)
cd web
npm install
npm run dev
# Then in another terminal:
contextpilot serve --reload
```

---

## Web UI Development

```bash
cd web
npm install
npm run dev       # Vite dev server on :5173
npm run build     # Production build → web/dist/
npm run preview   # Preview production build
```

The React app proxies `/api` to `http://localhost:8000` in development.

---

## API Reference

Start the server and visit **http://localhost:8000/api/docs** for the interactive OpenAPI (Swagger) documentation.

Key endpoints:

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/scans/` | Start a new scan |
| `GET` | `/api/scans/` | List all scans |
| `GET` | `/api/scans/{id}` | Get scan details + file scores |
| `GET` | `/api/scans/{id}/bundle` | Download the context bundle |
| `DELETE` | `/api/scans/{id}` | Delete a scan |
| `GET` | `/api/files/scan/{scan_id}` | List files for a scan |
| `PATCH` | `/api/files/{id}/score` | Override a file's relevance score |
| `GET` | `/api/settings/` | Get all settings |
| `PUT` | `/api/settings/{key}` | Update a setting |

---

## How It Works

1. **Scan** — `scanner.py` walks the repository with `os.walk`, respecting `.contextignore` and built-in patterns (node_modules, `__pycache__`, binaries, etc.). Each text file is read, and tokens are counted via `tiktoken` (or a character-based estimator as fallback).

2. **Score** — `scorer.py` sends each file's path + content preview to `claude-sonnet-4-20250514` with a relevance-scoring prompt. The model returns a JSON object `{"score": 0.0–1.0, "reason": "..."}`. Exponential backoff with up to 5 retries handles rate limits. Falls back to keyword heuristics when offline.

3. **Compress** — `compressor.py` categorises files into *full*, *summary*, or *drop* based on relevance score thresholds. With a token budget, it enforces limits by demoting or dropping files from the bottom of the ranked list.

4. **Export** — `exporter.py` assembles a Markdown bundle with YAML front-matter, per-file code blocks (with language tags), and one-line summaries for low-relevance files.

---

## Contributing

Contributions are welcome! Here's how to get started:

1. **Fork** the repository and create your branch from `main`.
2. **Write tests** for any new functionality (`tests/`).
3. **Run the full test suite** and linter before opening a PR.
4. **Open a pull request** — the ContextPilot GitHub Action will automatically post a context bundle to help reviewers understand what changed.

### Commit convention

We use [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add --top flag to limit output files
fix: handle binary files with null bytes
docs: update README quick-start
test: add scorer retry logic tests
```

### Reporting issues

Please use the [GitHub issue tracker](https://github.com/your-org/contextpilot/issues). Include:
- Python version and OS
- ContextPilot version (`contextpilot --version`)
- Minimal reproduction steps

---

## License

[MIT](LICENSE) © ContextPilot Contributors
