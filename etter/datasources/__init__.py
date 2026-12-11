"""
Geographic data source layer for resolving location names to geometries.

Provides a Protocol-based interface (GeoDataSource) and concrete implementations:
SwissNames3DSource, SwissBoundaries3DSource, IGNBDCartoSource, PostGISDataSource,
and CompositeDataSource.

Also the type map of each built-in dataset, usable as the ``type_map`` of a PostGISDataSource
over a table of the same data, and the type helpers ``get_matching_types`` and ``MERGE_TYPES``.
"""

from .composite import CompositeDataSource
from .ign_bdcarto import IGN_BDCARTO_TYPE_MAP, IGNBDCartoSource
from .location_types import MERGE_TYPES, LocationTypeName, TypeMap, get_matching_types
from .postgis import PostGISDataSource
from .protocol import GeoDataSource
from .swissboundaries3d import OBJEKTART_TYPE_MAP as SWISSBOUNDARIES3D_TYPE_MAP
from .swissboundaries3d import SwissBoundaries3DSource
from .swissnames3d import OBJEKTART_TYPE_MAP as SWISSNAMES3D_TYPE_MAP
from .swissnames3d import SwissNames3DSource

__all__ = [
    "IGN_BDCARTO_TYPE_MAP",
    "MERGE_TYPES",
    "SWISSBOUNDARIES3D_TYPE_MAP",
    "SWISSNAMES3D_TYPE_MAP",
    "CompositeDataSource",
    "GeoDataSource",
    "IGNBDCartoSource",
    "LocationTypeName",
    "PostGISDataSource",
    "SwissBoundaries3DSource",
    "SwissNames3DSource",
    "TypeMap",
    "get_matching_types",
]
