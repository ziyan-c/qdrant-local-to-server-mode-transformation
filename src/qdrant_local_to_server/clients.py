from __future__ import annotations

from pathlib import Path
from typing import Any


def local_client(path: Path) -> Any:
    from qdrant_client import QdrantClient

    return QdrantClient(path=str(path))


def server_client(url: str, api_key: str | None = None) -> Any:
    from qdrant_client import QdrantClient

    return QdrantClient(url=url, api_key=api_key)


def close_client(client: Any) -> None:
    close = getattr(client, "close", None)
    if close is not None:
        close()
