import asyncio
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .config import Settings
from .context import AppContext, build_context
from .routes import router

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    context_factory: Callable[[Settings], AppContext] = build_context,
) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.context = None
        app.state.startup_error = None
        context = None
        try:
            context = await asyncio.to_thread(context_factory, settings)
            await asyncio.to_thread(context.datasource.preload)
        except Exception as exc:
            logger.exception("Application initialization failed")
            app.state.startup_error = str(exc)
            if context is not None:
                await asyncio.to_thread(context.close)
        else:
            app.state.context = context

        yield

        context = app.state.context
        if context is not None:
            await asyncio.to_thread(context.close)

    app = FastAPI(title="etter Demo", lifespan=lifespan)
    app.state.settings = settings
    app.state.context = None
    app.state.startup_error = None

    if settings.cors_allow_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_allow_origins,
            allow_credentials=False,
            allow_methods=["GET", "HEAD", "POST"],
            allow_headers=["Content-Type"],
        )

    @app.middleware("http")
    async def add_request_metadata(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    app.include_router(router)
    app.frontend("/", directory=STATIC_DIR)
    return app
