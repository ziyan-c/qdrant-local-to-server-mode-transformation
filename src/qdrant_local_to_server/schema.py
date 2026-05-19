from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CollectionSchema:
    vectors_config: Any
    sparse_vectors_config: Any
    optimizers_config: Any = None
    hnsw_config: Any = None
    quantization_config: Any = None
    on_disk_payload: Any = None
    payload_schema: dict[str, Any] | None = None


def collection_exists(client: Any, collection_name: str) -> bool:
    try:
        return bool(client.collection_exists(collection_name))
    except AttributeError:
        collections = client.get_collections().collections
        return any(item.name == collection_name for item in collections)


def read_collection_schema(client: Any, collection_name: str) -> CollectionSchema:
    info = client.get_collection(collection_name)
    params = info.config.params
    return CollectionSchema(
        vectors_config=getattr(params, "vectors", None),
        sparse_vectors_config=getattr(params, "sparse_vectors", None),
        optimizers_config=getattr(info.config, "optimizer_config", None),
        hnsw_config=getattr(info.config, "hnsw_config", None),
        quantization_config=getattr(params, "quantization_config", None),
        on_disk_payload=getattr(params, "on_disk_payload", None),
        payload_schema=getattr(info, "payload_schema", None) or {},
    )


def _is_empty(value: Any) -> bool:
    return value is None or value == {}


def create_collection_from_schema(
    client: Any,
    collection_name: str,
    schema: CollectionSchema,
    *,
    recreate: bool = False,
) -> None:
    kwargs: dict[str, Any] = {"collection_name": collection_name}
    if not _is_empty(schema.vectors_config):
        kwargs["vectors_config"] = schema.vectors_config
    if not _is_empty(schema.sparse_vectors_config):
        kwargs["sparse_vectors_config"] = schema.sparse_vectors_config
    # VectorParams already carry vector-level settings such as distance,
    # multivector comparison, on-disk storage and binary quantization. We avoid
    # replaying full optimizer/HNSW configs from CollectionInfo because Qdrant
    # server create_collection expects diff-style config objects and local-mode
    # clients may return full config objects across versions. Defaults are safer
    # and keep the semantic vector schema intact.
    if schema.on_disk_payload is not None:
        kwargs["on_disk_payload"] = schema.on_disk_payload

    if recreate:
        client.recreate_collection(**kwargs)
    else:
        client.create_collection(**kwargs)


def _payload_field_schema(field_info: Any) -> Any:
    for attr in ("data_type", "schema", "field_schema", "params"):
        value = getattr(field_info, attr, None)
        if value is not None:
            return value
    return field_info


def ensure_payload_indexes(client: Any, collection_name: str, payload_schema: dict[str, Any] | None) -> list[str]:
    created: list[str] = []
    if not payload_schema:
        return created
    for field_name, field_info in payload_schema.items():
        field_schema = _payload_field_schema(field_info)
        try:
            client.create_payload_index(
                collection_name=collection_name,
                field_name=field_name,
                field_schema=field_schema,
            )
            created.append(field_name)
        except Exception as exc:  # Qdrant versions differ in duplicate-index errors.
            message = str(exc).lower()
            if "already" in message and "exist" in message:
                continue
            if "exists" in message:
                continue
            raise
    return created
