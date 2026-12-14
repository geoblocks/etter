"""Tests that a leading article is kept only when it belongs to the name (requires LLM)."""

import pytest


@pytest.mark.parametrize(
    ("query", "name"),
    [
        ("hikes near the Hornli", "Hornli"),
        ("hikes along the Venoge", "Venoge"),
        ("hotels near Le Rhône", "Le Rhône"),
        ("hikes near La Chaux-de-Fonds", "La Chaux-de-Fonds"),
        ("hotels in The Hague", "The Hague"),
    ],
)
def test_leading_article(parser, query, name):
    result = parser.parse(query)
    assert result.reference_location.name == name
