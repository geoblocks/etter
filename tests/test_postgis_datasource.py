"""
Integration tests for PostGISDataSource using a real PostGIS container.

Requires Docker to be available and running.  The tests are automatically
skipped when Docker is not accessible so they don't break CI environments
without Docker.

The test suite spins up a ``postgis/postgis:18-3.6`` container, loads a
small set of synthetic GeoJSON features into a PostGIS table via
geopandas.to_postgis(), then exercises the full PostGISDataSource API.
"""

import shutil
import unicodedata

import pytest

# Skip the whole module when Docker is unavailable, before any imports that
# require a running daemon (testcontainers, etc.).

_docker_available = shutil.which("docker") is not None
if _docker_available:
    try:
        import docker as _docker_sdk

        _docker_sdk.from_env().ping()
    except Exception:
        _docker_available = False

if not _docker_available:
    pytest.skip("Docker is not available — skipping PostGIS integration tests", allow_module_level=True)

import geopandas as gpd  # noqa: E402
import pandas as pd  # noqa: E402
from shapely.geometry import Point, Polygon  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402
from testcontainers.postgres import PostgresContainer  # noqa: E402

from etter.datasources import PostGISDataSource  # noqa: E402
from etter.datasources.text import normalize_name, sql_folded_name  # noqa: E402
from etter.geometry_format import parse_geometry  # noqa: E402

# Shared PostGIS container fixture (module-scoped for speed)


POSTGIS_IMAGE = "postgis/postgis:18-3.6"
TABLE_NAME = "public.test_locations"


@pytest.fixture(scope="module")
def postgis_container():
    """Start a PostGIS container for the entire test module."""
    with PostgresContainer(
        image=POSTGIS_IMAGE,
        username="testuser",
        password="testpass",
        dbname="testdb",
    ) as container:
        yield container


@pytest.fixture(scope="module")
def db_engine(postgis_container):
    """Create a SQLAlchemy engine connected to the test container."""
    url = postgis_container.get_connection_url()
    engine = create_engine(url)

    # Enable PostGIS and pg_trgm extensions
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        conn.commit()

    yield engine
    engine.dispose()


@pytest.fixture(scope="module")
def populated_table(db_engine):
    """Load synthetic test data into the PostGIS table."""
    features = [
        {
            "id": "feat-001",
            "name": "Lac Léman",
            "type": "lake",
            "geometry": Polygon([(6.1, 46.2), (6.9, 46.2), (6.9, 46.5), (6.1, 46.5), (6.1, 46.2)]),
        },
        {
            "id": "feat-002",
            "name": "Geneva",
            "type": "city",
            "geometry": Point(6.1432, 46.2044),
        },
        {
            "id": "feat-003",
            "name": "Mont Blanc",
            "type": "peak",
            "geometry": Point(6.8651, 45.8326),
        },
        {
            "id": "feat-004",
            "name": "Rhône",
            "type": "river",
            "geometry": Point(7.3, 46.0),
        },
        {
            "id": "feat-005",
            "name": "La Venoge",
            "type": "river",
            "geometry": Point(6.5, 46.5),
        },
        {
            "id": "feat-006",
            "name": "Zurich",
            "type": "city",
            "geometry": Point(8.5417, 47.3769),
        },
        {
            "id": "feat-007",
            "name": "Morat",
            "type": "city",
            "geometry": Point(7.1178, 46.9283),
        },
        {
            "id": "feat-008",
            "name": "Lac de Morat",
            "type": "lake",
            "geometry": Point(7.0833, 46.9333),
        },
    ]

    gdf = gpd.GeoDataFrame(
        pd.DataFrame([{k: v for k, v in f.items() if k != "geometry"} for f in features]),
        geometry=[f["geometry"] for f in features],
        crs="EPSG:4326",
    )

    gdf.to_postgis(
        "test_locations",
        db_engine,
        schema="public",
        if_exists="replace",
        index=False,
    )

    # Rename geometry column to 'geom' to match PostGISDataSource default
    with db_engine.connect() as conn:
        conn.execute(text("ALTER TABLE public.test_locations RENAME COLUMN geometry TO geom"))
        conn.commit()

    yield TABLE_NAME


