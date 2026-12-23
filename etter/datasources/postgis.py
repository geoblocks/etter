"""
PostGIS data source implementation.

Generic datasource backed by any PostGIS-enabled PostgreSQL table.  The
table may store native dataset-specific type values (e.g. SwissNames3D's
``"See"``, ``"Berg"``) or already-normalized etter type names (e.g.
``"lake"``, ``"mountain"``).

When native values are stored, pass a ``type_map`` mapping normalized etter
type names to lists of raw column values, the same format as
``SWISSNAMES3D_TYPE_MAP``.  The datasource then translates
in both directions: raw → normalized for output, normalized → raw for SQL
type filters.

The datasource is DB-agnostic: the caller provides a SQLAlchemy Engine, an
AsyncEngine or a connection URL string.  No specific driver is bundled — the
user installs the driver they need (psycopg2, psycopg, asyncpg, …) and
encodes it in the URL (e.g. ``postgresql+psycopg2://...``).  On an AsyncEngine
the datasource is searched with ``asearch``.

Requires the optional ``[postgis]`` extras:
    pip install etter[postgis]
which pulls in ``sqlalchemy``.
"""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from geojson import Feature

from ..geometry_format import parse_geometry
from ..models import GeometryFormat
from .location_types import (
    TypeMap,
    format_features,
    get_hinted_types,
    make_feature,
    mark_type_hint_ignored,
    merge_segments,
)
from .text import normalize_name, sql_folded_name

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    # Only for type-checking; not imported at runtime to keep the base package
    # free of SQLAlchemy as a hard dependency.
    import types

    from sqlalchemy import Engine
    from sqlalchemy.engine import Connection, Row
    from sqlalchemy.ext.asyncio import AsyncEngine


def _require_sqlalchemy() -> types.ModuleType:
    """Import sqlalchemy, raising a clear error if it is not installed."""
    try:
        import sqlalchemy  # noqa: PLC0415

        return sqlalchemy
    except ImportError as exc:
        raise ImportError(
            "SQLAlchemy is required for PostGISDataSource. Install it with: pip install etter[postgis]"
        ) from exc


