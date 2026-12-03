import asyncio
from typing import Any

from etter.models import GeoQuery
from etter.spatial import apply_spatial_relation

from .context import AppContext
from .schemas import QueryResponse


class LocationNotFoundError(Exception):
    pass


def build_result_features(geo_query: GeoQuery, reference_features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    geometries = [feature["geometry"] for feature in reference_features]
    search_area = apply_spatial_relation(geometries, geo_query.spatial_relation, geo_query.buffer_config)
    reference_name = reference_features[0].get("properties", {}).get("name") if reference_features else None
    result_features = [
        {
            "type": "Feature",
            "geometry": search_area,
            "properties": {
                "role": "search_area",
                "relation": geo_query.spatial_relation.relation,
                "reference_name": reference_name,
            },
        }
    ]
    result_features.extend(reference_features)
    return result_features


async def run_geo_query(context: AppContext, query: str) -> QueryResponse:
    geo_query = await asyncio.wait_for(
        context.parser.aparse(query),
        timeout=context.settings.llm_timeout_seconds,
    )
    location_name = geo_query.reference_location.name
    features = await asyncio.to_thread(
        context.datasource.search,
        location_name,
        type=geo_query.reference_location.type,
    )
    if not features:
        raise LocationNotFoundError(f"Location '{location_name}' not found")

    result_features = await asyncio.to_thread(build_result_features, geo_query, features)
    return QueryResponse(
        query=query,
        geo_query=geo_query,
        result={"type": "FeatureCollection", "features": result_features},
    )
