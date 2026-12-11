"""
Composite data source that aggregates results from multiple GeoDataSource instances.

Queries are forwarded to every registered source and results are merged in order.
"""

from typing import Protocol, runtime_checkable

from geojson import Feature

from ..models import GeometryFormat
from .protocol import GeoDataSource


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
        geometry_format: GeometryFormat = "geojson",
    ) -> list[Feature]:
        """
        Search all registered sources and return merged.

        Args:
            name: Location name to search for.
            type: Optional type hint passed through to every source.
            max_results: Maximum results per source.
            geometry_format: Format of the features' geometries, passed to every source. Not
                passed when "geojson", so that a source written before the parameter still works.

        Returns:
            List of Feature dicts, merged from all sources, their geometry in ``geometry_format``.
        """
        merged: list[Feature] = []

        format_arg = {} if geometry_format == "geojson" else {"geometry_format": geometry_format}
        for source in self._sources:
            merged.extend(source.search(name, type=type, max_results=max_results, **format_arg))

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