@pytest.fixture(scope="module")
def source(db_engine, populated_table):  # noqa: ARG001
    """Create a PostGISDataSource instance backed by the test container."""
    return PostGISDataSource(
        connection=db_engine,
        table=TABLE_NAME,
        name_column="name",
        type_column="type",
        geometry_column="geom",
        id_column="id",
    )


@pytest.fixture(scope="module")
def fuzzy_source(db_engine, populated_table):  # noqa: ARG001
    """Same table, but with a low fuzzy threshold to make fuzzy-only matches robust to test."""
    return PostGISDataSource(
        connection=db_engine,
        table=TABLE_NAME,
        name_column="name",
        type_column="type",
        geometry_column="geom",
        id_column="id",
        fuzzy_threshold=0.5,
    )


def test_search_fuzzy_typo_multiword_name(fuzzy_source):
    """A typo'd query that isn't a substring of the name still matches via pg_trgm fuzzy search.

    Regression test for word_similarity(a, b) argument order: it is not
    symmetric, and treating the (short) query as the "word" searched for
    within the (potentially multi-word) name is required for this to match.
    """
    results = fuzzy_source.search("Venoje")  # typo of "Venoge", not a substring of "La Venoge"
    assert len(results) >= 1
    assert any("Venoge" in r["properties"]["name"] for r in results)


def test_search_exact(source):
    """Exact name returns the expected feature."""
    results = source.search("Geneva")
    assert len(results) >= 1
    names = [r["properties"]["name"] for r in results]
    assert "Geneva" in names


@pytest.mark.parametrize("query", ["Lac Léman", "lac leman", "LAC LÉMAN"])
def test_search_exact_ignores_accents(source, monkeypatch, query):
    """The exact step folds accents on both sides (the test database has no unaccent extension)."""
    monkeypatch.setattr(source, "_search_fuzzy", lambda *_: [])
    monkeypatch.setattr(source, "_search_ilike", lambda *_: [])
    assert [r["properties"]["name"] for r in source.search(query)] == ["Lac Léman"]


@pytest.mark.parametrize("collation", ["C", "default"])
@pytest.mark.parametrize(
    "name",
    [
        "ÉCOLE de l'Hörnli",
        unicodedata.normalize("NFD", "Rhône"),
        " Lac\xa0Léman\t\n",
        "Šibenik",
        "Ĳssel",
        "CŒUVE",
        "ØRESUND",
        "Łódź",
        "Straße",
        "Diyarbakır",
        "L’Abbaye",
        "ÞINGVELLIR",
    ],
)
def test_folded_name_matches_normalize_name(db_engine, collation, name):
    """PostgreSQL folds a name as normalize_name does, also stored decomposed or under a C collation."""
    column = f':name COLLATE "{collation}"'
    with db_engine.connect() as conn:
        folded = conn.execute(text(f"SELECT {sql_folded_name(column)}"), {"name": name}).scalar()
    assert folded == normalize_name(name)


@pytest.mark.parametrize("query", ["Gen_va", "%", "Gen%va"])
def test_search_substring_takes_wildcards_literally(source, monkeypatch, query):
    """A query's % and _ are characters to find in a name, not LIKE wildcards."""
    monkeypatch.setattr(source, "_search_fuzzy", lambda *_: [])
    assert source.search(query) == []


def test_folded_name_indexes(db_engine):
    """The indexes the PostGISDataSource docstring recommends can be built on the folded name."""
    folded = sql_folded_name("name")
    with db_engine.connect() as conn:
        conn.execute(text(f"CREATE INDEX ON {TABLE_NAME} (({folded}))"))
        conn.execute(text(f"CREATE INDEX ON {TABLE_NAME} USING gin (({folded}) gin_trgm_ops)"))
        conn.rollback()


def test_search_case_insensitive(source):
    """ILIKE search is case-insensitive."""
    results = source.search("geneva")
    assert any(r["properties"]["name"] == "Geneva" for r in results)


def test_search_partial_name(source):
    """Partial name match (substring) returns results."""
    results = source.search("Léman")
    assert len(results) >= 1
    assert any("Léman" in r["properties"]["name"] for r in results)


