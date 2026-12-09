"""
Composite data source that aggregates results from multiple GeoDataSource instances.

Queries are forwarded to every registered source and results are merged in order.
"""

import asyncio
from typing import Protocol, runtime_checkable

from geojson import Feature

from ..models import GeometryFormat
from .location_types import TYPE_HINT_IGNORED, get_hinted_types
from .protocol import GeoDataSource
from .text import normalize_name


def _format_arg(geometry_format: GeometryFormat) -> dict[str, GeometryFormat]:
    """Return the geometry format argument for a source: none for GeoJSON, so a source without the parameter works."""
    return {} if geometry_format == "geojson" else {"geometry_format": geometry_format}


def _without_ignored_hints(merged: list[Feature], name: str, type: str | None) -> list[Feature]:
    """
    Drop the features a source returned despite the *type* hint when another source has one of that type.

    A source with no feature of the hinted type returns its exact-name matches of any type,
    marked: they are dropped when another source has a feature of the hinted type whose name
    contains the query's words, as a source does on its own rows. A fuzzy match of the hinted
    type is likely another place: the exact names stay.
    """
    if type is None:
        return merged
    hinted_types = get_hinted_types(type)
    words = set(normalize_name(name).split())
    # A custom source may return a feature without properties.
    properties = [f.get("properties") or {} for f in merged]
    if any(
        p.get("type") in hinted_types and words <= set(normalize_name(str(p.get("name", ""))).split())
        for p in properties
    ):
        return [f for f, p in zip(merged, properties, strict=True) if not p.get(TYPE_HINT_IGNORED)]
    return merged


@runtime_checkable
class _Preloadable(Protocol):
    def preload(self) -> None: ...


@runtime_checkable
class _AsyncSearchable(Protocol):
    async def asearch(self, name: str, **kwargs) -> list[Feature]: ...


async def _asearch(source: GeoDataSource, name: str, **kwargs) -> list[Feature]:
    """Search *source* without blocking the event loop: its asearch if it has one, else its search in a thread."""
    if isinstance(source, _AsyncSearchable):
        return await source.asearch(name, **kwargs)
    return await asyncio.to_thread(source.search, name, **kwargs)


class CompositeDataSource:
    """
    Fan-out datasource that delegates to an ordered list of GeoDataSource instances.

    ``search`` queries every registered source and merges results in order.
    ``asearch`` does the same without blocking the event loop.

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
            type: Optional type hint passed through to every source. The features a
                  source returned despite the hint (marked ``type_hint_ignored``) are
                  dropped when another source has a feature of the hinted type whose
                  name contains all the words of *name*. They are kept beside a fuzzy
                  match of the hinted type.
            max_results: Maximum results per source.
            geometry_format: Format of the features' geometries, passed to every source. Not
                passed when "geojson", so that a source written before the parameter still works.

        Returns:
            List of Feature dicts, merged from all sources, their geometry in ``geometry_format``.
        """
        merged: list[Feature] = []

        for source in self._sources:
            merged.extend(source.search(name, type=type, max_results=max_results, **_format_arg(geometry_format)))

        return _without_ignored_hints(merged, name, type)

    async def asearch(
        self,
        name: str,
        type: str | None = None,
        max_results: int = 10,
        geometry_format: GeometryFormat = "geojson",
    ) -> list[Feature]:
        """
        Async counterpart to :meth:`search`: the sources are searched at once, and merged in order.

        A source's ``asearch`` is awaited when it has one (``PostGISDataSource``); otherwise its
        ``search`` runs in a worker thread.
        """
        results = await asyncio.gather(
            *(
                _asearch(source, name, type=type, max_results=max_results, **_format_arg(geometry_format))
                for source in self._sources
            )
        )
        return _without_ignored_hints([feature for features in results for feature in features], name, type)

    def get_by_id(self, feature_id: str, geometry_format: GeometryFormat = "geojson") -> Feature | None:
        """
        Get a feature by ID, trying each source in order.

        Args:
            feature_id: Unique identifier to look up.
            geometry_format: Format of the feature's geometry, passed to the sources as by ``search``.

        Returns:
            The first matching Feature dict, its geometry in ``geometry_format``, or None.
        """
        for source in self._sources:
            result = source.get_by_id(feature_id, **_format_arg(geometry_format))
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