class PostGISDataSource:
    """
    Geographic data source backed by a PostGIS table.

    The table must expose at minimum a name column, a geometry column, and
    optionally a type column. The expected schema is:

    .. code-block:: sql

        CREATE TABLE <table> (
            id      TEXT PRIMARY KEY,
            name    TEXT NOT NULL,
            type    TEXT,
            geom    GEOMETRY(Geometry, 4326)
        );

    The ``type`` column may store either:

    - **Raw dataset values** (e.g. ``"See"``, ``"Berg"`` for SwissNames3D),
      pass ``type_map`` so the datasource can translate between raw values and
      the normalized etter type names.
    - **Already-normalized values** (e.g. ``"lake"``, ``"mountain"``),
      leave ``type_map=None`` (default).

    Geometries must be in WGS84 (EPSG:4326) or supply ``crs`` for on-the-fly
    reprojection.

    Args:
        connection: A SQLAlchemy :class:`~sqlalchemy.engine.Engine`, a
            :class:`~sqlalchemy.ext.asyncio.AsyncEngine`, **or** a connection URL string
            (e.g. ``"postgresql+psycopg2://user:pass@host/db"``). When a string is provided
            a sync engine is created internally. On an AsyncEngine the datasource is searched
            with ``asearch`` only, and the table is checked on the first search rather than here.
        table: Fully-qualified table name, e.g. ``"public.swissnames3d"``.
        name_column: Column used for name-based search (default ``"name"``).
        type_column: Column used for type filtering.  Pass ``None`` to disable
            type filtering (default ``"type"``).
        geometry_column: PostGIS geometry column (default ``"geom"``).
        id_column: Primary-key column (default ``"id"``).
        crs: CRS of the stored geometries as an EPSG string.  Defaults to
            ``"EPSG:4326"`` (no reprojection).
        type_map: Optional mapping from **normalized etter type names** to
            **lists of raw type column values** present in the database.
            This is the same format as ``SWISSNAMES3D_TYPE_MAP``,
            ``SWISSBOUNDARIES3D_TYPE_MAP`` and ``IGN_BDCARTO_TYPE_MAP``, so they
            can be passed directly::

                from etter.datasources import SWISSNAMES3D_TYPE_MAP
                source = PostGISDataSource(
                    engine,
                    table="public.swissnames3d",
                    type_map=SWISSNAMES3D_TYPE_MAP,
                )

            When ``type_map`` is provided the datasource:

            - Translates raw DB values → normalized types in returned features.
            - Translates user type hints → raw DB values in SQL ``WHERE`` clauses.
            - Returns normalized type names from ``get_available_types()``.

            When ``None`` (default) the stored values are used as-is.
        fuzzy_threshold: Minimum ``pg_trgm`` similarity score (0-1) used for
            fuzzy fallback search when no exact ``ILIKE`` match is found.

    Requires PostgreSQL 13 or later on a UTF8 database: names are folded with ``normalize()``.

    .. note::
        Every step compares the name folded by ``sql_folded_name()``, an index on the bare
        name column is not used. For large tables, index the folded name: a B-tree serves the
        exact step, a trigram index the fuzzy and substring steps::

            from etter.datasources.text import sql_folded_name

            folded = sql_folded_name("name")
            print(f"CREATE INDEX ON <table> (({folded}));")
            print(f"CREATE INDEX ON <table> USING gin (({folded}) gin_trgm_ops);")
            print("ANALYZE <table>;")

        Without them every step scans the table, folding each name. ``ANALYZE`` gathers the
        indexes' statistics, which the planner has none of until then.

    Example: unmodified SwissNames3D table::

        from sqlalchemy import create_engine
        from etter.datasources import SWISSNAMES3D_TYPE_MAP, PostGISDataSource

        engine = create_engine(...)
        source = PostGISDataSource(
            engine,
            table="public.swissnames3d",
            type_map=SWISSNAMES3D_TYPE_MAP,
        )
        results = source.search("Lac Léman", type="lake")
    """

    def __init__(
        self,
        connection: str | Engine | AsyncEngine,
        table: str,
        name_column: str = "name",
        type_column: str | None = "type",
        geometry_column: str = "geom",
        id_column: str = "id",
        crs: str = "EPSG:4326",
        type_map: TypeMap | None = None,
        fuzzy_threshold: float = 0.65,
    ) -> None:
        sa = _require_sqlalchemy()
        from sqlalchemy.ext.asyncio import AsyncEngine  # noqa: PLC0415

        self._engine: Engine | None = None
        self._async_engine: AsyncEngine | None = None
        if isinstance(connection, str):
            self._engine = sa.create_engine(connection)
        elif isinstance(connection, AsyncEngine):
            self._async_engine = connection
        else:
            self._engine = connection

        self._table = table
        self._name_col = name_column
        self._type_col = type_column
        self._geom_col = geometry_column
        self._id_col = id_column
        self._crs = crs
        self._fuzzy_threshold = fuzzy_threshold

        # Build bidirectional lookup structures from the user-supplied map.
        if type_map:
            self._normalized_to_raw: dict[str, list[str]] = {k: list(v) for k, v in type_map.items()}
            self._raw_to_normalized: dict[str, str] = {
                raw: normalized for normalized, raws in type_map.items() for raw in raws
            }
        else:
            self._normalized_to_raw = {}
            self._raw_to_normalized = {}

        # Set by the table check, None until then: in __init__ on a sync engine, on the first
        # asearch on an async one.
        self._trgm_available: bool | None = None
        if self._engine is not None:
            with self._get_connection() as conn:
                self._check_table(conn)

    def _get_connection(self) -> Connection:
        """Return a SQLAlchemy connection from the sync engine."""
        if self._engine is None:
            raise TypeError("This PostGISDataSource is built on an AsyncEngine: only asearch is available")
        return self._engine.connect()

    def _check_table(self, conn: Connection) -> None:
        """Check the table is readable and the server can fold names, and record whether pg_trgm is installed."""
        sa = _require_sqlalchemy()
        try:
            conn.execute(sa.text(f"SELECT 1 FROM {self._table} LIMIT 1"))  # noqa: S608
            version, encoding, trgm_available = conn.execute(
                sa.text(
                    "SELECT current_setting('server_version_num')::int, current_setting('server_encoding'),"
                    " EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm')"
                )
            ).one()
        except Exception as exc:
            raise ValueError(f"Failed to connect to database or access table {self._table!r}") from exc
        # Names are folded with normalize(), which needs both.
        if version < 130000 or encoding != "UTF8":
            raise ValueError(
                f"PostGISDataSource needs PostgreSQL 13 or later on a UTF8 database, not {version} {encoding}"
            )
        self._trgm_available = trgm_available

    def _normalize_type(self, raw_type: str | None) -> str | None:
        """Translate a raw DB type value to its normalized etter name.

        If no type_map was supplied the value is returned unchanged.
        """
        if raw_type is None:
            return None
        return self._raw_to_normalized.get(raw_type, raw_type)

    def _row_to_feature(self, row: Row) -> Feature:
        """Convert a SQLAlchemy Row to a Feature holding its shapely geometry."""
        feature_id = str(row.id)
        name = str(row.name)
        raw_type = getattr(row, "type", None)
        normalized_type = self._normalize_type(raw_type)

        properties: dict[str, Any] = {
            "name": name,
            "type": normalized_type,
            "confidence": 1.0,
        }

        geometry = parse_geometry(row.geometry) if row.geometry is not None else None
        return make_feature(geometry, properties, feature_id)

    def _build_select_columns(self) -> str:
        """
        Build the SELECT column list as a SQL fragment.

        The geometry is selected as WKB, whatever the format asked for: parsing it is much
        faster than parsing GeoJSON on a large outline, and it is less than half the size.
        """
        type_expr = f", {self._type_col} AS type" if self._type_col else ", NULL AS type"
        geom = self._geom_col
        if self._crs.upper() != "EPSG:4326":
            geom = f"ST_Transform({geom}, 4326)"
        geom_expr = f", ST_AsBinary({geom}) AS geometry"
        # The search steps order by the id and name aliases.
        return f"{self._id_col} AS id, {self._name_col} AS name{type_expr}{geom_expr}"

    def search(
        self,
        name: str,
        type: str | None = None,
        max_results: int = 10,
        geometry_format: GeometryFormat = "geojson",
    ) -> list[Feature]:
        """
        Search for geographic features by name.

        Uses a three-step cascade, stopping as soon as any step returns results:

        1. **Normalized exact match**. When no feature of that name has the hinted
           type: the features of the hinted type whose name contains all its words,
           else the exact match without the type filter
        2. **pg_trgm fuzzy** (pg_trgm extension required)
        3. **ILIKE substring**

        Each step returns the closest names first.

        ``merge_segments`` is applied after all rows are fetched so that
        multi-segment linestrings (rivers, roads) are merged before the
        ``max_results`` cap is applied.

        On an AsyncEngine, use :meth:`asearch`: this method raises ``TypeError``.

        Args:
            name: Location name to search for.
            type: Optional type hint for filtering results. Features returned by
                  step 1 without the type filter are marked ``type_hint_ignored``.
            max_results: Maximum number of results to return.
            geometry_format: Format of the features' geometries: "geojson" (default), "wkt",
                "wkb" (hex-encoded) or "shapely".

        Returns:
            List of matching Feature dicts in WGS84.
        """
        args = self._step_args(name, type, max_results)
        features: list[Feature] = []
        for step in self._steps():
            with self._get_connection() as conn:
                features = step(conn, *args)
            if features:
                break
        return format_features(merge_segments(features)[:max_results], geometry_format)

    async def asearch(
        self,
        name: str,
        type: str | None = None,
        max_results: int = 10,
        geometry_format: GeometryFormat = "geojson",
    ) -> list[Feature]:
        """
        Async counterpart to :meth:`search`, with the same arguments and results.

        On an AsyncEngine the queries run without blocking the event loop, and the first call
        checks the table as ``__init__`` does on a sync engine. On a sync engine :meth:`search`
        runs in a worker thread.
        """
        if self._async_engine is None:
            return await asyncio.to_thread(self.search, name, type, max_results, geometry_format)
        if self._trgm_available is None:
            async with self._async_engine.connect() as conn:
                await conn.run_sync(self._check_table)
        args = self._step_args(name, type, max_results)
        features: list[Feature] = []
        for step in self._steps():
            async with self._async_engine.connect() as conn:
                # The steps are sync: run_sync gives them the async connection's sync face.
                features = await conn.run_sync(step, *args)
            if features:
                break
        return format_features(merge_segments(features)[:max_results], geometry_format)

    def _steps(self) -> tuple[Callable[..., list[Feature]], ...]:
        """Return the search steps in order: the first that finds features ends the search."""
        return (self._search_exact, self._search_fuzzy, self._search_ilike)

    def _step_args(self, name: str, type: str | None, max_results: int) -> tuple[Any, ...]:
        """Return the arguments of each search step, after the connection."""
        sa = _require_sqlalchemy()
        cols = self._build_select_columns()

        # Resolve type filter to the raw DB values to use in the SQL WHERE clause.
        type_filter_values: list[str] | None = None
        if type is not None and self._type_col is not None:
            concrete_types = get_hinted_types(type)
            if self._normalized_to_raw:
                raw_values: list[str] = []
                for t in concrete_types:
                    raw_values.extend(self._normalized_to_raw.get(t, [t]))
                type_filter_values = raw_values if raw_values else concrete_types
            else:
                type_filter_values = concrete_types

        # Fetch more rows than requested so that merge_segments has the full
        # set of segments to work with.  Without this, a SQL LIMIT applied
        # *before* merging would only return a partial set of linestring
        # segments, producing incorrect / truncated geometries.
        # We cap the internal limit at 2000 to avoid unbounded queries.
        internal_limit = min(max(max_results * 20, 100), 2000)
        return sa, cols, name, type_filter_values, internal_limit

    def _type_filter_sql(self, values: list[str] | None) -> tuple[str, dict[str, Any]]:
        """Return a WHERE clause fragment and bind params for type filtering."""
        if not values or self._type_col is None:
            return "", {}
        placeholders = ", ".join(f":type_{i}" for i in range(len(values)))
        clause = f" AND {self._type_col} IN ({placeholders})"
        params = {f"type_{i}": v for i, v in enumerate(values)}
        return clause, params

    def _search_exact(
        self,
        conn: Connection,
        sa: types.ModuleType,
        cols: str,
        name: str,
        type_filter: list[str] | None,
        fetch_limit: int,
    ) -> list[Feature]:
        """
        Exact name search, with the type as a hint.

        When no feature of that name has the hinted type: a name of the hinted type containing
        the query ("Lac de Neuchâtel" for "Neuchâtel" as a lake), else the exact names of any
        type, marked ("Emmental" guessed as a region is a valley). Both beat a fuzzy match of the
        hinted type, which is likely another place.
        """
        features = self._search_normalized(conn, sa, cols, name, type_filter, fetch_limit)
        # Not after a failed query (None): it says nothing of the types, and aborted the transaction.
        if features is None:
            return []
        if features or not type_filter:
            return features
        exact_any_type = self._search_normalized(conn, sa, cols, name, None, fetch_limit)
        if not exact_any_type:
            return []
        features = self._search_containing(conn, sa, cols, name, type_filter, fetch_limit)
        if features is None:
            return []
        if not features:
            features = exact_any_type
            mark_type_hint_ignored(features)
        return features

    def _search_containing(
        self,
        conn: Connection,
        sa: types.ModuleType,
        cols: str,
        name: str,
        type_filter: list[str] | None,
        fetch_limit: int,
    ) -> list[Feature] | None:
        """
        Search the names that contain every word of the query, as the in-memory sources do.

        By whole words, not by substring: "Au" is not in "Aubonne". The shortest names come first.

        Returns None when the query failed, an empty list when it matched nothing.
        """
        type_clause, type_params = self._type_filter_sql(type_filter)
        words = dict(enumerate(normalize_name(name).split()))
        name_words = f"regexp_split_to_array({sql_folded_name(self._name_col)}, '\\s+')"
        word_clause = " AND ".join(f":word_{i} = ANY({name_words})" for i in words)
        sql = sa.text(f"""
            SELECT {cols} FROM {self._table}
            WHERE {word_clause}{type_clause}
            ORDER BY length({self._name_col}), name, id
            LIMIT :limit
        """)  # noqa: S608
        params: dict[str, Any] = {
            **{f"word_{i}": word for i, word in words.items()},
            "limit": fetch_limit,
            **type_params,
        }
        try:
            result = conn.execute(sql, params)
            return [self._row_to_feature(row) for row in result]
        except Exception:
            logger.exception("Containing-name search failed for %r", name)
            return None

    def _search_normalized(
        self,
        conn: Connection,
        sa: types.ModuleType,
        cols: str,
        name: str,
        type_filter: list[str] | None,
        fetch_limit: int,
    ) -> list[Feature] | None:
        """
        Exact accent- and case-insensitive search.

        The query is normalized in Python (``normalize_name``), the stored name folded the same
        way in SQL (``sql_folded_name``). The names written as the query come first.

        Returns None when the query failed, an empty list when it matched nothing.
        """
        type_clause, type_params = self._type_filter_sql(type_filter)
        sql = sa.text(f"""
            SELECT {cols} FROM {self._table}
            WHERE {sql_folded_name(self._name_col)} = :query{type_clause}
            ORDER BY ({self._name_col} = :name) DESC, name, id
            LIMIT :limit
        """)  # noqa: S608
        params: dict[str, Any] = {
            "query": normalize_name(name),
            # Composed, as names are stored: a pasted query may be decomposed.
            "name": unicodedata.normalize("NFC", name.strip()),
            "limit": fetch_limit,
            **type_params,
        }
        try:
            result = conn.execute(sql, params)
            return [self._row_to_feature(row) for row in result]
        except Exception:
            logger.exception("Normalized search failed for %r", name)
            return None

    def _search_ilike(
        self,
        conn: Connection,
        sa: types.ModuleType,
        cols: str,
        name: str,
        type_filter: list[str] | None,
        fetch_limit: int,
    ) -> list[Feature]:
        """Case- and accent-insensitive substring fallback using ``ILIKE '%name%'``.

        The stored name and the pattern are folded alike, so that e.g. ``"Rhone"`` matches
        ``"Rhône"``. The shortest names, which hold the least besides the query, come first.
        """
        type_clause, type_params = self._type_filter_sql(type_filter)
        # A backslash escapes the wildcards of the query itself: it is LIKE's default escape character.
        pattern = "%" + re.sub(r"([\\%_])", r"\\\1", normalize_name(name)) + "%"
        sql = sa.text(f"""
            SELECT {cols} FROM {self._table}
            WHERE {sql_folded_name(self._name_col)} ILIKE :pattern{type_clause}
            ORDER BY length({self._name_col}), name, id
            LIMIT :limit
        """)  # noqa: S608
        params: dict[str, Any] = {"pattern": pattern, "limit": fetch_limit, **type_params}
        try:
            result = conn.execute(sql, params)
            return [self._row_to_feature(row) for row in result]
        except Exception:
            logger.exception("ILIKE search failed for %r", name)
            return []

    def _search_fuzzy(
        self,
        conn: Connection,
        sa: types.ModuleType,
        cols: str,
        name: str,
        type_filter: list[str] | None,
        fetch_limit: int,
    ) -> list[Feature]:
        """
        Fuzzy fallback using pg_trgm similarity (if extension is available).

        Ordered by the similarity of the query to the closest part of the name, then to the whole
        name: "Rhône" is a whole word of both "Le Rhône" and "Vieux Rhône", and closer to the first.
        """
        if not self._trgm_available:
            logger.warning(
                "pg_trgm extension not available. Fuzzy search disabled. Install it with: CREATE EXTENSION pg_trgm;"
            )
            return []
        normalized_query = normalize_name(name)
        name_expr = sql_folded_name(self._name_col)
        type_clause, type_params = self._type_filter_sql(type_filter)
        # The <% operator, not word_similarity() > threshold: a trigram index serves the operator
        # only. Its threshold is a setting. Set for the session, not the transaction, which an
        # engine in autocommit ends before the query: the rollback that returns the connection
        # to the pool undoes it, but for such an engine.
        sql = sa.text(f"""
            SELECT {cols} FROM {self._table}
            WHERE :query <% {name_expr}{type_clause}
            ORDER BY word_similarity(:query, {name_expr}) DESC, similarity(:query, {name_expr}) DESC,
                name, id
            LIMIT :limit
        """)  # noqa: S608
        params: dict[str, Any] = {"query": normalized_query, "limit": fetch_limit, **type_params}
        try:
            conn.execute(
                sa.text("SELECT set_config('pg_trgm.word_similarity_threshold', :threshold, false)"),
                {"threshold": str(self._fuzzy_threshold)},
            )
            result = conn.execute(sql, params)
            return [self._row_to_feature(row) for row in result]
        except Exception:
            logger.exception("Fuzzy search failed for %r", name)
            return []

    def get_by_id(self, feature_id: str, geometry_format: GeometryFormat = "geojson") -> Feature | None:
        """
        Get a specific feature by its unique identifier.

        Args:
            feature_id: Value of the ``id`` column.
            geometry_format: Format of the feature's geometry, as for ``search``.

        Returns:
            The matching Feature dict, its geometry in ``geometry_format``, or ``None`` if not found.
        """
        sa = _require_sqlalchemy()
        cols = self._build_select_columns()
        sql = sa.text(
            f"SELECT {cols} FROM {self._table} WHERE {self._id_col} = :id LIMIT 1"  # noqa: S608
        )
        with self._get_connection() as conn:
            try:
                result = conn.execute(sql, {"id": feature_id})
                row = result.fetchone()
                return format_features([self._row_to_feature(row)], geometry_format)[0] if row else None
            except Exception:
                logger.exception("get_by_id failed for %r", feature_id)
                return None

    def get_available_types(self) -> list[str]:
        """
        Return the distinct ``type`` values present in the table.

        Returns:
            Sorted list of concrete type strings, or an empty list if the table
            has no type column.
        """
        if self._type_col is None:
            return []
        sa = _require_sqlalchemy()
        sql = sa.text(
            f"SELECT DISTINCT {self._type_col} AS type FROM {self._table} "  # noqa: S608
            f"WHERE {self._type_col} IS NOT NULL ORDER BY 1"
        )
        with self._get_connection() as conn:
            try:
                result = conn.execute(sql)
                raw_types = [row.type for row in result]
            except Exception:
                logger.exception("get_available_types failed")
                return []

        normalized = {self._normalize_type(t) for t in raw_types if t}
        return sorted(t for t in normalized if t)