def test_search_with_type_filter(source):
    """Type filter restricts results to matching types."""
    results = source.search("Geneva", type="city")
    assert all(r["properties"]["type"] == "city" for r in results)


def test_search_type_hint_falls_back_on_exact_name(source):
    """A type hint that matches none of the exact-name features is dropped, not applied."""
    results = source.search("Geneva", type="lake")
    assert [r["properties"]["type"] for r in results] == ["city"]
    assert results[0]["properties"]["type_hint_ignored"] is True
    assert "type_hint_ignored" not in source.search("Geneva", type="city")[0]["properties"]


def test_search_type_hint_prefers_a_containing_name_of_the_type(source):
    """A name of the hinted type containing the query beats the exact name of another type."""
    results = source.search("Morat", type="lake")
    assert [(r["properties"]["name"], r["properties"]["type"]) for r in results] == [("Lac de Morat", "lake")]
    assert "type_hint_ignored" not in results[0]["properties"]


def test_search_type_hint_kept_when_exact_query_fails(source, monkeypatch):
    """A failed exact-name query is not read as "no feature of that type": no untyped retry."""
    type_filters = []

    def failed_search(*args):
        type_filters.append(args[4])

    monkeypatch.setattr(source, "_search_normalized", failed_search)
    source.search("Geneva", type="lake")
    assert type_filters == [["lake"]]


def test_search_type_hint_kept_when_containing_query_fails(source, monkeypatch):
    """A failed containing-name query is not read as "no name of that type holds the query"."""
    monkeypatch.setattr(source, "_search_containing", lambda *_: None)
    results = source.search("Morat", type="lake")
    assert not any(r["properties"].get("type_hint_ignored") for r in results)


def test_search_type_hint_stays_strict_on_fuzzy_name(fuzzy_source):
    """A fuzzy-only match of another type is not returned: it is too likely another place."""
    assert len(fuzzy_source.search("Venoje")) >= 1
    assert fuzzy_source.search("Venoje", type="lake") == []


def test_search_type_category_expansion(source):
    """Type category 'water' expands to include 'lake' and 'river'."""
    results = source.search("Lac", type="water")
    types = {r["properties"]["type"] for r in results}
    # All returned types should be water-related
    water_types = {"lake", "river", "pond", "spring", "waterfall", "glacier"}
    assert types.issubset(water_types)


def test_search_no_results(source):
    """Unknown name returns empty list."""
    results = source.search("zzznomatch999")
    assert results == []


def test_search_max_results(source):
    """max_results limits the number of returned features."""
    results = source.search("e", max_results=2)
    assert len(results) <= 2


def test_get_by_id_found(source):
    """get_by_id returns the correct feature for a known id."""
    feature = source.get_by_id("feat-002")
    assert feature is not None
    assert feature["id"] == "feat-002"
    assert feature["properties"]["name"] == "Geneva"
    assert feature["properties"]["type"] == "city"


def test_get_by_id_geometry_format(source):
    """get_by_id writes the geometry as hex-encoded WKB when asked, the same as in GeoJSON."""
    expected = source.get_by_id("feat-001")
    feature = source.get_by_id("feat-001", geometry_format="wkb")
    assert expected is not None and feature is not None
    assert feature["bbox"] == expected["bbox"]
    assert parse_geometry(feature["geometry"]).equals_exact(parse_geometry(expected["geometry"]), tolerance=1e-6)


def test_get_by_id_not_found(source):
    """get_by_id returns None for an unknown id."""
    result = source.get_by_id("does-not-exist-99999")
    assert result is None


def test_geojson_structure(source):
    """Returned features conform to GeoJSON Feature structure."""
    results = source.search("Zurich")
    assert len(results) >= 1
    feature = results[0]
    assert feature["type"] == "Feature"
    assert "id" in feature
    assert "geometry" in feature
    assert "properties" in feature
    geometry = feature["geometry"]
    assert "type" in geometry
    assert "coordinates" in geometry


