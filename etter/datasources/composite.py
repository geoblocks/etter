"""
Composite data source that aggregates results from multiple GeoDataSource instances.

Queries are forwarded to every registered source and results are merged in order.
"""

from typing import Protocol, runtime_checkable

from geojson import Feature

from .location_types import TYPE_HINT_IGNORED, get_hinted_types
from .protocol import GeoDataSource
from .text import normalize_name


@runtime_checkable
class _Preloadable(Protocol):
    def preload(self) -> None: ...


class CompositeDataSource:
    """
    Fan-out datasource that delegates to an ordered list of GeoDataSource instances.

    ``search`` queries every registered source and merges results in order.

    ``get_by_id`` tries each source in order and returns the first hit.

    ``get_available_types`` returns the union of all sources' types.

    Args:
        sources: One or more GeoDataSource instances.

    Example:
        >>> swiss = SwissNames3DSource("data/")
        >>> ign   = IGNBDTopoSource("data/")
        >>> combo = CompositeDataSource(swiss, ign)
        >>> results = combo.search("Geneva", type="city")
    """

    def __init__(self, *sources: GeoDataSource) -> None:
        if not sources:
            raise ValueError("At least one datasource is required.")
        self._sources: list[GeoDataSource] = list(sources)

    def preload(self) -> None:
        """Eagerly load all sources that support preloading."""
        for source in self._sources:
            if isinstance(source, _Preloadable):
                source.preload()

    # Public API (mirrors GeoDataSource protocol)

    def search(
        self,
        name: str,
        type: str | None = None,
        max_results: int = 10,
    ) -> list[Feature]:
        """
        Search all registered sources and return merged.

        Args:
            name: Location name to search for.
            type: Optional type hint passed through to every source. The features a
                  source returned despite the hint (marked ``type_hint_ignored``) are
                  dropped when another source has a feature of the hinted type whose
                  name contains all the words of *name*. They are kept beside a fuzzy
                  match of the hinted type.
            max_results: Maximum results per source.

        Returns:
            List of GeoJSON Feature dicts, merged from all sources.
        """
        merged: list[Feature] = []

        for source in self._sources:
            merged.extend(source.search(name, type=type, max_results=max_results))

        # A source with no feature of the hinted type returns its exact-name matches of any
        # type, marked: drop them when another source has a feature of the hinted type whose
        # name contains the query's words, as a source does on its own rows. A fuzzy match of
        # the hinted type is likely another place: the exact names stay.
        if type is not None:
            hinted_types = get_hinted_types(type)
            words = set(normalize_name(name).split())
            if any(
                f["properties"].get("type") in hinted_types
                and words <= set(normalize_name(str(f["properties"].get("name", ""))).split())
                for f in merged
            ):
                merged = [f for f in merged if not f["properties"].get(TYPE_HINT_IGNORED)]

        return merged

    def get_by_id(self, feature_id: str) -> Feature | None:
        """
        Get a feature by ID, trying each source in order.

        Args:
            feature_id: Unique identifier to look up.

        Returns:
            The first matching GeoJSON Feature dict, or None.
        """
        for source in self._sources:
            result = source.get_by_id(feature_id)
            if result is not None:
                return result
        return None

    def get_available_types(self) -> list[str]:
        """
        Return the union of all sources' available types, sorted.

        Returns:
            Sorted list of unique type strings.
        """
        types: set[str] = set()
        for source in self._sources:
            types.update(source.get_available_types())
        return sorted(types)
