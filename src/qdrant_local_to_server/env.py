from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        values[key] = _strip_quotes(value)
    return values


def as_bool(value: str | bool | None, *, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off", ""}:
        return False
    return default


def as_int(value: str | int | None, *, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, int):
        return value
    try:
        return int(value.strip())
    except ValueError:
        return default


@dataclass(frozen=True)
class ServerConfig:
    env_file: Path
    image: str
    container_name: str
    http_bind: str
    http_port: int
    grpc_bind: str
    grpc_port: int
    storage_dir: Path
    snapshots_dir: Path
    api_key: str | None = None


@dataclass(frozen=True)
class MigrationConfig:
    source_path: Path
    source_collection: str
    target_url: str
    target_collection: str
    target_api_key: str | None = None
    batch_size: int = 64
    recreate: bool = False


def server_config_from_env(env_file: Path) -> ServerConfig:
    values = load_env_file(env_file)
    return ServerConfig(
        env_file=env_file.expanduser(),
        image=values.get("QDRANT_IMAGE", "qdrant/qdrant:latest"),
        container_name=values.get("QDRANT_CONTAINER_NAME", "rag-flow-qdrant"),
        http_bind=values.get("QDRANT_HTTP_BIND", "127.0.0.1"),
        http_port=as_int(values.get("QDRANT_HTTP_PORT"), default=6333),
        grpc_bind=values.get("QDRANT_GRPC_BIND", "127.0.0.1"),
        grpc_port=as_int(values.get("QDRANT_GRPC_PORT"), default=6334),
        storage_dir=Path(values.get("QDRANT_STORAGE_DIR", "/opt/qdrant-server/storage")).expanduser(),
        snapshots_dir=Path(values.get("QDRANT_SNAPSHOTS_DIR", "/opt/qdrant-server/snapshots")).expanduser(),
        api_key=values.get("QDRANT_API_KEY") or None,
    )


def config_from_env(env_file: Path) -> MigrationConfig:
    values = load_env_file(env_file)
    source_path = Path(values.get("SOURCE_QDRANT_LOCAL_PATH", "")).expanduser()
    return MigrationConfig(
        source_path=source_path,
        source_collection=values.get("SOURCE_COLLECTION", "technical-manuals"),
        target_url=values.get("TARGET_QDRANT_URL", "http://127.0.0.1:6333"),
        target_collection=values.get("TARGET_COLLECTION", values.get("SOURCE_COLLECTION", "technical-manuals")),
        target_api_key=values.get("QDRANT_API_KEY") or None,
        batch_size=as_int(values.get("MIGRATION_BATCH_SIZE"), default=64),
        recreate=as_bool(values.get("MIGRATION_RECREATE"), default=False),
    )
