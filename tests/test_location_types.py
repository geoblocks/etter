"""
Tests for the feature helpers of location_types.
"""

from shapely.geometry import LineString, MultiLineString, Point

from etter.datasources.location_types import make_feature, merge_segments


def test_merge_segments_leaves_empty_segments_out():
    """A segment without geometry adds no point at (0, 0) to the merged river, nor to its bbox."""
    properties = {"name": "Rhône", "type": "river"}
    features = [
        make_feature(LineString([(6.0, 46.0), (6.5, 46.2)]), properties, "a"),
        make_feature(None, properties, "b"),
        make_feature(LineString([(7.0, 46.3), (7.5, 46.5)]), properties, "c"),
    ]

    [merged] = merge_segments(features)

    assert isinstance(merged["geometry"], MultiLineString)
    assert merged["bbox"] == (6.0, 46.0, 7.5, 46.5)


def test_merge_segments_keeps_a_repeated_row_once():
    """Rows that repeat a place (its id, name, type and geometry) are one feature."""
    properties = {"name": "École du Centre", "type": "school"}
    features = [
        make_feature(Point(6.6, 46.5), properties, "a"),
        make_feature(Point(6.6, 46.5), properties, "a"),
        make_feature(Point(7.4, 46.9), properties, "b"),
        make_feature(Point(7.5, 46.9), properties, "b"),  # another part of b, or a second place under a shared id
        make_feature(Point(8.5, 47.4), properties, None),
        make_feature(Point(8.6, 47.4), properties, None),
    ]

    merged = merge_segments(features)

    assert [(f.get("id"), f["geometry"].x) for f in merged] == [
        ("a", 6.6),
        ("b", 7.4),
        ("b", 7.5),
        (None, 8.5),
        (None, 8.6),
    ]