@pytest.mark.parametrize(
    ("source_fixture", "query"),
    [("source", "Lac Léman"), ("source", "Léman"), ("fuzzy_source", "Venoje")],
    ids=["exact", "ilike", "fuzzy"],
)
def test_search_geometry_format(request, source_fixture, query):
    """Each search step reads the geometries as WKB when asked, the same as in GeoJSON."""
    source = request.getfixturevalue(source_fixture)
    expected = source.search(query)
    results = source.search(query, geometry_format="wkb")
    assert expected
    assert [(r["id"], r["bbox"]) for r in results] == [(f["id"], f["bbox"]) for f in expected]
    for result, feature in zip(results, expected, strict=True):
        assert isinstance(result["geometry"], str)
        assert parse_geometry(result["geometry"]).equals_exact(parse_geometry(feature["geometry"]), tolerance=1e-6)


def test_coordinates_in_wgs84(source):
    """Returned coordinates are in WGS84 range."""
    results = source.search("Geneva")
    assert results
    coords = results[0]["geometry"]["coordinates"]
    lon, lat = coords[0], coords[1]
    assert -180 <= lon <= 180
    assert -90 <= lat <= 90


def test_get_available_types(source):
    """get_available_types returns the distinct types in the table."""
    types = source.get_available_types()
    assert isinstance(types, list)
    assert len(types) > 0
    assert "city" in types
    assert "lake" in types
    assert "river" in types
    assert "peak" in types


def test_get_available_types_sorted(source):
    """get_available_types returns types in sorted order."""
    types = source.get_available_types()
    assert types == sorted(types)


def test_connection_string_creates_engine(postgis_container):
    """Passing a connection string creates an engine internally."""
    url = postgis_container.get_connection_url()
    source = PostGISDataSource(
        connection=url,
        table=TABLE_NAME,
    )
    # Should be able to call get_available_types without error
    types = source.get_available_types()
    assert isinstance(types, list)


def test_fuzzy_threshold_applies_in_autocommit(postgis_container, populated_table):  # noqa: ARG001
    """The fuzzy threshold holds on an engine in autocommit, which ends a transaction after each statement."""
    engine = create_engine(postgis_container.get_connection_url(), isolation_level="AUTOCOMMIT")
    strict = PostGISDataSource(connection=engine, table=TABLE_NAME, fuzzy_threshold=0.99)
    assert strict.search("Venoje") == []
    loose = PostGISDataSource(connection=engine, table=TABLE_NAME, fuzzy_threshold=0.3)
    assert any("Venoge" in r["properties"]["name"] for r in loose.search("Venoje"))


def test_confidence_in_properties(source):
    """Returned features have a 'confidence' property."""
    results = source.search("Geneva")
    assert results
    assert results[0]["properties"]["confidence"] == 1.0


def test_bbox_present_for_polygon(source):
    """Polygon features include a bbox."""
    results = source.search("Léman", type="lake")
    if not results:
        results = source.search("Lac Léman")
    assert results
    feature = results[0]
    if feature["geometry"]["type"] == "Polygon":
        assert feature["bbox"] is not None
        assert len(feature["bbox"]) == 4


def test_type_map_normalisation(db_engine, populated_table):  # noqa: ARG001
    """type_map translates raw DB type values to normalized etter types in output."""
    source = PostGISDataSource(
        connection=db_engine,
        table=TABLE_NAME,
        type_map={"settlement": ["city"]},
    )
    results = source.search("Geneva")
    assert results
    # After mapping, raw "city" should appear as "settlement" in output.
    assert results[0]["properties"]["type"] == "settlement"


def test_no_type_column(db_engine, populated_table):  # noqa: ARG001
    """Datasource works when type_column is None."""
    source = PostGISDataSource(
        connection=db_engine,
        table=TABLE_NAME,
        type_column=None,
    )
    results = source.search("Geneva")
    assert len(results) >= 1
    types = source.get_available_types()
    assert types == []


RAW_TABLE_NAME = "public.test_raw_types"

_RAW_TYPE_MAP: dict[str, list[str]] = {
    "lake": ["See", "Seeteil", "Stausee"],
    "mountain": ["Berg"],
    "peak": ["Gipfel"],
    "river": ["Fliessgewaesser"],
    "city": ["Ort"],
}


