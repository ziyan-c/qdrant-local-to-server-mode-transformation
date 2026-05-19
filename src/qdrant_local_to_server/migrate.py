from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .clients import close_client, local_client, server_client
from .schema import (
    collection_exists,
    create_collection_from_schema,
    ensure_payload_indexes,
    read_collection_schema,
)


ProgressCallback = Callable[[str], None]


@dataclass(frozen=True)
class CollectionSummary:
    name: str
    points_count: int | None
    vectors: list[str]
    sparse_vectors: list[str]
    payload_indexes: list[str]


@dataclass(frozen=True)
class MigrationResult:
    source_collection: str
    target_collection: str
    copied_points: int
    source_points: int | None
    target_points: int | None
    payload_indexes: list[str]


def _count_points(client: Any, collection_name: str) -> int | None:
    try:
        return int(client.count(collection_name=collection_name, exact=True).count)
    except Exception:
        try:
            info = client.get_collection(collection_name)
            count = getattr(info, "points_count", None)
            return int(count) if count is not None else None
        except Exception:
            return None


def _vector_names(params_value: Any) -> list[str]:
    if isinstance(params_value, dict):
        return sorted(str(key) for key in params_value.keys())
    if params_value is None:
        return []
    return ["<unnamed>"]


def summarize_collection(client: Any, collection_name: str) -> CollectionSummary:
    info = client.get_collection(collection_name)
    params = info.config.params
    payload_schema = getattr(info, "payload_schema", None) or {}
    return CollectionSummary(
        name=collection_name,
        points_count=_count_points(client, collection_name),
        vectors=_vector_names(getattr(params, "vectors", None)),
        sparse_vectors=_vector_names(getattr(params, "sparse_vectors", None)),
        payload_indexes=sorted(str(key) for key in payload_schema.keys()),
    )


def _point_struct(record: Any) -> Any:
    from qdrant_client import models

    return models.PointStruct(
        id=record.id,
        vector=record.vector,
        payload=record.payload,
    )


def migrate_collection(
    *,
    source_path: Path,
    source_collection: str,
    target_url: str,
    target_collection: str,
    target_api_key: str | None = None,
    batch_size: int = 64,
    recreate: bool = False,
    dry_run: bool = False,
    progress: ProgressCallback | None = None,
) -> MigrationResult:
    def emit(message: str) -> None:
        if progress is not None:
            progress(message)

    source = local_client(source_path)
    target = server_client(target_url, api_key=target_api_key)
    copied = 0
    created_indexes: list[str] = []
    try:
        if not collection_exists(source, source_collection):
            raise RuntimeError(f"Source collection not found: {source_collection}")

        schema = read_collection_schema(source, source_collection)
        source_count = _count_points(source, source_collection)
        emit(f"Source points: {source_count if source_count is not None else 'unknown'}")

        target_exists = collection_exists(target, target_collection)
        if target_exists and not recreate:
            target_count = _count_points(target, target_collection)
            raise RuntimeError(
                f"Target collection {target_collection!r} already exists with {target_count} points. "
                "Use --recreate to replace it."
            )

        if dry_run:
            return MigrationResult(
                source_collection=source_collection,
                target_collection=target_collection,
                copied_points=0,
                source_points=source_count,
                target_points=_count_points(target, target_collection) if target_exists else None,
                payload_indexes=sorted((schema.payload_schema or {}).keys()),
            )

        emit("Creating target collection from source schema")
        create_collection_from_schema(target, target_collection, schema, recreate=recreate)

        offset = None
        while True:
            records, offset = source.scroll(
                collection_name=source_collection,
                limit=batch_size,
                offset=offset,
                with_payload=True,
                with_vectors=True,
            )
            if not records:
                break
            target.upsert(
                collection_name=target_collection,
                points=[_point_struct(record) for record in records],
                wait=True,
            )
            copied += len(records)
            emit(f"Copied {copied} points")
            if offset is None:
                break

        emit("Creating payload indexes")
        created_indexes = ensure_payload_indexes(target, target_collection, schema.payload_schema)
        target_count = _count_points(target, target_collection)
        return MigrationResult(
            source_collection=source_collection,
            target_collection=target_collection,
            copied_points=copied,
            source_points=source_count,
            target_points=target_count,
            payload_indexes=created_indexes,
        )
    finally:
        close_client(source)
        close_client(target)
