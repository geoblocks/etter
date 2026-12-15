# etter demo

FastAPI service that parses natural-language geographic queries and resolves them against
PostGIS. It serves the REST API and the OpenLayers frontend from the same container.

The demo is deployed as two images built from `demo/Dockerfile`:

| Image | Target | Purpose |
| --- | --- | --- |
| `etter-demo` | `runtime` | API and static frontend |
| `etter-demo-loader` | `loader` | One-shot PostGIS data loader |

Both images use Python 3.13 and run as UID 10001.

## Runtime image

Build:

```bash
docker build -f demo/Dockerfile --target runtime -t etter-demo .
```

Run:

```bash
docker run --rm -p 8000:8000 \
  -e ETTER_DB_URL=postgresql+psycopg2://user:pass@host:5432/geodata \
  -e LLM_API_KEY=sk-... \
  etter-demo
```

The service listens on port 8000. The container needs no writable filesystem.

Endpoints:

| Path | Purpose |
| --- | --- |
| `GET /healthz` | Liveness. Returns 200 while the process is running. |
| `GET /readyz` | Readiness. Returns 200 only when the database is reachable. |
| `POST /api/query` | Parse a query and return the GeoQuery plus GeoJSON. |
| `POST /api/query/stream` | Same operation as Server-Sent Events. |
| `GET /` | Static frontend. |

`/readyz` returns 503 when the database tables are missing or unreachable. The process stays
alive so that the loader can run without a crash loop.

## Loader image

The loader reads SwissNames3D shapefiles and IGN BD-CARTO GeoPackages, then writes both
datasets to PostGIS. Data files are mounted at runtime and are never copied into the image.

Build:

```bash
docker build -f demo/Dockerfile --target loader -t etter-demo-loader .
```

Run:

```bash
docker run --rm \
  -e ETTER_DB_URL=postgresql+psycopg2://user:pass@host:5432/geodata \
  -e SWISSNAMES3D_PATH=/data \
  -e IGN_BDCARTO_PATH=/data/bdcarto \
  -v "$PWD/data:/data:ro" \
  etter-demo-loader
```

The loader skips tables that already contain rows. Pass `--force` to replace them:

```bash
docker run --rm ... etter-demo-loader --force
```

The loader creates the `postgis` and `pg_trgm` extensions and the configured
schema when the database user has permission to do so.

The loader runs as UID 10001. Mounted datasets must be readable by that UID: files mode 644
and directories mode 755. If a file cannot be read, the loader prints the current UID, the
unreadable path, its mode and owner, and the original error before exiting nonzero. On
Kubernetes, set `fsGroup` or `runAsUser` to match the dataset owner.

For local datasets owned by your user, run the loader with your UID:

```bash
docker run --rm --user "$(id -u):$(id -g)" \
  -e ETTER_DB_URL=postgresql+psycopg2://user:pass@host:5432/geodata \
  -e SWISSNAMES3D_PATH=/data \
  -e IGN_BDCARTO_PATH=/data/bdcarto \
  -v "$PWD/data:/data:ro" \
  etter-demo-loader
```

## Environment variables

Runtime:

| Variable | Default | Description |
| --- | --- | --- |
| `LLM_API_KEY` | required | Provider API key. |
| `LLM_MODEL` | `gpt-6-luna` | Model passed to `init_chat_model`. |
| `LLM_REASONING_EFFORT` | `none` | `reasoning_effort` passed to `init_chat_model`; empty to leave it out, as models before GPT-5 reject it. |
| `LLM_MAX_TOKENS` | `600` | Maximum response tokens. |
| `LLM_TIMEOUT_SECONDS` | `60` | LLM request timeout. |
| `LLM_REQUESTS_PER_SECOND` | `0.5` | Per-process LLM rate limit. |
| `LLM_MAX_BUCKET_SIZE` | `5` | Per-process rate-limit burst size. |
| `ETTER_DB_URL` | required | SQLAlchemy PostGIS connection URL. |
| `DB_SCHEMA` | `public` | Schema that contains both tables. |
| `SWISSNAMES3D_TABLE` | `swissnames3d` | SwissNames3D table name. |
| `IGN_BDCARTO_TABLE` | `ign_bdcarto` | IGN BD-CARTO table name. |
| `CORS_ALLOW_ORIGINS` | empty | Comma-separated origin allowlist. Empty disables CORS. |
| `LOG_LEVEL` | `INFO` | Application log level. |

Loader adds:

| Variable | Default | Description |
| --- | --- | --- |
| `SWISSNAMES3D_PATH` | `data` | SwissNames3D directory or shapefile. |
| `IGN_BDCARTO_PATH` | `data/bdcarto` | IGN BD-CARTO GeoPackage directory. |

The LLM rate limiter is per process. Two replicas allow twice the configured request rate.
Apply a global limit at the ingress or switch to a shared limiter when running multiple
replicas.

## Local Docker Compose

`docker-compose.yml` is a development convenience. It starts PostGIS and the API. The loader
is behind the `seed` profile.

```bash
cd demo
cp .env.example .env
# set LLM_API_KEY and POSTGRES_* in .env

docker compose --profile seed run --build --rm --user "$(id -u):$(id -g)" data-loader
docker compose up --build
```

The API is available at http://localhost:8000.

## Data model

Both tables use the same schema:

```sql
CREATE TABLE public.swissnames3d (
    id   TEXT,
    name TEXT NOT NULL,
    type TEXT,
    geom GEOMETRY(Geometry, 4326)
);

CREATE TABLE public.ign_bdcarto (
    id   TEXT,
    name TEXT NOT NULL,
    type TEXT,
    geom GEOMETRY(Geometry, 4326)
);
```

Geometries are stored in WGS84.

## Scope

The production demo exposes REST and the static frontend only. The native MCP endpoint and
the `etter-mcp-app` TypeScript proxy are not part of either image.
