"""
Tests for buffer distances in parsed queries.

With no distance in the query, the parser keeps the relation's default and marks it
inferred: apply_spatial_relation then sizes it to the reference geometry
(tests/test_spatial.py). An explicit distance, stated or implied by strong phrasing, is
kept as is.
"""

import pytest


@pytest.mark.parametrize(
    "query,relation",
    [
        ("Near Zurich main railway station", "near"),
        ("Near Lausanne", "near"),
        ("Near the Valais canton", "near"),
        ("In the heart of Lausanne old town", "in_the_heart_of"),
        ("In the heart of Zurich", "in_the_heart_of"),
        ("In the heart of Valais", "in_the_heart_of"),
    ],
)
def test_distance_left_to_infer(parser, query, relation):
    """Test that a query without a distance leaves it inferred, to be sized from the geometry."""
    result = parser.parse(query)
    assert result.spatial_relation.relation == relation
    assert result.spatial_relation.explicit_distance is None
    assert result.buffer_config.inferred


@pytest.mark.parametrize(
    "query,min_dist,max_dist",
    [
        ("Next to Zurich main station", 1000, 2000),
        ("Close to Zurich train station", 1000, 2000),
        pytest.param(
            "In the area of the Matterhorn",
            10000,
            25000,
            marks=pytest.mark.xfail(reason="gpt-6-luna sets the buffer to 10 km but leaves explicit_distance unset"),
        ),
    ],
)
def test_strong_phrasing_sets_distance(parser, query, min_dist, max_dist):
    """Test that "close to", "next to" and "in the area of" set an explicit distance."""
    result = parser.parse(query)
    assert result.spatial_relation.relation == "near"
    assert result.spatial_relation.explicit_distance is not None
    assert min_dist <= result.spatial_relation.explicit_distance <= max_dist
    assert result.buffer_config.distance_m == result.spatial_relation.explicit_distance


@pytest.mark.parametrize(
    "query,expected_distance",
    [
        ("Near the Matterhorn within 2km", 2000),
        ("Close to Lake Geneva within 10km", 10000),
    ],
)
def test_explicit_distance_overrides_context(parser, query, expected_distance):
    """Test that explicit distances override any inferred context."""
    result = parser.parse(query)
    assert result.spatial_relation.explicit_distance == expected_distance
    assert result.buffer_config.distance_m == expected_distance
