from dataclasses import dataclass

from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter
from sqlalchemy import Engine, create_engine, text

from etter.datasources import CompositeDataSource, PostGISDataSource
from etter.datasources.ign_bdcarto import IGN_BDCARTO_TYPE_MAP
from etter.datasources.swissnames3d import OBJEKTART_TYPE_MAP
from etter.parser import GeoFilterParser

from .config import Settings


@dataclass(slots=True)
class AppContext:
    settings: Settings
    engine: Engine
    datasource: CompositeDataSource
    parser: GeoFilterParser

    def close(self) -> None:
        self.engine.dispose()


def build_context(settings: Settings) -> AppContext:
    engine = create_engine(settings.etter_db_url.get_secret_value(), pool_pre_ping=True)
    try:
        datasource = CompositeDataSource(
            PostGISDataSource(
                connection=engine,
                table=settings.swissnames3d_qualified_table,
                type_map=OBJEKTART_TYPE_MAP,
            ),
            PostGISDataSource(
                connection=engine,
                table=settings.ign_bdcarto_qualified_table,
                type_map=IGN_BDCARTO_TYPE_MAP,
            ),
        )

        rate_limiter = InMemoryRateLimiter(
            requests_per_second=settings.llm_requests_per_second,
            max_bucket_size=settings.llm_max_bucket_size,
        )
        llm = init_chat_model(
            model=settings.llm_model,
            temperature=0,
            **({"reasoning_effort": settings.llm_reasoning_effort} if settings.llm_reasoning_effort else {}),
            api_key=settings.llm_api_key.get_secret_value(),
            max_tokens=settings.llm_max_tokens,
            timeout=settings.llm_timeout_seconds,
            rate_limiter=rate_limiter,
        )
        parser = GeoFilterParser(llm, datasource=datasource)
    except Exception:
        engine.dispose()
        raise

    return AppContext(settings=settings, engine=engine, datasource=datasource, parser=parser)


def ping_engine(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
