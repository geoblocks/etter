"""
Location type hierarchy, fuzzy matching, and geometry merging for geographic features.

This module defines the standard type hierarchy used across all datasources.
Each datasource maps its native types to this hierarchy, enabling consistent
type handling, fuzzy matching, and LLM-aware type suggestions.

The hierarchy is organized into categories (water, administrative, settlement, etc.)
to support fuzzy matching. For example, querying type="water" matches features
of type "lake", "river", "pond", etc.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Literal

from geojson import Feature
from shapely.geometry import Point, mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from ..geometry_format import format_geometry
from ..models import GeometryFormat

# Type hierarchy: category → list of concrete types
# This enables fuzzy matching (category matches multiple concrete types)
TYPE_HIERARCHY: dict[str, list[str]] = {
    "water": [
        "lake",
        "river",
        "pond",
        "spring",
        "waterfall",
        "glacier",
        "ditch",
        "weir",
        "dam",
    ],
    "landforms": [
        "mountain",
        "peak",
        "hill",
        "pass",
        "valley",
        "ridge",
        "plain",
        "rock_head",
        "boulder",
        "massif",
    ],
    "mountain": [
        "mountain",
        "peak",
        "massif",
        "hill",
    ],
    "natural": [
        "cave",
        "forest",
        "nature_reserve",
        "alpine_pasture",
    ],
    "island": [
        "island",
        "peninsula",
    ],
    "administrative": [
        "country",
        "canton",
        "municipality",
        "region",
        "department",
        "area",
        "border_marker",
        "arrondissement",
    ],
    "settlement": [
        "city",
        "town",
        "village",
        "hamlet",
        "district",
    ],
    "building": [
        "building",
        "religious_building",
        "tower",
        "monument",
        "fountain",
    ],
    "transport": [
        "train_station",
        "bus_stop",
        "boat_stop",
        "road",
        "bridge",
        "tunnel",
        "exit",
        "entrance_exit",
        "junction",
        "railway",
        "railway_area",
        "lift",
        "loading_station",
        "airport",
        "heliport",
        "ferry",
    ],
    "amenity": [
        "restaurant",
        "hospital",
        "school",
        "parking",
        "park",
        "swimming_pool",
        "sports_facility",
        "leisure_facility",
        "zoo",
        "camping",
        "rest_area",
        "standing_area",
        "cemetery",
        "fairground",
    ],
    "infrastructure": [
        "power_plant",
        "wastewater_treatment",
        "waste_incineration",
        "landfill",
        "quarry",
    ],
    "other": [
        "field_name",
        "local_name",
        "viewpoint",
        "private_driving_area",
        "correctional_facility",
        "military_training_area",
        "customs",
        "historical_site",
        "monastery",
        "unknown",
    ],
}

# Flatten hierarchy for easy lookup: concrete_type → category
TYPE_TO_CATEGORY: dict[str, str] = {}
for category, types in TYPE_HIERARCHY.items():
    for concrete_type in types:
        TYPE_TO_CATEGORY[concrete_type] = category

# All concrete types (sorted)
ALL_TYPES: list[str] = sorted(set(TYPE_TO_CATEGORY.keys()))

# All categories
ALL_CATEGORIES: list[str] = sorted(TYPE_HIERARCHY.keys())

# ---------------------------------------------------------------------------
# Typed aliases for type maps
# ---------------------------------------------------------------------------

# A union of every valid etter type name (concrete types + category names).
# Using a Literal gives editors auto-complete and lets static analysis tools
# (mypy, pyright) flag unknown keys in type_map dictionaries at type-check
# time rather than silently producing incorrect runtime behaviour.
LocationTypeName = Literal[
    # concrete types
    "alpine_pasture",
    "airport",
    "area",
    "arrondissement",
    "border_marker",
    "boulder",
    "bridge",
    "building",
    "bus_stop",
    "boat_stop",
    "camping",
    "canton",
    "cave",
    "cemetery",
    "city",
    "correctional_facility",
    "country",
    "customs",
    "dam",
    "department",
    "district",
    "ditch",
    "entrance_exit",
    "exit",
    "fairground",
    "ferry",
    "field_name",
    "forest",
    "fountain",
    "glacier",
    "hamlet",
    "heliport",
    "hill",
    "historical_site",
    "hospital",
    "island",
    "junction",
    "lake",
    "leisure_facility",
    "landfill",
    "lift",
    "loading_station",
    "local_name",
    "massif",
    "military_training_area",
    "monastery",
    "monument",
    "mountain",
    "municipality",
    "nature_reserve",
    "park",
    "parking",
    "pass",
    "peak",
    "peninsula",
    "plain",
    "pond",
    "power_plant",
    "private_driving_area",
    "quarry",
    "railway",
    "railway_area",
    "region",
    "religious_building",
    "rest_area",
    "restaurant",
    "ridge",
    "river",
    "road",
    "rock_head",
    "school",
    "spring",
    "sports_facility",
    "standing_area",
    "swimming_pool",
    "town",
    "tower",
    "train_station",
    "tunnel",
    "unknown",
    "valley",
    "viewpoint",
    "village",
    "wastewater_treatment",
    "waste_incineration",
    "waterfall",
    "weir",
    "zoo",
    # category names
    "administrative",
    "amenity",
    "building",
    "infrastructure",
    "island",
    "landforms",
    "mountain",
    "natural",
    "other",
    "settlement",
    "transport",
    "water",
]

# Mapping from a valid etter type name to a list of raw datasource values.
# Use this type when defining a ``type_map`` for :class:`PostGISDataSource`
# or the built-in datasource maps (``SWISSNAMES3D_TYPE_MAP``,
# ``SWISSBOUNDARIES3D_TYPE_MAP``, ``IGN_BDCARTO_TYPE_MAP``).  The keys are restricted to known etter type
# names so that editors can provide auto-complete and static analysis tools
# can catch typos (e.g. ``"lac"`` instead of ``"lake"``) at type-check time.
TypeMap = dict[LocationTypeName, list[str]]


def normalize_type(type_hint: str | None) -> str | None:
    """
    Normalize a type hint. If it's a concrete type, return as-is.
    If it's a category, keep as-is (will be used for fuzzy matching).
    If it's not in the hierarchy, convert to lowercase.
    """
    if type_hint is None:
        return None

    lowered = type_hint.lower().strip()

    # Valid concrete type or category
    if lowered in TYPE_TO_CATEGORY or lowered in TYPE_HIERARCHY:
        return lowered

    # Unknown type - return lowered
    return lowered


def get_matching_types(type_hint: str) -> list[str]:
    """
    Get concrete types matching a type hint (fuzzy matching).

    Examples:
        get_matching_types("lake") → ["lake"]
        get_matching_types("water") → ["lake", "river", "pond", "spring", ...]
        get_matching_types("unknown") → ["unknown"]
    """
    normalized = normalize_type(type_hint)
    if not normalized:
        return []

    # If it's a category, return all concrete types in that category
    if normalized in TYPE_HIERARCHY:
        return TYPE_HIERARCHY[normalized]

    # If it's a concrete type, return it
    if normalized in TYPE_TO_CATEGORY:
        return [normalized]

    # Unknown type - return empty (no match)
    return []


def get_hinted_types(type_hint: str) -> list[str]:
    """Types a ``search`` type hint keeps: its matching types, or the hint itself when unknown."""
    return get_matching_types(type_hint) or [type_hint.strip().lower()]


# Property set to True on the features a ``search`` returned although their type is not the
# hinted one (the name matched exactly, no feature of that name or containing it had the
# hinted type).
TYPE_HINT_IGNORED = "type_hint_ignored"


def mark_type_hint_ignored(features: list[Feature]) -> None:
    """Flag *features* as returned despite the type hint, for the caller to tell."""
    for feature in features:
        feature["properties"][TYPE_HINT_IGNORED] = True


# Segment merging

# Types for which same-name features should be merged into a single geometry.
# Continuous geographic features (rivers, ridges, …) are often split into many
# individual segments in source datasets.  Settlement and administrative types
# are intentionally excluded — two places with the same name are distinct.
MERGE_TYPES: frozenset[str] = frozenset(
    [
        # Hydrography
        "river",
        "lake",
        "pond",
        "glacier",
        # Landforms
        "mountain",
        "peak",
        "ridge",
        "valley",
        "plain",
        "massif",
        "pass",
        # Protected areas / forests
        "park",
        "nature_reserve",
        "forest",
        # Transport linear features
        "road",
        "railway",
        "bridge",
        "tunnel",
    ]
)


def make_feature(geometry: BaseGeometry | None, properties: dict[str, Any], feature_id: str | None) -> Feature:
    """
    Build a feature holding a shapely geometry, for ``merge_segments`` and ``format_features``.

    A missing or empty geometry becomes the point (0, 0), without a bbox.
    """
    if geometry is None or geometry.is_empty:
        geometry, bbox = Point(0, 0), None
    else:
        bbox = geometry.bounds
    # geojson.Feature would write a shapely geometry as GeoJSON straight away.
    feature = Feature(geometry=None, properties=properties, id=feature_id, bbox=bbox)
    feature["geometry"] = geometry
    return feature


def format_features(features: list[Feature], geometry_format: GeometryFormat) -> list[Feature]:
    """
    Write the shapely geometries of features built by ``make_feature`` in *geometry_format*.

    A "geojson" feature is a GeoJSON Feature, its coordinates rounded to 6 decimals; in another
    format, its geometry is a WKT or hex-encoded WKB string, or the shapely geometry itself.
    """
    if geometry_format == "shapely":
        return features
    if geometry_format == "geojson":
        return [
            Feature(geometry=mapping(f["geometry"]), properties=f["properties"], id=f.get("id"), bbox=f.get("bbox"))
            for f in features
        ]
    for f in features:
        f["geometry"] = format_geometry(f["geometry"], geometry_format)
    return features


def _without_repeated_rows(features: list[Feature]) -> list[Feature]:
    """
    Keep the first of the features that share an id and a geometry.

    The geometry is compared too: an id may be missing, or shared by the parts of one place.
    """
    kept: dict[tuple[Any, bytes], Feature] = {}
    for f in features:
        kept.setdefault((f.get("id"), f["geometry"].wkb), f)
    return list(kept.values())


def merge_segments(features: list[Feature]) -> list[Feature]:
    """
    Merge features that share the same (name, type) by unioning their geometries,
    but only for types listed in ``MERGE_TYPES``.

    Rivers, ridges and other continuous geographic features are often split into
    many individual segments in source datasets.  When the caller queries for
    "Rhône" they expect the full course of the river, not an arbitrary single
    segment.  Settlement and administrative types (city, municipality, …) are
    excluded because two places with the same name are distinct and must not be
    conflated. Of those, a row repeated with the same id and geometry is kept once:
    a dataset may hold several rows for one place (SwissNames3D does for some schools).

    The features hold shapely geometries, as ``make_feature`` builds them.
    """
    groups: dict[tuple[str, str], list[Feature]] = defaultdict(list)
    for f in features:
        props = f.get("properties", {})
        key = (str(props.get("name", "")), str(props.get("type", "")))
        groups[key].append(f)

    merged: list[Feature] = []
    for (_name, ftype), group_features in groups.items():
        if len(group_features) == 1 or ftype not in MERGE_TYPES:
            merged.extend(_without_repeated_rows(group_features))
        else:
            ref = group_features[0]
            # A feature without bbox holds the (0, 0) placeholder of a missing geometry.
            combined = unary_union([f["geometry"] for f in group_features if f.get("bbox") is not None])
            merged.append(make_feature(combined, ref.get("properties", {}), ref.get("id")))
    return merged
