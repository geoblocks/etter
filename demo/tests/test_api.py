import contextlib

from fastapi.testclient import TestClient

from demo.app import create_app
from demo.app.config import Settings
from demo.app.context import AppContext
from etter.models import ConfidenceScore, GeoQuery, ReferenceLocation, SpatialRelation


class FakeEngine:
    def connect(self):
        return contextlib.nullcontext(FakeConnection())

    def dispose(self):
        pass


class FakeConnection:
    def execute(self, _statement):
        return self


class FakeDatasource:
    def __init__(self, features):
        self.features = features

    def preload(self):
        pass

    def search(self, _name, **_kwargs):
        return self.features


class FakeParser:
    def __init__(self, geo_query=None, error=None):
        self.geo_query = geo_query
        self.error = error

    async def aparse(self, _query):
        if self.error:
            raise self.error
        return self.geo_query

    async def parse_stream(self, _query):
        yield {"type": "start"}
        yield {"type": "data-response", "content": self.geo_query.model_dump()}
        yield {"type": "finish"}


def make_settings():
    return Settings(
        llm_api_key="test-key",
        etter_db_url="postgresql+psycopg2://user:pass@localhost:5432/geodata",
    )


def make_geo_query():
    return GeoQuery(
        spatial_relation=SpatialRelation(relation="in", category="containment"),
        reference_location=ReferenceLocation(name="Lausanne", type="city"),
        confidence_breakdown=ConfidenceScore(
            overall=0.9,
            location_confidence=0.9,
            relation_confidence=0.9,
            reasoning="test",
        ),
    )


def make_app(monkeypatch, *, features=None, error=None):
    settings = make_settings()
    context = AppContext(
        settings=settings,
        engine=FakeEngine(),
        datasource=FakeDatasource(features or []),
        parser=FakeParser(geo_query=make_geo_query(), error=error),
    )
    monkeypatch.setattr(
        "demo.app.services.apply_spatial_relation", lambda *_args, **_kwargs: {"type": "Point", "coordinates": [0, 0]}
    )
    return create_app(settings, context_factory=lambda _settings: context)


def test_healthz(monkeypatch):
    app = make_app(monkeypatch)
    with TestClient(app) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz(monkeypatch):
    app = make_app(monkeypatch)
    with TestClient(app) as client:
        response = client.get("/readyz")
    assert response.status_code == 200


def test_query(monkeypatch):
    app = make_app(
        monkeypatch,
        features=[
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [6.63, 46.52]},
                "properties": {"name": "Lausanne", "type": "city"},
            }
        ],
    )
    with TestClient(app) as client:
        response = client.post("/api/query", json={"query": "in Lausanne"})
    assert response.status_code == 200
    assert response.json()["geo_query"]["reference_location"]["name"] == "Lausanne"


def test_query_stream(monkeypatch):
    app = make_app(
        monkeypatch,
        features=[
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [6.63, 46.52]},
                "properties": {"name": "Lausanne", "type": "city"},
            }
        ],
    )
    with TestClient(app) as client:
        response = client.post("/api/query/stream", json={"query": "in Lausanne"})
    assert response.status_code == 200
    assert '"type":"result"' in response.text


def test_query_location_not_found(monkeypatch):
    app = make_app(monkeypatch)
    with TestClient(app) as client:
        response = client.post("/api/query", json={"query": "in Nowhere"})
    assert response.status_code == 404


def test_query_hides_internal_errors(monkeypatch):
    app = make_app(monkeypatch, error=RuntimeError("secret detail"))
    with TestClient(app) as client:
        response = client.post("/api/query", json={"query": "in Lausanne"})
    assert response.status_code == 500
    assert "secret detail" not in response.text
