"""
Tests for SwissNames3DSource using both synthetic fixture and real shapefiles.
"""

import json
from pathlib import Path

import pytest
from shapely.geometry.base import BaseGeometry

from etter.datasources import SwissNames3DSource
from etter.datasources.location_types import get_hinted_types
from etter.geometry_format import parse_geometry

# Path to the synthetic fixture
FIXTURE_PATH = Path(__file__).parent / "fixtures" / "swissnames3d_sample.json"

# Path to real SwissNames3D shapefiles directory
DATA_DIR = Path(__file__).parent.parent / "data"


@pytest.fixture
def source():
    """Create a SwissNames3DSource instance using the fixture."""
    return SwissNames3DSource(FIXTURE_PATH)


@pytest.fixture(scope="module")
def real_source():
    """Create a SwissNames3DSource instance using real shapefiles (loaded once per module — tests must not mutate it)."""
    if not DATA_DIR.exists():
        pytest.skip("Real SwissNames3D data directory not found")
    return SwissNames3DSource(DATA_DIR)


def test_load_data(source):
    """Test that data loads and columns are detected."""
    source._ensure_loaded()
    assert source._gdf is not None
    assert len(source._gdf) == 6  # 6 features in fixture


def test_search_exact(source):
    """Test exact name matching."""
    results = source.search("Bern")
    assert len(results) == 2  # Fixture has 2 Bern entries
    names = {r["properties"]["name"] for r in results}
    assert "Bern" in names
    # Note: "Kanton" is not in OBJEKTART_TYPE_MAP (removed as dead mapping)
    # SwissNames3D real data doesn't contain canton entries


@pytest.mark.parametrize(("geometry_format", "geometry_type"), [("wkt", str), ("wkb", str), ("shapely", BaseGeometry)])
@pytest.mark.parametrize("query", ["Lac Léman", "Rhône"])
def test_search_geometry_format(source, query, geometry_format, geometry_type):
    """Geometries come in the requested format, the same as in GeoJSON; the Rhône's segments merged too."""
    expected = source.search(query)
    results = source.search(query, geometry_format=geometry_format)
    assert len(expected) == len(results) == 1
    assert results[0]["id"] == expected[0]["id"]
    assert isinstance(results[0]["geometry"], geometry_type)
    assert results[0]["bbox"] == expected[0]["bbox"]
    # geojson rounds coordinates to 6 decimals
    assert parse_geometry(results[0]["geometry"]).equals_exact(parse_geometry(expected[0]["geometry"]), tolerance=1e-6)


def test_structure(source):
    """Test GeoJSON structure."""
    results = source.search("Bern")
    feature = results[0]
    assert feature["type"] == "Feature"
    assert "geometry" in feature
    assert "properties" in feature
    assert "confidence" in feature["properties"]


def test_search_case_insensitive(source):
    """Test case-insensitive matching."""
    results = source.search("bern")
    assert len(results) == 2


def test_search_accent_normalization(source):
    """Test accent stripping (Lac Léman -> Lac Leman)."""
    # Search with normalized string
    results = source.search("Lac Leman")
    assert len(results) == 1
    assert results[0]["properties"]["name"] == "Lac Léman"

    # Search with accents
    results = source.search("Lac Léman")
    assert len(results) == 1
    assert results[0]["properties"]["name"] == "Lac Léman"


def test_search_with_type_filter(source):
    """Test using type hint to filter results."""
    # "Bern" matches city (Ort) and unknown type (Kanton is unmapped)
    # With type filter, only city results are returned

    # Filter to city only
    results_city = source.search("Bern", type="city")
    assert len(results_city) == 1
    assert results_city[0]["properties"]["type"] == "city"
    assert results_city[0]["properties"]["name"] == "Bern"


def test_coordinate_conversion(source):
    """Test that coordinates are converted to WGS84."""
    city = source.search("Bern", type="city")[0]

    # Original (EPSG:2056): [2600000, 1199000]
    # WGS84: approx 7.44E, 46.94N
    coords = city["geometry"]["coordinates"]
    assert 7.4 < coords[0] < 7.5  # Longitude
    assert 46.9 < coords[1] < 47.0  # Latitude


@pytest.mark.parametrize(("geometry_format", "geometry_type"), [("wkt", str), ("wkb", str), ("shapely", BaseGeometry)])
def test_get_by_id_geometry_format(source, geometry_format, geometry_type):
    """get_by_id writes the geometry in the requested format, the same as in GeoJSON."""
    expected = source.get_by_id("uuid-lake-geneva")
    feature = source.get_by_id("uuid-lake-geneva", geometry_format=geometry_format)
    assert expected is not None and feature is not None
    assert feature["bbox"] == expected["bbox"]
    assert isinstance(feature["geometry"], geometry_type)
    # geojson rounds coordinates to 6 decimals
    assert parse_geometry(feature["geometry"]).equals_exact(parse_geometry(expected["geometry"]), tolerance=1e-6)