@pytest.fixture(scope="module")
def raw_table(db_engine):
    """Load a table with raw OBJEKTART-style type values."""
    features = [
        {"id": "r-001", "name": "Zürichsee", "type": "See", "geometry": Point(8.57, 47.28)},
        {"id": "r-002", "name": "Zürich", "type": "Ort", "geometry": Point(8.54, 47.37)},
        {"id": "r-003", "name": "Säntis", "type": "Gipfel", "geometry": Point(9.34, 47.25)},
        {"id": "r-004", "name": "Greifensee", "type": "See", "geometry": Point(8.68, 47.37)},
        {"id": "r-005", "name": "Limmat", "type": "Fliessgewaesser", "geometry": Point(8.54, 47.38)},
    ]

    gdf = gpd.GeoDataFrame(
        pd.DataFrame([{k: v for k, v in f.items() if k != "geometry"} for f in features]),
        geometry=[f["geometry"] for f in features],
        crs="EPSG:4326",
    )
    gdf.to_postgis("test_raw_types", db_engine, schema="public", if_exists="replace", index=False)
    with db_engine.connect() as conn:
        conn.execute(text("ALTER TABLE public.test_raw_types RENAME COLUMN geometry TO geom"))
        conn.commit()
    yield RAW_TABLE_NAME


@pytest.fixture(scope="module")
def raw_source(db_engine, raw_table):  # noqa: ARG001
    """PostGISDataSource backed by the raw-value table with a type_map."""
    return PostGISDataSource(
        connection=db_engine,
        table=RAW_TABLE_NAME,
        type_map=_RAW_TYPE_MAP,
    )


def test_raw_type_map_output_normalized(raw_source):
    """Raw DB type values are translated to normalized types in returned features."""
    results = raw_source.search("Zürichsee")
    assert results
    assert results[0]["properties"]["type"] == "lake"


def test_raw_type_map_type_filter(raw_source):
    """Searching with a normalized type hint filters against raw DB values."""
    results = raw_source.search("see", type="lake")
    types_in_output = {r["properties"]["type"] for r in results}
    assert types_in_output == {"lake"}
    # Raw values must NOT appear in output
    raw_values = {"See", "Seeteil", "Stausee"}
    for r in results:
        assert r["properties"]["type"] not in raw_values


def test_raw_type_map_category_filter(raw_source):
    """Category type hint (e.g. 'water') expands and maps to raw DB values."""
    # "water" category includes "lake" and "river", which map to "See"/"Seeteil"/
    # "Stausee" and "Fliessgewaesser" in the raw table.
    results = raw_source.search("e", type="water")
    output_types = {r["properties"]["type"] for r in results}
    assert output_types.issubset({"lake", "river", "pond", "spring", "waterfall", "glacier"})


def test_raw_type_map_get_available_types(raw_source):
    """get_available_types returns normalized type names, not raw DB values."""
    types = raw_source.get_available_types()
    # Should return normalized names
    assert "lake" in types
    assert "city" in types
    # Raw values must not appear
    assert "See" not in types
    assert "Ort" not in types
    assert "Gipfel" not in types


def test_raw_type_map_unmapped_value(db_engine, raw_table):  # noqa: ARG001
    """Values not present in type_map are returned as-is (passthrough)."""
    source = PostGISDataSource(
        connection=db_engine,
        table=RAW_TABLE_NAME,
        type_map={"lake": ["See"]},  # only "See" is mapped; others fall through
    )
    results = source.search("Säntis")
    assert results
    # "Gipfel" is not in the map, returned unchanged
    assert results[0]["properties"]["type"] == "Gipfel"


# The order of the matches: callers take the first.

RANKING_TABLE_NAME = "public.test_ranking"


