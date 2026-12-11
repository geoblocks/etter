"""
Tests for the search helpers of geo_dataframe_source.
"""

from etter.datasources.geo_dataframe_source import fuzzy_search_index


def test_fuzzy_search_orders_equal_scores_by_name():
    """Names with the same score come back in the order of the names, not of a set."""
    names = ["rhone g", "rhone c", "rhone f", "rhone b", "rhone e", "rhone d"]
    name_index = {name: [idx] for idx, name in enumerate(names)}
    token_index = {"rhone": set(names)}

    indices = fuzzy_search_index("rhone", token_index, name_index)

    assert [names[idx] for idx in indices] == sorted(names)