def test_get_by_id(source):
    """Test retrieving feature by ID."""
    feature = source.get_by_id("uuid-rhone")
    assert feature is not None
    assert feature["properties"]["name"] == "Rhône"
    assert feature["properties"]["type"] == "river"


def test_unknown_name(source):
    """Test searching for non-existent name."""
    results = source.search("Atlantis")
    assert len(results) == 0


def test_missing_objektart_is_unknown_type():
    """A null OBJEKTART, read as NaN, is typed "unknown", not "nan"."""
    source = SwissNames3DSource(Path(__file__).parent / "fixtures" / "missing_objektart.json")
    assert source.get_by_id("uuid-bern-untyped")["properties"]["type"] == "unknown"


def test_search_type_category_expansion(source):
    """Test that a category type hint expands to all concrete types within that category.

    Searching with type='water' should match features whose concrete type is 'lake'
    or 'river', not just features literally typed 'water'.
    """
    results_lake = source.search("Lac Léman", type="water")
    assert len(results_lake) == 1, "Category hint 'water' should match concrete type 'lake'"
    assert results_lake[0]["properties"]["type"] == "lake"

    results_river = source.search("Rhône", type="water")
    assert len(results_river) == 1, "Category hint 'water' should match concrete type 'river'"
    assert results_river[0]["properties"]["type"] == "river"


def test_search_type_exact_still_works(source):
    """Test that an exact concrete type still filters correctly after hierarchy change."""
    results = source.search("Lac Léman", type="lake")
    assert len(results) == 1
    assert results[0]["properties"]["type"] == "lake"


def test_search_type_hint_falls_back_on_exact_name(source):
    """A type hint that matches none of the exact-name features is dropped, not applied."""
    results = source.search("Lac Léman", type="river")
    assert len(results) == 1
    assert results[0]["properties"]["type"] == "lake"
    assert results[0]["properties"]["type_hint_ignored"] is True
    assert "type_hint_ignored" not in source.search("Lac Léman", type="lake")[0]["properties"]


def test_search_type_hint_prefers_a_containing_name_of_the_type(tmp_path):
    """A name of the hinted type containing the query beats the exact name of another type."""
    features = [
        {"NAME": "Neuchâtel", "OBJEKTART": "Ort"},
        {"NAME": "Lac de Neuchâtel", "OBJEKTART": "See"},
    ]
    path = tmp_path / "names.json"
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::2056"}},
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"UUID": str(i), **props},
                        "geometry": {"type": "Point", "coordinates": [2560000.0, 1205000.0]},
                    }
                    for i, props in enumerate(features)
                ],
            }
        )
    )
    results = SwissNames3DSource(path).search("Neuchâtel", type="lake")
    assert [(r["properties"]["name"], r["properties"]["type"]) for r in results] == [("Lac de Neuchâtel", "lake")]
    assert "type_hint_ignored" not in results[0]["properties"]


def test_search_type_hint_stays_strict_on_fuzzy_name(source):
    """A fuzzy-only match of another type is not returned: it is too likely another place."""
    assert len(source.search("Lac Lema")) == 1
    assert source.search("Lac Lema", type="river") == []


def test_hinted_types_normalizes_an_unknown_hint():
    """An unknown type hint is compared as the known ones are: lowercased and stripped."""
    assert get_hinted_types(" Foo ") == ["foo"]


def test_search_type_filter_merges_before_truncating(source):
    """The type filter is applied to row indices before building Features (perf optimization),
    but merging disconnected segments of the same type must still see the full filtered set —
    not have segments silently dropped by max_results before they can be merged."""
    results = source.search("Rhône", type="river", max_results=1)
    assert len(results) == 1
    # Both fixture segments (uuid-rhone, uuid-rhone-2) must be merged into this one result,
    # not just the first segment found.
    assert "MultiLineString" in results[0]["geometry"]["type"] or results[0]["geometry"]["type"] == "GeometryCollection"


# Tests for real SwissNames3D shapefiles


def test_real_load_from_directory(real_source):
    """Test loading all 3 shapefiles from directory."""
    real_source._ensure_loaded()
    assert real_source._gdf is not None
    # Should have combined all 3 files (PKT: 334,738 + LIN: 12,571 + PLY: 95,155)
    assert len(real_source._gdf) > 400000  # Combined features


def test_real_multiple_geometry_types(real_source):
    """Test that all geometry types are loaded."""
    real_source._ensure_loaded()
    geom_types = set(real_source._gdf.geom_type.unique())
    # Should have Point, LineString, and Polygon
    assert "Point" in geom_types
    assert "LineString" in geom_types
    assert "Polygon" in geom_types


