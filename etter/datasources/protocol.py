"""
Protocol definition for geographic data sources.

Any class implementing this Protocol can be used as a datasource,
without needing to inherit from a base class (structural typing).
"""

from typing import Protocol

from geojson import Feature

from ..models import GeometryFormat


class GeoDataSource(Protocol):
    """
    Protocol for geographic data sources.

    Implementations resolve location names to geographic features.
    Features are returned as standard GeoJSON Feature objects (dicts) in WGS84 (EPSG:4326).

    Example of returned feature:
        {
            "type": "Feature",
            "id": "uuid-123",
            "geometry": {"type": "Point", "coordinates": [8.5, 47.3]},
            "bbox": [8.4, 47.3, 8.6, 47.4],
            "properties": {
                "name": "Zürich",
                "type": "city",
                "confidence": 1.0,
                ...
            }
        }
    """

    def search(
        self,
        name: str,
        type: str | None = None,
        max_results: int = 10,
        geometry_format: GeometryFormat = "geojson",
    ) -> list[Feature]:
        """
        Search for geographic features by name.

        Args:
            name: Location name to search for (e.g., "Lake Geneva", "Bern").
            type: Optional type filter. Accepts a concrete type or a category
                  (e.g. "lake", "city", "water"); a category matches all concrete
                  types within it. When provided, only features of matching types
                  are returned, unless the name matches exactly and no feature of
                  that name has a matching type: the features of a matching type
                  whose name contains it are then returned ("Lac de Neuchâtel" for
                  "Neuchâtel" as a lake), else the type is a guess that turned out
                  wrong, and the exact matches are returned, each with
                  ``type_hint_ignored: True`` in its properties.
            max_results: Maximum number of results to return.
            geometry_format: Format of the features' geometries: "geojson" (default), "wkt",
                "wkb" (hex-encoded) or "shapely", as ``apply_spatial_relation`` reads them.
                A source that reads its geometries in another format than GeoJSON (a database
                returning WKB) can skip the GeoJSON round trip.

        Returns:
            List of matching Feature dicts, ranked by relevance, their geometry in
            ``geometry_format``.
            Returns empty list if no matches found.
        """
        ...

    def get_by_id(self, feature_id: str, geometry_format: GeometryFormat = "geojson") -> Feature | None:
        """
        Get a specific feature by its unique identifier.

        Args:
            feature_id: Unique identifier from the data source.
            geometry_format: Format of the feature's geometry, as for ``search``.

        Returns:
            The matching Feature dict, its geometry in ``geometry_format``, or None if not found.
        """
        ...

    def get_available_types(self) -> list[str]:
        """
        Get list of concrete geographic types this datasource can return.

        Returns a list of concrete type values (e.g., "lake", "city", "restaurant")
        that this datasource uses in the "type" property of returned features.
        These types can be matched against the location type hierarchy for fuzzy matching.

        The returned types should be a subset of or mapped to the standard location
        type hierarchy defined in location_types.TYPE_HIERARCHY.

        Returns:
            List of concrete type strings (e.g., ["lake", "river", "city", "mountain"]).
            Empty list if this datasource does not provide type information.

        Example:
            >>> source = SwissNames3DSource("data/")
            >>> types = source.get_available_types()
            >>> print(types)
            ['lake', 'river', 'city', 'mountain', 'peak', 'hill', ...]
        """
        ...
