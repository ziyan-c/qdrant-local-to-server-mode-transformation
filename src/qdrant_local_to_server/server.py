from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Sequence

from .env import ServerConfig, server_config_from_env

ROOT_DIR = Path(__file__).resolve().parents[2]
COMPOSE_FILE = ROOT_DIR / "docker-compose.yml"


def compose_command(env_file: Path, args: Sequence[str]) -> list[str]:
    return [
        "docker",
        "compose",
        "--env-file",
        str(env_file.expanduser()),
        "-f",
        str(COMPOSE_FILE),
        *args,
    ]


def ensure_server_layout(config: ServerConfig) -> None:
    config.storage_dir.mkdir(parents=True, exist_ok=True)
    config.snapshots_dir.mkdir(parents=True, exist_ok=True)


def load_server_config(env_file: Path) -> ServerConfig:
    env_file = env_file.expanduser()
    if not env_file.exists():
        raise FileNotFoundError(
            f"Missing env file: {env_file}. Copy .local.example/qdrant.env to .local/qdrant.env "
            "or pass --env-file."
        )
    if not COMPOSE_FILE.exists():
        raise FileNotFoundError(f"Missing docker compose file: {COMPOSE_FILE}")
    return server_config_from_env(env_file)


def run_compose(env_file: Path, args: Sequence[str], *, dry_run: bool = False) -> list[str]:
    config = load_server_config(env_file)
    command = compose_command(config.env_file, args)
    if dry_run:
        return command
    ensure_server_layout(config)
    subprocess.run(command, check=True, cwd=ROOT_DIR, env=os.environ.copy())
    return command