@pytest.fixture(scope="module")
def ranking_source(db_engine):
    """A table whose closest name is never the first row stored."""
    features = [
        {"id": "k-001", "name": "Vieux Rhône", "type": "river", "geometry": Point(6.9, 46.3)},
        {"id": "k-002", "name": "Le Rhône", "type": "river", "geometry": Point(7.3, 46.0)},
        {"id": "k-003", "name": "GENEVE", "type": "city", "geometry": Point(6.14, 46.2)},
        {"id": "k-004", "name": "Genève", "type": "city", "geometry": Point(6.14, 46.2)},
        {"id": "k-005", "name": "Unterer Grindelwaldgletscher", "type": "glacier", "geometry": Point(8.07, 46.58)},
        {"id": "k-006", "name": "Aletschgletscher", "type": "glacier", "geometry": Point(8.03, 46.44)},
        {"id": "k-007", "name": "Aletsch", "type": "area", "geometry": Point(8.03, 46.44)},
    ]
    gpd.GeoDataFrame(features, crs="EPSG:4326").rename_geometry("geom").to_postgis(
        "test_ranking", db_engine, schema="public", if_exists="replace", index=False
    )
    return PostGISDataSource(connection=db_engine, table=RANKING_TABLE_NAME)


def _names(features):
    return [f["properties"]["name"] for f in features]


@pytest.mark.parametrize("query", ["Genève", "GENEVE", unicodedata.normalize("NFD", "Genève")])
def test_search_exact_ranks_name_as_typed_first(ranking_source, query):
    """Among the names equal once folded, the one written as the query comes first."""
    assert _names(ranking_source.search(query))[0] == unicodedata.normalize("NFC", query)


def test_search_fuzzy_ranks_closest_full_name_first(ranking_source):
    """Names holding the query as a word tie on word similarity: the shorter name wins."""
    assert _names(ranking_source.search("Rhône")) == ["Le Rhône", "Vieux Rhône"]


def test_search_substring_ranks_shortest_name_first(ranking_source, monkeypatch):
    """Among the names holding the query, the one with the least around it comes first."""
    monkeypatch.setattr(ranking_source, "_search_fuzzy", lambda *_: [])
    assert _names(ranking_source.search("gletscher")) == ["Aletschgletscher", "Unterer Grindelwaldgletscher"]


def test_search_type_hint_contains_by_whole_words(ranking_source):
    """A name of the hinted type that only holds the query inside a word is not the place asked for."""
    results = ranking_source.search("Aletsch", type="glacier")
    assert _names(results) == ["Aletsch"]
    assert results[0]["properties"]["type_hint_ignored"] is True


# asearch


@pytest.fixture
def anyio_backend():
    # SQLAlchemy's async engine runs on asyncio only.
    return "asyncio"


def _async_engine(postgis_container):
    """Return an async engine on the test container: each test runs its own event loop, so no pool."""
    url = postgis_container.get_connection_url().replace("+psycopg2", "+asyncpg", 1)
    return create_async_engine(url, poolclass=NullPool)


@pytest.fixture(scope="module")
def async_source(postgis_container, populated_table):  # noqa: ARG001
    """The fuzzy source's table and settings, on an async engine."""
    return PostGISDataSource(connection=_async_engine(postgis_container), table=TABLE_NAME, fuzzy_threshold=0.5)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("query", "type"),
    [
        ("Lac Léman", None),
        ("lac leman", None),
        ("Venoje", None),
        ("Léman", None),
        ("Geneva", "city"),
        ("Geneva", "lake"),
        ("Morat", "lake"),
        ("e", None),
    ],
    ids=["exact", "folded", "fuzzy", "substring", "type", "type-ignored", "type-containing", "many"],
)
async def test_asearch_finds_what_search_finds(fuzzy_source, async_source, query, type):
    """Each step finds the same features, in the same order, on an async engine."""
    expected = fuzzy_source.search(query, type=type, max_results=3, geometry_format="wkt")
    assert expected
    assert await async_source.asearch(query, type=type, max_results=3, geometry_format="wkt") == expected


@pytest.mark.anyio
async def test_asearch_checks_the_table(postgis_container):
    """On an async engine the first asearch checks the table, as __init__ does on a sync one."""
    source = PostGISDataSource(connection=_async_engine(postgis_container), table="public.missing")
    with pytest.raises(ValueError, match="public.missing"):
        await source.asearch("Geneva")


def test_search_on_an_async_engine_raises(async_source):
    """The sync methods cannot run on an async engine."""
    with pytest.raises(TypeError, match="asearch"):
        async_source.search("Geneva")


@pytest.mark.anyio
async def test_asearch_on_a_sync_engine(source):
    """On a sync engine asearch runs search in a thread."""
    assert await source.asearch("Geneva") == source.search("Geneva")
