"""ContextPilot CLI — entry point for the `contextpilot` command."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from rich import print as rprint

from contextpilot import __version__
from contextpilot.compressor import compress
from contextpilot.exporter import export_json, export_markdown
from contextpilot.scanner import scan_repo
from contextpilot.scorer import Scorer

app = typer.Typer(
    name="contextpilot",
    help="AI-powered codebase context manager for LLM prompts.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

console = Console(stderr=True)

# ---------------------------------------------------------------------------
# Version callback
# ---------------------------------------------------------------------------


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"ContextPilot v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Print version and exit.",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging."),
) -> None:
    """ContextPilot: generate optimised LLM context bundles from your codebase."""
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")


# ---------------------------------------------------------------------------
# scan command
# ---------------------------------------------------------------------------


@app.command()
def scan(
    path: Path = typer.Argument(
        Path("."),
        help="Repository root to scan (defaults to current directory).",
        exists=True,
        file_okay=False,
        dir_okay=True,
        resolve_path=True,
    ),
    task: str = typer.Option(
        ...,
        "--task",
        "-t",
        prompt="Describe your current task",
        help="Natural-language description of what you are working on.",
    ),
    output: Path = typer.Option(
        Path("context.md"),
        "--output",
        "-o",
        help="Output file path (.md or .json).",
    ),
    token_budget: Optional[int] = typer.Option(
        None,
        "--budget",
        "-b",
        help="Hard token budget for the output bundle (e.g. 32000).",
    ),
    strip_comments: bool = typer.Option(
        False,
        "--strip-comments",
        help="Remove comments from source files before including them.",
    ),
    top_n: Optional[int] = typer.Option(
        None,
        "--top",
        "-n",
        help="Only include the top N files by relevance score.",
    ),
    api_key: Optional[str] = typer.Option(
        None,
        "--api-key",
        envvar="ANTHROPIC_API_KEY",
        help="Anthropic API key (overrides ANTHROPIC_API_KEY env var).",
        show_default=False,
    ),
    model: str = typer.Option(
        "claude-sonnet-4-20250514",
        "--model",
        "-m",
        help="Claude model to use for relevance scoring.",
    ),
    offline: bool = typer.Option(
        False,
        "--offline",
        help="Skip AI scoring; use keyword heuristics only.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit a JSON bundle instead of Markdown.",
    ),
) -> None:
    """Scan a repository, score files by relevance, and generate a context bundle.

    \b
    Examples:
        contextpilot scan --task "Add OAuth2 login"
        contextpilot scan ~/my-project --task "Fix memory leak" --budget 32000
        contextpilot scan --task "Write unit tests" --top 20 --strip-comments
    """
    repo_root = path.resolve()
    console.print(f"[bold cyan]ContextPilot v{__version__}[/bold cyan]  Scanning [dim]{repo_root}[/dim]")

    # ── 1. Scan ──────────────────────────────────────────────────────────
    with console.status("Walking repository…"):
        try:
            scan_result = scan_repo(repo_root)
        except FileNotFoundError as exc:
            console.print(f"[bold red]Error:[/bold red] {exc}")
            raise typer.Exit(1)

    total_files = scan_result.total_files
    console.print(
        f"Found [bold]{total_files}[/bold] files  "
        f"(~{scan_result.total_tokens:,} tokens before compression)"
    )

    if total_files == 0:
        console.print("[yellow]No scannable files found. Check your .contextignore.[/yellow]")
        raise typer.Exit(0)

    # ── 2. Score ─────────────────────────────────────────────────────────
    effective_key = None if offline else (api_key or os.environ.get("ANTHROPIC_API_KEY"))
    scorer = Scorer(api_key=effective_key, model=model)

    files = scan_result.files
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
        transient=True,
    ) as progress:
        scoring_task = progress.add_task("Scoring files…", total=total_files)

        def _on_progress(completed: int, total: int) -> None:
            progress.update(scoring_task, completed=completed)

        scorer.score_files(task, files, progress_callback=_on_progress)

    # Limit to top N if requested
    if top_n is not None:
        files = files[:top_n]

    # ── 3. Compress ───────────────────────────────────────────────────────
    compression = compress(
        files,
        token_budget=token_budget,
        strip_comments_flag=strip_comments,
    )

    # ── 4. Export ─────────────────────────────────────────────────────────
    if json_output or output.suffix.lower() == ".json":
        export_json(task, scan_result, compression, output, model=model)
    else:
        export_markdown(task, scan_result, compression, output, model=model)

    # ── 5. Summary table ─────────────────────────────────────────────────
    table = Table(title="Context Bundle Summary", show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="dim")
    table.add_column("Value", justify="right")
    table.add_row("Files scanned", str(total_files))
    table.add_row("Files included (full)", str(compression.included_full))
    table.add_row("Files included (summary)", str(compression.included_summary))
    table.add_row("Files dropped", str(compression.dropped))
    table.add_row("Estimated tokens", f"{compression.total_tokens:,}")
    table.add_row("Output file", str(output))

    console.print(table)

    # Print top 10 files for quick inspection
    if files:
        top_table = Table(title="Top Files by Relevance", show_header=True)
        top_table.add_column("Score", justify="right", style="green")
        top_table.add_column("File", style="cyan")
        top_table.add_column("Tokens", justify="right", style="dim")

        for f in files[:10]:
            top_table.add_row(
                f"{f.relevance_score:.2f}",
                f.rel_path,
                str(f.token_count),
            )
        console.print(top_table)

    rprint(f"\n[bold green]✓[/bold green] Bundle written to [bold]{output}[/bold]")


# ---------------------------------------------------------------------------
# serve command
# ---------------------------------------------------------------------------


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", "-H", help="Bind address."),
    port: int = typer.Option(8000, "--port", "-p", help="Port number."),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload (dev mode)."),
    api_key: Optional[str] = typer.Option(
        None,
        "--api-key",
        envvar="ANTHROPIC_API_KEY",
        help="Anthropic API key.",
        show_default=False,
    ),
) -> None:
    """Launch the ContextPilot web dashboard (FastAPI + React).

    \b
    The API is available at http://<host>:<port>/api
    The web UI is served from the built React bundle.

    \b
    Example:
        contextpilot serve --port 8080 --reload
    """
    try:
        import uvicorn  # type: ignore[import-untyped]
    except ImportError:
        console.print(
            "[bold red]Error:[/bold red] uvicorn is not installed. "
            "Run: pip install 'contextpilot[server]'"
        )
        raise typer.Exit(1)

    if api_key:
        os.environ["ANTHROPIC_API_KEY"] = api_key

    console.print(
        f"[bold cyan]ContextPilot Dashboard[/bold cyan]  "
        f"http://{host}:{port}"
    )

    uvicorn.run(
        "contextpilot.api.main:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )


if __name__ == "__main__":
    app()
