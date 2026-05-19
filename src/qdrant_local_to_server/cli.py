from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from .clients import close_client, local_client, server_client
from .env import config_from_env, server_config_from_env
from .migrate import migrate_collection, summarize_collection
from .server import run_compose
from .verify import verify_migration

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_ENV = ROOT_DIR / ".local/qdrant.env"

app = typer.Typer(help="Migrate Qdrant Python local-mode DBs into Qdrant server mode.")
server_app = typer.Typer(help="Manage the Docker-hosted Qdrant server.")
app.add_typer(server_app, name="server")
console = Console()


def _config(env_file: Path):
    return config_from_env(env_file)


def _summary_table(title: str, summary) -> Table:
    table = Table(title=title)
    table.add_column("Field", style="bold")
    table.add_column("Value")
    table.add_row("collection", summary.name)
    table.add_row("points", str(summary.points_count))
    table.add_row("vectors", ", ".join(summary.vectors) or "-")
    table.add_row("sparse vectors", ", ".join(summary.sparse_vectors) or "-")
    table.add_row("payload indexes", ", ".join(summary.payload_indexes) or "-")
    return table


def _print_command(command: list[str]) -> None:
    console.print(" ".join(command))


@server_app.command("config")
def server_config(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with server settings."),
) -> None:
    cfg = server_config_from_env(env_file)
    table = Table(title="Qdrant server config")
    table.add_column("Field", style="bold")
    table.add_column("Value")
    table.add_row("env file", str(cfg.env_file))
    table.add_row("image", cfg.image)
    table.add_row("container", cfg.container_name)
    table.add_row("http", f"{cfg.http_bind}:{cfg.http_port}")
    table.add_row("grpc", f"{cfg.grpc_bind}:{cfg.grpc_port}")
    table.add_row("storage", str(cfg.storage_dir))
    table.add_row("snapshots", str(cfg.snapshots_dir))
    table.add_row("api key", "set" if cfg.api_key else "not set")
    console.print(table)


@server_app.command("up")
def server_up(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with server settings."),
    detach: bool = typer.Option(True, "--detach/--no-detach", help="Run Docker Compose in the background."),
    pull: bool = typer.Option(False, "--pull", help="Pull the Qdrant image before starting."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the compose command without running it."),
) -> None:
    if pull:
        command = run_compose(env_file, ["pull"], dry_run=dry_run)
        _print_command(command)
    args = ["up"]
    if detach:
        args.append("-d")
    command = run_compose(env_file, args, dry_run=dry_run)
    if dry_run:
        _print_command(command)


@server_app.command("down")
def server_down(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with server settings."),
    volumes: bool = typer.Option(False, "--volumes", "-v", help="Also remove named Docker volumes."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the compose command without running it."),
) -> None:
    args = ["down"]
    if volumes:
        args.append("-v")
    command = run_compose(env_file, args, dry_run=dry_run)
    if dry_run:
        _print_command(command)


@server_app.command("restart")
def server_restart(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with server settings."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the compose command without running it."),
) -> None:
    command = run_compose(env_file, ["restart"], dry_run=dry_run)
    if dry_run:
        _print_command(command)


@server_app.command("ps")
def server_ps(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with server settings."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the compose command without running it."),
) -> None:
    command = run_compose(env_file, ["ps"], dry_run=dry_run)
    if dry_run:
        _print_command(command)


@server_app.command("logs")
def server_logs(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with server settings."),
    follow: bool = typer.Option(False, "--follow", "-f", help="Follow logs."),
    tail: str = typer.Option("100", "--tail", help="Number of log lines to show, or 'all'."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the compose command without running it."),
) -> None:
    args = ["logs", "--tail", tail]
    if follow:
        args.append("-f")
    command = run_compose(env_file, args, dry_run=dry_run)
    if dry_run:
        _print_command(command)


@server_app.command("pull")
def server_pull(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with server settings."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the compose command without running it."),
) -> None:
    command = run_compose(env_file, ["pull"], dry_run=dry_run)
    if dry_run:
        _print_command(command)


@server_app.command("compose", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def server_compose(
    ctx: typer.Context,
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with server settings."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the compose command without running it."),
) -> None:
    if not ctx.args:
        raise typer.BadParameter("Pass docker compose arguments after 'compose', for example: compose ps")
    command = run_compose(env_file, list(ctx.args), dry_run=dry_run)
    if dry_run:
        _print_command(command)


@app.command("inspect-local")
def inspect_local(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with migration settings."),
    source_path: Path | None = typer.Option(None, "--source-path", help="Source Qdrant local-mode DB path."),
    collection: str | None = typer.Option(None, "--collection", help="Source collection name."),
) -> None:
    cfg = _config(env_file)
    path = source_path or cfg.source_path
    name = collection or cfg.source_collection
    client = local_client(path)
    try:
        summary = summarize_collection(client, name)
        console.print(_summary_table("Local collection", summary))
    finally:
        close_client(client)


