#!/usr/bin/env python3
"""
Load SwissNames3D and IGN BD-CARTO geodata into a PostGIS database.

Raw dataset type values are stored as-is so that a PostGISDataSource with the
appropriate type_map (OBJEKTART_TYPE_MAP / IGN_BDCARTO_TYPE_MAP) can translate
them at query time.

Schema written to PostGIS:
    id TEXT, name TEXT, type TEXT, geom GEOMETRY(4326)

Usage::

    python scripts/load_data_postgis.py
    python scripts/load_data_postgis.py --force

Environment variables:

    ETTER_DB_URL          SQLAlchemy connection URL (required).
                          e.g. postgresql+psycopg2://user:pass@host:5432/db
    SWISSNAMES3D_PATH     Path to the SwissNames3D data directory or shapefile.
                          Default: data/
    IGN_BDCARTO_PATH      Path to the IGN BD-CARTO directory of .gpkg files.
                          Default: data/bdcarto
    SWISSNAMES3D_TABLE    Target table name for SwissNames3D.
                          Default: swissnames3d
    IGN_BDCARTO_TABLE     Target table name for IGN BD-CARTO.
                          Default: ign_bdcarto
    DB_SCHEMA             PostgreSQL schema for both tables.
                          Default: public
"""

import argparse
import os
import re
import stat
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
from pyogrio.errors import DataSourceError
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import ProgrammingError

from etter.datasources.ign_bdcarto import _LAYER_CONFIGS, _NAME_COL, _TYPE_COL, IGNBDCartoSource
from etter.datasources.swissnames3d import SwissNames3DSource
from etter.datasources.text import sql_folded_name

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

DB_URL = os.environ.get("ETTER_DB_URL")
SWISSNAMES3D_PATH = Path(os.environ.get("SWISSNAMES3D_PATH", "data"))
IGN_BDCARTO_PATH = Path(os.environ.get("IGN_BDCARTO_PATH", "data/bdcarto"))
SWISSNAMES3D_TABLE = os.environ.get("SWISSNAMES3D_TABLE", "swissnames3d")
IGN_BDCARTO_TABLE = os.environ.get("IGN_BDCARTO_TABLE", "ign_bdcarto")
DB_SCHEMA = os.environ.get("DB_SCHEMA", "public")


def _validate_identifier(value: str, label: str) -> str:
    if not _IDENTIFIER.match(value):
        raise ValueError(f"Invalid {label}: {value!r}")
    return value


def _table_has_rows(engine: Engine, schema: str, table: str) -> bool:
    try:
        with engine.connect() as connection:
            result = connection.execute(text(f"SELECT 1 FROM {schema}.{table} LIMIT 1"))  # noqa: S608
            return result.first() is not None
    except ProgrammingError:
        return False


def _extension_installed(engine: Engine, name: str) -> bool:
    with engine.connect() as connection:
        return (
            connection.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = :name"),
                {"name": name},
            ).first()
            is not None
        )


def _schema_installed(engine: Engine, schema: str) -> bool:
    with engine.connect() as connection:
        return (
            connection.execute(
                text("SELECT 1 FROM pg_namespace WHERE nspname = :schema"),
                {"schema": schema},
            ).first()
            is not None
        )


def _ensure_database(engine: Engine, schema: str) -> None:
    if not _schema_installed(engine, schema):
        try:
            with engine.begin() as connection:
                connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))  # noqa: S608
        except Exception as exc:
            raise RuntimeError(
                f"Schema {schema!r} does not exist and could not be created. Ask a database administrator to create it."
            ) from exc

    for extension, required in (("postgis", True), ("pg_trgm", False)):
        if _extension_installed(engine, extension):
            continue

        try:
            with engine.begin() as connection:
                connection.execute(text(f"CREATE EXTENSION IF NOT EXISTS {extension}"))
        except Exception as exc:
            if required:
                raise RuntimeError(
                    f"Required extension {extension!r} is not installed. Ask a database administrator to install it."
                ) from exc
            print(f"WARNING: could not enable {extension}: {exc}", file=sys.stderr)


def _first_unreadable(path: Path) -> Path | None:
    if path.is_file():
        return None if os.access(path, os.R_OK) else path
    try:
        for candidate in path.rglob("*"):
            if candidate.is_file() and not os.access(candidate, os.R_OK):
                return candidate
    except OSError:
        return path
    return None


def _load_source(source: SwissNames3DSource | IGNBDCartoSource, label: str, path: Path) -> None:
    try:
        source._ensure_loaded()
    except (DataSourceError, OSError) as exc:
        print(f"ERROR: failed to load {label} data at {path}", file=sys.stderr)
        print(f"  current uid={os.getuid()} gid={os.getgid()}", file=sys.stderr)
        unreadable = _first_unreadable(path)
        if unreadable is not None:
            try:
                file_stat = unreadable.stat()
            except OSError:
                file_stat = None
            if file_stat is not None:
                mode = stat.S_IMODE(file_stat.st_mode)
                print(
                    f"  unreadable file: {unreadable} mode={oct(mode)} owner={file_stat.st_uid}:{file_stat.st_gid}",
                    file=sys.stderr,
                )
        print(
            "  If this is a permissions error: mounted data must be readable by the loader UID. "
            "Use files mode 644 and directories 755. "
            "On Kubernetes set fsGroup or runAsUser to match the data owner.",
            file=sys.stderr,
        )
        print(f"  original error: {exc}", file=sys.stderr)
        raise


