import asyncio
import logging
import time
from collections.abc import AsyncIterable
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.sse import EventSourceResponse

from etter.exceptions import (
    LLMInvocationError,
    NoReferenceLocationError,
    ParsingError,
)
from etter.exceptions import (
    ValidationError as EtterValidationError,
)
from etter.models import GeoQuery

from .context import AppContext, ping_engine
from .schemas import QueryRequest, QueryResponse
from .services import LocationNotFoundError, build_result_features, run_geo_query

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_context(request: Request) -> AppContext:
    context = getattr(request.app.state, "context", None)
    if context is None:
        raise HTTPException(status_code=503, detail="Service not ready")
    return context


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request) -> dict[str, str]:
    context = getattr(request.app.state, "context", None)
    if context is None:
        raise HTTPException(status_code=503, detail="Service not ready")
    try:
        await asyncio.to_thread(ping_engine, context.engine)
    except Exception:
        logger.exception("Database readiness check failed")
        raise HTTPException(status_code=503, detail="Database not ready") from None
    return {"status": "ok"}


@router.post("/api/query")
async def process_query(payload: QueryRequest, request: Request) -> QueryResponse:
    context = _get_context(request)
    try:
        return await run_geo_query(context, payload.query)
    except LocationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except NoReferenceLocationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except EtterValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except LLMInvocationError:
        logger.exception("LLM invocation failed")
        raise HTTPException(status_code=502, detail="LLM provider error") from None
    except ParsingError:
        logger.exception("LLM response could not be parsed")
        raise HTTPException(status_code=502, detail="LLM response could not be parsed") from None
    except TimeoutError:
        logger.warning("Query timed out")
        raise HTTPException(status_code=504, detail="Query timed out") from None
    except Exception:
        logger.exception("Error processing query")
        raise HTTPException(status_code=500, detail=f"Internal error (request {_request_id(request)})") from None


@router.post("/api/query/stream", response_class=EventSourceResponse)
async def process_query_stream(payload: QueryRequest, request: Request) -> AsyncIterable[dict[str, Any]]:
    context = _get_context(request)
    try:
        geo_query_result = None
        parse_start = time.perf_counter()

        async for event in context.parser.parse_stream(payload.query):
            if await request.is_disconnected():
                return
            if event["type"] in {"error", "finish"}:
                continue
            yield event
            if event["type"] == "data-response":
                geo_query_result = event["content"]

        yield {
            "type": "reasoning",
            "content": "LLM parsing",
            "duration_ms": (time.perf_counter() - parse_start) * 1000,
        }

        if geo_query_result is None:
            yield {"type": "error", "content": "No query result produced"}
            return

        geo_query = GeoQuery.model_validate(geo_query_result)
        location_name = geo_query.reference_location.name

        yield {"type": "reasoning", "content": "Resolving location in database"}
        search_start = time.perf_counter()
        logger.info("Searching for location %r with type hint %r", location_name, geo_query.reference_location.type)
        features = await asyncio.to_thread(
            context.datasource.search,
            location_name,
            type=geo_query.reference_location.type,
        )
        logger.info(
            "Found %d features for location %r in %.2f seconds",
            len(features),
            location_name,
            time.perf_counter() - search_start,
        )

        if not features:
            yield {"type": "reasoning", "content": f"Location not found: {location_name}"}
            yield {"type": "error", "content": f"Location not found: {location_name}"}
            return

        yield {
            "type": "reasoning",
            "content": f"Found {len(features)} matching location(s)",
            "duration_ms": (time.perf_counter() - search_start) * 1000,
        }
        yield {"type": "reasoning", "content": "Computing spatial search areas"}

        spatial_start = time.perf_counter()
        result_features = await asyncio.to_thread(build_result_features, geo_query, features)
        yield {
            "type": "reasoning",
            "content": "Computed spatial relations",
            "duration_ms": (time.perf_counter() - spatial_start) * 1000,
        }

        yield {"type": "reasoning", "content": "Query processing completed"}
        yield {
            "type": "result",
            "content": {
                "query": payload.query,
                "geo_query": geo_query_result,
                "result": {"type": "FeatureCollection", "features": result_features},
            },
        }
        yield {"type": "finish"}

    except NoReferenceLocationError:
        yield {"type": "error", "content": "Query contains no reference location"}
    except EtterValidationError:
        yield {"type": "error", "content": "Query validation failed"}
    except LLMInvocationError:
        logger.exception("LLM invocation failed during streaming")
        yield {"type": "error", "content": "LLM provider error"}
    except ParsingError:
        logger.exception("LLM response could not be parsed during streaming")
        yield {"type": "error", "content": "LLM response could not be parsed"}
    except TimeoutError:
        logger.warning("Streaming query timed out")
        yield {"type": "error", "content": "Query timed out"}
    except Exception:
        logger.exception("Error during streaming")
        yield {"type": "error", "content": f"Internal error (request {_request_id(request)})"}
