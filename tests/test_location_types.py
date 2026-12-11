"""
Tests for the feature helpers of location_types.
"""

from shapely.geometry import LineString, MultiLineString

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
