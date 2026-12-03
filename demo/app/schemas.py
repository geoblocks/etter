from typing import Annotated, Any

from pydantic import BaseModel, Field

from etter.models import GeoQuery

QueryString = Annotated[str, Field(min_length=1, max_length=300)]


class QueryRequest(BaseModel):
    query: QueryString


class QueryResponse(BaseModel):
    query: str
    geo_query: GeoQuery
    result: dict[str, Any]
