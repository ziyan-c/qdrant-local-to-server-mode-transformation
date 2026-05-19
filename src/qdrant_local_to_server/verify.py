from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .clients import close_client, local_client, server_client
from .migrate import summarize_collection


@dataclass(frozen=True)
class VerificationResult:
    source_points: int | None
    target_points: int | None
    count_matches: bool
    checked_samples: int
    missing_samples: list[str]
    mismatched_payload_samples: list[str]
    source_vectors: list[str]
    target_vectors: list[str]
    source_sparse_vectors: list[str]
    target_sparse_vectors: list[str]


def _sample_ids(client: Any, collection_name: str, limit: int) -> list[Any]:
    records, _ = client.scroll(
        collection_name=collection_name,
        limit=limit,
        with_payload=False,
        with_vectors=False,
    )
    return [record.id for record in records]


def _retrieve_by_ids(client: Any, collection_name: str, ids: list[Any]) -> dict[str, Any]:
    if not ids:
        return {}
    records = client.retrieve(
        collection_name=collection_name,
        ids=ids,
        with_payload=True,
        with_vectors=True,
    )
    return {str(record.id): record for record in records}


def verify_migration(
    *,
    source_path: Path,
    source_collection: str,
    target_url: str,
    target_collection: str,
    target_api_key: str | None = None,
    sample_size: int = 10,
) -> VerificationResult:
    source = local_client(source_path)
    target = server_client(target_url, api_key=target_api_key)
    try:
        source_summary = summarize_collection(source, source_collection)
        target_summary = summarize_collection(target, target_collection)
        ids = _sample_ids(source, source_collection, sample_size)
        source_records = _retrieve_by_ids(source, source_collection, ids)
        target_records = _retrieve_by_ids(target, target_collection, ids)

        missing: list[str] = []
        payload_mismatch: list[str] = []
        for raw_id in ids:
            point_id = str(raw_id)
            src = source_records.get(point_id)
            dst = target_records.get(point_id)
            if dst is None:
                missing.append(point_id)
                continue
            if src is not None and src.payload != dst.payload:
                payload_mismatch.append(point_id)

        return VerificationResult(
            source_points=source_summary.points_count,
            target_points=target_summary.points_count,
            count_matches=source_summary.points_count == target_summary.points_count,
            checked_samples=len(ids),
            missing_samples=missing,
            mismatched_payload_samples=payload_mismatch,
            source_vectors=source_summary.vectors,
            target_vectors=target_summary.vectors,
            source_sparse_vectors=source_summary.sparse_vectors,
            target_sparse_vectors=target_summary.sparse_vectors,
        )
    finally:
        close_client(source)
        close_client(target)
