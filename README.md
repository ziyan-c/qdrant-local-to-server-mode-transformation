# qdrant-local-to-server-mode-transformation

A small, focused migration tool for converting a Qdrant Python local-mode database into a Docker-hosted Qdrant server deployment.

The key rule is important:

```text
Do not mount a QdrantClient(path=...) local-mode directory as /qdrant/storage.
```

Instead, keep the local database as a read-only source, start a clean Qdrant server, then copy collection schema, vectors, sparse vectors, multivectors and payloads through the Qdrant client API.

## Repository Layout

```text
.local -> private Google Drive folder
.local.example/qdrant.env       public example config
docker-compose.yml              Qdrant server container
scripts/qdrant-server.sh         legacy compose wrapper; CLI server commands are preferred
src/qdrant_local_to_server/      migration CLI package
```

Recommended CPU server layout:

```text
/opt/qdrant-server/storage       Docker Qdrant server storage
/opt/qdrant-server/snapshots     Docker Qdrant snapshots
/opt/rag-flow/qdrant-local-db/technical-manual-db
                                 source local-mode DB copied from GPU server
```

## Configuration

Public example:

```bash
.local.example/qdrant.env
```

Private runtime config:

```bash
.local/qdrant.env
```

On the development machine, `.local` is a symlink to the private Google Drive folder. On a server, either copy `.local.example` and edit it, or provide `QDRANT_ENV_FILE=/path/to/qdrant.env`.

Important variables:

| Variable | Meaning |
|---|---|
| `QDRANT_STORAGE_DIR` | Persistent Docker Qdrant server storage, usually `/opt/qdrant-server/storage`. |
| `QDRANT_SNAPSHOTS_DIR` | Optional snapshot directory, usually `/opt/qdrant-server/snapshots`. |
| `SOURCE_QDRANT_LOCAL_PATH` | Existing local-mode DB, for example `/opt/rag-flow/qdrant-local-db/technical-manual-db`. |
| `SOURCE_COLLECTION` | Source collection name, for example `technical-manuals`. |
| `TARGET_QDRANT_URL` | Docker/server-mode Qdrant URL, usually `http://127.0.0.1:6333`. |
| `TARGET_COLLECTION` | Target collection name. Keep it equal to source unless renaming intentionally. |
| `MIGRATION_BATCH_SIZE` | Number of points copied per scroll/upsert batch. |
| `MIGRATION_RECREATE` | `1` means drop/recreate target collection during migration. |

## Start Qdrant Docker Server

The unified CLI can manage the Docker server directly:

```bash
qdrant-local-to-server server up
qdrant-local-to-server server ps
qdrant-local-to-server server logs --tail 100
qdrant-local-to-server server down
```

For a dry run:

```bash
qdrant-local-to-server server up --dry-run
```

The old shell wrapper still works, but it is now just a fallback for environments where the Python CLI has not been installed yet:

```bash
./scripts/qdrant-server.sh up -d
```

By default the server binds to localhost only:

```text
127.0.0.1:6333
127.0.0.1:6334
```

That is deliberate. Expose it through SSH tunnel, reverse proxy or private network only when needed.

## Install the CLI

From this repository:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -U pip
pip install -e .
```

Then the CLI is available as:

```bash
qdrant-local-to-server --help
qdrant-local-to-server server --help
```

## Inspect the Source Local DB

```bash
qdrant-local-to-server inspect-local \
  --env-file .local/qdrant.env
```

Expected for the RAG-Flow technical manual DB:

```text
collection: technical-manuals
vectors: chunk-text-dense, page-image-colpali
sparse vectors: chunk-text-sparse
```

## Inspect the Target Server

```bash
qdrant-local-to-server inspect-server \
  --env-file .local/qdrant.env
```

If the target collection does not exist yet, start with migration.

## Dry Run Migration

```bash
qdrant-local-to-server migrate \
  --env-file .local/qdrant.env \
  --dry-run
```

This checks source schema and target status without writing points.

## Run Migration

For a fresh target server:

```bash
qdrant-local-to-server migrate \
  --env-file .local/qdrant.env
```

To replace an existing target collection:

```bash
qdrant-local-to-server migrate \
  --env-file .local/qdrant.env \
  --recreate
```

The tool copies:

- collection schema
- dense vectors
- sparse vectors
- multivectors
- payloads
- payload indexes, best effort across Qdrant client versions

For RAG-Flow, this preserves:

```text
chunk-text-dense
chunk-text-sparse
page-image-colpali
```

Even if the CPU server uses text-only retrieval, preserving `page-image-colpali` keeps the database complete for future visual retrieval.

## Verify Migration

```bash
qdrant-local-to-server verify \
  --env-file .local/qdrant.env \
  --sample-size 20
```

Verification checks:

- source and target point counts
- vector names
- sparse vector names
- sample point presence
- sample payload equality

It exits with non-zero status if counts or sampled payloads do not match.

## Suggested CPU Server Flow

```bash
cd /opt/qdrant-local-to-server-mode-transformation
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
qdrant-local-to-server server up
qdrant-local-to-server server ps
qdrant-local-to-server inspect-local --env-file .local/qdrant.env
qdrant-local-to-server migrate --env-file .local/qdrant.env --recreate
qdrant-local-to-server verify --env-file .local/qdrant.env --sample-size 20
```

After verification, RAG-Flow can switch from local mode:

```env
RAG_FLOW_DB_PATH=/opt/rag-flow/qdrant-local-db/technical-manual-db
```

to server mode, once RAG-Flow supports it:

```env
RAG_FLOW_QDRANT_URL=http://127.0.0.1:6333
RAG_FLOW_COLLECTION=technical-manuals
```

## Why This Tool Exists

Qdrant local mode is convenient for experiments, but production services are easier to operate with a long-running Qdrant server process. A Docker server gives cleaner lifecycle management, snapshots, monitoring and separation from the application process.

This tool makes the transition explicit and auditable instead of relying on incompatible file-level storage reuse.