def test_real_common_columns_only(real_source):
    """Test that only common columns are kept after concatenation."""
    real_source._ensure_loaded()
    columns = set(real_source._gdf.columns)

    # Should have common columns
    expected_common = {
        "UUID",
        "OBJEKTART",
        "OBJEKTKLAS",
        "NAME_UUID",
        "NAME",
        "STATUS",
        "SPRACHCODE",
        "NAMEN_TYP",
        "NAMENGRUPP",
        "geometry",
    }
    assert expected_common.issubset(columns)

    # Should NOT have file-specific columns
    file_specific = {"KUNSTBAUTE", "HOEHE", "GEBAEUDENU", "EINWOHNERK", "ISCED"}
    assert not file_specific.intersection(columns), (
        f"Found file-specific columns: {file_specific.intersection(columns)}"
    )


def test_real_search_across_geometry_types(real_source):
    """Test searching returns results from different geometry types."""
    # "Bern" should exist as both point (city) and polygon (municipality)
    results = real_source.search("Bern")
    assert len(results) > 0

    # Check we have results with different geometry types
    geom_types = {r["geometry"]["type"] for r in results}
    assert len(geom_types) > 1  # Should have multiple geometry types


def test_real_search_river(real_source):
    """Test searching for a river (LineString geometry)."""
    # Use a river that exists in the dataset
    results = real_source.search("Murg")
    assert len(results) > 0
    # At least one result should be a LineString (rivers)
    geom_types = {r["geometry"]["type"] for r in results}
    assert "LineString" in geom_types or "MultiLineString" in geom_types


def test_real_search_lake(real_source):
    """Test searching for a lake (Polygon geometry)."""
    results = real_source.search("Genfersee", type="lake")
    if len(results) > 0:  # Lake might be named differently
        # Should be Polygon or MultiPolygon
        geom_types = {r["geometry"]["type"] for r in results}
        assert "Polygon" in geom_types or "MultiPolygon" in geom_types


def test_real_search_mountain_finds_massif(real_source):
    """A search typed "mountain" finds Pilatus, which SwissNames3D stores as Massiv."""
    results = real_source.search("Pilatus", type="mountain")
    assert any(r["properties"]["name"] == "Pilatus" and r["properties"]["type"] == "massif" for r in results)


def test_real_search_mountain_finds_hill(real_source):
    """A search typed "mountain" finds Gurten, which SwissNames3D stores as Haupthuegel."""
    results = real_source.search("Gurten", type="mountain")
    assert any(
        r["properties"]["name"] == "Gurten"
        and r["properties"]["type"] == "hill"
        and not r["properties"].get("type_hint_ignored")
        for r in results
    )


def test_fuzzy_search_partial_name(real_source):
    """Test fuzzy matching for partial river names (e.g., 'Venoge' matching 'La Venoge')."""
    # Search for "Venoge" without "La" should still match "La Venoge" via fuzzy matching
    results = real_source.search("Venoge", type="river")
    assert len(results) > 0, "Should find 'La Venoge' when searching for 'Venoge'"
    names = [r["properties"]["name"] for r in results]
    assert any("Venoge" in name for name in names), f"Expected name containing 'Venoge' in {names}"


def test_fuzzy_search_case_insensitive_partial(real_source):
    """Test fuzzy matching is case-insensitive for partial names."""
    results = real_source.search("venoge", type="river")
    assert len(results) > 0, "Should find 'La Venoge' when searching for lowercase 'venoge'"
    names = [r["properties"]["name"] for r in results]
    assert any("Venoge" in name for name in names), f"Expected name containing 'Venoge' in {names}"


def test_fuzzy_search_with_type_filter(real_source):
    """Test that fuzzy search results can be filtered by type."""
    # Without type filter, should get multiple results of different types
    all_results = real_source.search("Venoge")
    river_results = real_source.search("Venoge", type="river")

    # River results should be a subset of all results
    assert len(river_results) <= len(all_results)

    # River results should only contain rivers
    for result in river_results:
        assert result["properties"]["type"] == "river", f"Expected type 'river', got {result['properties']['type']}"


def test_real_search_returns_a_place_once(real_source):
    """A school stored as three rows of the same id, name and geometry comes back once."""
    results = real_source.search("École catholique du Valentin")
    assert len(results) == 1


def test_multiple_disconnected_segments(real_source):
    """Disconnected segments of a river are merged into one feature that keeps each part.

    La Venoge is stored as two disconnected segments: merge_segments unions them into a
    single MultiLineString rather than returning one feature per segment.
    """
    results = real_source.search("Venoge", type="river")

    assert len(results) == 1, f"Expected the La Venoge segments merged into 1 feature, got {len(results)}"
    geometry = results[0]["geometry"]
    assert geometry["type"] == "MultiLineString", f"Expected MultiLineString, got {geometry['type']}"

    # The parts stay distinct: not dissolved into one line
    part_sizes = [len(part) for part in geometry["coordinates"]]
    assert len(part_sizes) >= 2, f"Expected at least 2 parts, got {len(part_sizes)}"
    assert len(set(part_sizes)) > 1, "Expected parts of different sizes, but they're identical"