@app.command("inspect-server")
def inspect_server(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with migration settings."),
    target_url: str | None = typer.Option(None, "--target-url", help="Target Qdrant server URL."),
    collection: str | None = typer.Option(None, "--collection", help="Target collection name."),
    api_key: str | None = typer.Option(None, "--api-key", help="Target Qdrant API key."),
) -> None:
    cfg = _config(env_file)
    url = target_url or cfg.target_url
    name = collection or cfg.target_collection
    client = server_client(url, api_key=api_key or cfg.target_api_key)
    try:
        summary = summarize_collection(client, name)
        console.print(_summary_table("Server collection", summary))
    finally:
        close_client(client)


@app.command("migrate")
def migrate(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with migration settings."),
    source_path: Path | None = typer.Option(None, "--source-path", help="Source Qdrant local-mode DB path."),
    source_collection: str | None = typer.Option(None, "--source-collection", help="Source collection name."),
    target_url: str | None = typer.Option(None, "--target-url", help="Target Qdrant server URL."),
    target_collection: str | None = typer.Option(None, "--target-collection", help="Target collection name."),
    api_key: str | None = typer.Option(None, "--api-key", help="Target Qdrant API key."),
    batch_size: int | None = typer.Option(None, "--batch-size", min=1, help="Scroll/upsert batch size."),
    recreate: bool = typer.Option(False, "--recreate", help="Drop and recreate target collection."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Inspect planned migration without writing."),
) -> None:
    cfg = _config(env_file)
    result = migrate_collection(
        source_path=source_path or cfg.source_path,
        source_collection=source_collection or cfg.source_collection,
        target_url=target_url or cfg.target_url,
        target_collection=target_collection or cfg.target_collection,
        target_api_key=api_key or cfg.target_api_key,
        batch_size=batch_size or cfg.batch_size,
        recreate=recreate or cfg.recreate,
        dry_run=dry_run,
        progress=lambda message: console.print(f"[cyan]{message}[/cyan]"),
    )
    table = Table(title="Migration result")
    table.add_column("Field", style="bold")
    table.add_column("Value")
    table.add_row("source collection", result.source_collection)
    table.add_row("target collection", result.target_collection)
    table.add_row("source points", str(result.source_points))
    table.add_row("copied points", str(result.copied_points))
    table.add_row("target points", str(result.target_points))
    table.add_row("payload indexes created", ", ".join(result.payload_indexes) or "-")
    console.print(table)


@app.command("verify")
def verify(
    env_file: Path = typer.Option(DEFAULT_ENV, "--env-file", help="Env file with migration settings."),
    source_path: Path | None = typer.Option(None, "--source-path", help="Source Qdrant local-mode DB path."),
    source_collection: str | None = typer.Option(None, "--source-collection", help="Source collection name."),
    target_url: str | None = typer.Option(None, "--target-url", help="Target Qdrant server URL."),
    target_collection: str | None = typer.Option(None, "--target-collection", help="Target collection name."),
    api_key: str | None = typer.Option(None, "--api-key", help="Target Qdrant API key."),
    sample_size: int = typer.Option(10, "--sample-size", min=0, help="Number of source samples to retrieve from target."),
) -> None:
    cfg = _config(env_file)
    result = verify_migration(
        source_path=source_path or cfg.source_path,
        source_collection=source_collection or cfg.source_collection,
        target_url=target_url or cfg.target_url,
        target_collection=target_collection or cfg.target_collection,
        target_api_key=api_key or cfg.target_api_key,
        sample_size=sample_size,
    )
    table = Table(title="Verification result")
    table.add_column("Field", style="bold")
    table.add_column("Value")
    table.add_row("source points", str(result.source_points))
    table.add_row("target points", str(result.target_points))
    table.add_row("count matches", str(result.count_matches))
    table.add_row("checked samples", str(result.checked_samples))
    table.add_row("missing samples", ", ".join(result.missing_samples) or "-")
    table.add_row("payload mismatches", ", ".join(result.mismatched_payload_samples) or "-")
    table.add_row("source vectors", ", ".join(result.source_vectors) or "-")
    table.add_row("target vectors", ", ".join(result.target_vectors) or "-")
    table.add_row("source sparse vectors", ", ".join(result.source_sparse_vectors) or "-")
    table.add_row("target sparse vectors", ", ".join(result.target_sparse_vectors) or "-")
    console.print(table)
    if not result.count_matches or result.missing_samples or result.mismatched_payload_samples:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