def _write_to_postgis(gdf: gpd.GeoDataFrame, engine: Engine, table: str, schema: str) -> None:
    gdf.to_postgis(table, engine, schema=schema, if_exists="replace", index=False)
    with engine.begin() as connection:
        connection.execute(text(f"ALTER TABLE {schema}.{table} RENAME COLUMN geometry TO geom"))  # noqa: S608
        # PostGISDataSource compares the folded name: without these indexes every search scans the table.
        folded = sql_folded_name("name")
        connection.execute(text(f"CREATE INDEX ON {schema}.{table} (({folded}))"))  # noqa: S608
        if _extension_installed(engine, "pg_trgm"):
            connection.execute(text(f"CREATE INDEX ON {schema}.{table} USING gin (({folded}) gin_trgm_ops)"))  # noqa: S608
        # An expression index has no statistics until the table is analysed: the planner would
        # take every folded name to match 0.5% of the rows.
        connection.execute(text(f"ANALYZE {schema}.{table}"))  # noqa: S608
    print(f"  Written {len(gdf):,} rows to {schema}.{table}")


def load_swissnames3d(engine: Engine, schema: str, table: str, force: bool) -> bool:
    print(f"\nLoading SwissNames3D from {SWISSNAMES3D_PATH} ...")

    if not force and _table_has_rows(engine, schema, table):
        print(f"  SKIP: {schema}.{table} already contains rows (use --force to reload)")
        return True
    if not SWISSNAMES3D_PATH.exists():
        print(f"  ERROR: path not found ({SWISSNAMES3D_PATH})", file=sys.stderr)
        return False

    source = SwissNames3DSource(SWISSNAMES3D_PATH)
    _load_source(source, "SwissNames3D", SWISSNAMES3D_PATH)
    raw = source._gdf
    assert raw is not None

    print(f"  Loaded {len(raw):,} features, reprojecting to EPSG:4326 ...")
    raw = raw.to_crs("EPSG:4326")

    name_col = source._detect_name_column()
    type_col = source._detect_type_column()
    id_col = source._detect_id_column()

    ids = raw[id_col].astype(str) if id_col else pd.Series([str(i) for i in raw.index], index=raw.index)
    names = raw[name_col].astype(str)
    types = raw[type_col].astype(str) if type_col else pd.Series(["unknown"] * len(raw), index=raw.index)

    out = gpd.GeoDataFrame({"id": ids, "name": names, "type": types}, geometry=raw.geometry, crs="EPSG:4326")
    out = gpd.GeoDataFrame(out[out["name"].str.strip() != ""], crs="EPSG:4326")
    _write_to_postgis(out, engine, table, schema)
    return True


def load_ign_bdcarto(engine: Engine, schema: str, table: str, force: bool) -> None:
    print(f"\nLoading IGN BD-CARTO from {IGN_BDCARTO_PATH} ...")

    if not force and _table_has_rows(engine, schema, table):
        print(f"  SKIP: {schema}.{table} already contains rows (use --force to reload)")
        return
    if not IGN_BDCARTO_PATH.exists():
        print(f"  SKIP: optional path not found ({IGN_BDCARTO_PATH})")
        return

    source = IGNBDCartoSource(IGN_BDCARTO_PATH)
    _load_source(source, "IGN BD-CARTO", IGN_BDCARTO_PATH)
    raw = source._gdf
    assert raw is not None

    print(f"  Loaded {len(raw):,} features ...")

    def _raw_type(row: pd.Series) -> str:
        layer = row.get("_layer")
        config = _LAYER_CONFIGS.get(layer, {}) if layer else {}
        if config.get("type_map"):
            type_col: str = config["type_col"]
            value = row.get(type_col)
            return str(value) if pd.notna(value) else "unknown"

        value = row.get(_TYPE_COL)
        return str(value) if pd.notna(value) else "unknown"

    id_col = "cleabs" if "cleabs" in raw.columns else None
    ids = raw[id_col].astype(str) if id_col else pd.Series([str(i) for i in raw.index], index=raw.index)
    types = raw.apply(_raw_type, axis=1)

    out = gpd.GeoDataFrame(
        {"id": ids, "name": raw[_NAME_COL].astype(str), "type": types},
        geometry=raw.geometry,
        crs="EPSG:4326",
    )
    out = gpd.GeoDataFrame(out[out["name"].str.strip() != ""], crs="EPSG:4326")
    _write_to_postgis(out, engine, table, schema)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load SwissNames3D and IGN BD-CARTO into PostGIS.")
    parser.add_argument("--force", action="store_true", help="Reload tables even when they already contain rows.")
    args = parser.parse_args()

    if not DB_URL:
        print("ERROR: ETTER_DB_URL environment variable is required.", file=sys.stderr)
        print(
            "Example: export ETTER_DB_URL=postgresql+psycopg2://user:pass@localhost:5432/geodata",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        schema = _validate_identifier(DB_SCHEMA, "schema")
        swissnames_table = _validate_identifier(SWISSNAMES3D_TABLE, "SwissNames3D table")
        ign_table = _validate_identifier(IGN_BDCARTO_TABLE, "IGN BD-CARTO table")
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Connecting to database: {DB_URL.split('@')[-1]}")
    engine = create_engine(DB_URL, pool_pre_ping=True)
    try:
        _ensure_database(engine, schema)
        swissnames_loaded = load_swissnames3d(engine, schema, swissnames_table, args.force)
        load_ign_bdcarto(engine, schema, ign_table, args.force)
    finally:
        engine.dispose()

    if not swissnames_loaded:
        print("\nData loading incomplete: SwissNames3D was not loaded.", file=sys.stderr)
        sys.exit(1)

    print("\nData loading complete.")


if __name__ == "__main__":
    main()
