"""
Tests for CompositeDataSource.
"""

import pytest
from geojson import Feature, Point

from etter.datasources.composite import CompositeDataSource


def make_feature(name: str, type: str | None, fid: str, hint_ignored: bool = False) -> Feature:
    """Build a feature; *hint_ignored* marks it as a source's exact-name fallback."""
    feature = Feature(
        id=fid,
        geometry=Point((6.0, 46.0)),
        properties={"name": name, "type": type, "confidence": 1.0},
    )
    if hint_ignored:
        feature["properties"]["type_hint_ignored"] = True
    return feature


class StubSource:
    """Minimal GeoDataSource stub backed by a fixed list of features."""

    def __init__(self, features: list[Feature], types: list[str] | None = None):
        self._features = features
        self._types = types or []

    def search(self, _name: str, type: str | None = None, max_results: int = 10) -> list[Feature]:  # noqa: ARG002
        return self._features[:max_results]

    def get_by_id(self, feature_id: str) -> Feature | None:
        return next((f for f in self._features if f["id"] == feature_id), None)

    def get_available_types(self) -> list[str]:
        return self._types


class FormatStub(StubSource):
    """Stub source that takes a geometry format and records it."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.geometry_formats: list[str] = []

    def search(self, _name: str, type: str | None = None, max_results: int = 10, geometry_format: str = "geojson"):  # noqa: ARG002
        self.geometry_formats.append(geometry_format)
        return self._features[:max_results]

    def get_by_id(self, feature_id: str, geometry_format: str = "geojson") -> Feature | None:
        self.geometry_formats.append(geometry_format)
        return super().get_by_id(feature_id)


class AsyncStub(StubSource):
    """Stub source with an async search, which records the arguments it gets."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.calls: list[dict] = []

    async def asearch(self, name: str, **kwargs) -> list[Feature]:
        self.calls.append({"name": name, **kwargs})
        return self._features[: kwargs["max_results"]]


class PreloadableStub(StubSource):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.preloaded = False

    def preload(self) -> None:
        self.preloaded = True


# --- construction ---


def test_requires_at_least_one_source():
    with pytest.raises(ValueError):
        CompositeDataSource()


# --- search ---


def test_search_merges_results_from_all_sources():
    a = make_feature("Rhône", "river", "a1")
    b = make_feature("Rhône", "river", "b1")
    composite = CompositeDataSource(StubSource([a]), StubSource([b]))
    results = composite.search("Rhône")
    assert len(results) == 2
    assert results[0]["id"] == "a1"
    assert results[1]["id"] == "b1"


@pytest.mark.parametrize(
    ("name", "type", "typed_name"),
    [
        ("Bern", "canton", "Bern"),
        ("Neuchâtel", "lake", "Lac de Neuchâtel"),
        ("Rhône", "river", "le Rhône"),
    ],
)
def test_search_type_hint_drops_other_sources_fallback(name, type, typed_name):
    """A source that ignored the type hint adds nothing when another has a name of the type containing the query."""
    typed = make_feature(typed_name, type, "a1")
    fallback = make_feature(name, "city", "b1", hint_ignored=True)
    composite = CompositeDataSource(StubSource([typed]), StubSource([fallback]))
    assert composite.search(name, type=type) == [typed]


def test_search_type_hint_keeps_fallback_beside_a_fuzzy_match():
    """A fuzzy match of the hinted type is likely another place: the exact name of another type stays."""
    region = make_feature("Emmental-Oberaargau", "region", "a1")
    valley = make_feature("Emmental", "valley", "b1", hint_ignored=True)
    composite = CompositeDataSource(StubSource([region]), StubSource([valley]))
    assert composite.search("Emmental", type="region") == [region, valley]


@pytest.mark.parametrize("other_type", [None, "See", "city"])
def test_search_type_hint_keeps_unmarked_features(other_type):
    """A source that does not filter by type (no types, raw types, a ranking hint) keeps its features."""
    lake = make_feature("Thunersee", "lake", "a1")
    other = make_feature("Thunersee", other_type, "b1")
    composite = CompositeDataSource(StubSource([lake]), StubSource([other]))
    assert composite.search("Thunersee", type="lake") == [lake, other]


def test_search_type_hint_takes_features_without_properties():
    """A custom source may return a feature whose properties are missing."""
    bare = Feature(id="a1", geometry=Point((6.0, 46.0)))
    bare["properties"] = None
    assert CompositeDataSource(StubSource([bare])).search("Bern", type="canton") == [bare]


def test_search_type_hint_keeps_fallback_when_no_source_matched_it():
    """When no source has the hinted type, the exact-name fallbacks of every source are kept."""
    a = make_feature("Emmental", "valley", "a1", hint_ignored=True)
    b = make_feature("Emmental", "area", "b1", hint_ignored=True)
    composite = CompositeDataSource(StubSource([a]), StubSource([b]))
    assert composite.search("Emmental", type="region") == [a, b]


def test_search_max_results_applied_per_source():
    """Each source is capped independently; all sources are always queried."""
    features_a = [make_feature("Rhône", "river", f"a{i}") for i in range(5)]
    features_b = [make_feature("Rhône", "river", f"b{i}") for i in range(5)]
    composite = CompositeDataSource(StubSource(features_a), StubSource(features_b))
    results = composite.search("Rhône", max_results=3)
    # source A returns 3, source B returns 3 → 6 total
    assert len(results) == 6
    assert results[0]["id"] == "a0"
    assert results[3]["id"] == "b0"


def test_search_second_source_queried_when_first_fills_quota():
    """Regression for the short-circuit bug fixed in this codebase."""
    features_a = [make_feature("Rhône", "river", f"a{i}") for i in range(10)]
    b = make_feature("Rhône", "river", "b0")
    composite = CompositeDataSource(StubSource(features_a), StubSource([b]))
    results = composite.search("Rhône", max_results=10)
    ids = [f["id"] for f in results]
    assert "b0" in ids


def test_search_empty_source_skipped():
    b = make_feature("Geneva", "city", "b1")
    composite = CompositeDataSource(StubSource([]), StubSource([b]))
    results = composite.search("Geneva")
    assert len(results) == 1
    assert results[0]["id"] == "b1"


def test_search_passes_type_and_name_to_sources():
    received = {}

    class CapturingSource:
        def search(self, name, type=None, max_results=10):  # noqa: ARG002
            received["name"] = name
            received["type"] = type
            return []

        def get_by_id(self, _fid):
            return None

        def get_available_types(self):
            return []

    composite = CompositeDataSource(CapturingSource())
    composite.search("Bern", type="city")
    assert received == {"name": "Bern", "type": "city"}


def test_search_passes_the_geometry_format():
    """A geometry format is passed to every source; GeoJSON, the default, is not passed at all."""
    stub = FormatStub([make_feature("Rhône", "river", "a1")])
    composite = CompositeDataSource(stub, StubSource([make_feature("Rhône", "river", "b1")]))
    composite.search("Rhône", geometry_format="geojson")
    assert stub.geometry_formats == ["geojson"]
    with pytest.raises(TypeError):
        composite.search("Rhône", geometry_format="wkb")  # StubSource takes no format
    assert stub.geometry_formats == ["geojson", "wkb"]


# --- asearch ---


@pytest.fixture
def anyio_backend():
    # asearch gathers the sources with asyncio, as LangChain's own async API does.
    return "asyncio"


@pytest.mark.anyio
async def test_asearch_merges_async_and_sync_sources_in_order():
    """A source's asearch is awaited, a source without one is searched in a thread; results keep the order."""
    async_source = AsyncStub([make_feature("Bern", "city", "a1")])
    composite = CompositeDataSource(StubSource([make_feature("Bern", "city", "b1")]), async_source)
    results = await composite.asearch("Bern", type="city", max_results=5)
    assert [f["id"] for f in results] == ["b1", "a1"]
    assert async_source.calls == [{"name": "Bern", "type": "city", "max_results": 5}]


@pytest.mark.anyio
async def test_asearch_passes_the_geometry_format():
    """As search does, asearch passes a format other than GeoJSON to every source."""
    async_source = AsyncStub([make_feature("Rhône", "river", "a1")])
    await CompositeDataSource(async_source).asearch("Rhône", geometry_format="wkb")
    assert async_source.calls[0]["geometry_format"] == "wkb"


@pytest.mark.anyio
async def test_asearch_type_hint_drops_other_sources_fallback():
    """As search does, asearch drops a source's exact-name fallback when another has a name of the hinted type."""
    typed = make_feature("Lac de Neuchâtel", "lake", "a1")
    fallback = make_feature("Neuchâtel", "city", "b1", hint_ignored=True)
    composite = CompositeDataSource(AsyncStub([typed]), StubSource([fallback]))
    assert await composite.asearch("Neuchâtel", type="lake") == [typed]


# --- get_by_id ---


def test_get_by_id_returns_first_match():
    a = make_feature("Lausanne", "city", "x1")
    b = make_feature("Lausanne", "city", "x1")  # same id, second source
    composite = CompositeDataSource(StubSource([a]), StubSource([b]))
    result = composite.get_by_id("x1")
    assert result is a


def test_get_by_id_falls_through_to_second_source():
    a = make_feature("Bern", "city", "a1")
    b = make_feature("Zurich", "city", "b1")
    composite = CompositeDataSource(StubSource([a]), StubSource([b]))
    result = composite.get_by_id("b1")
    assert result is b


def test_get_by_id_passes_the_geometry_format():
    """As for search: a format is passed to the sources, GeoJSON is not passed at all."""
    stub = FormatStub([make_feature("Bern", "city", "a1")])
    composite = CompositeDataSource(stub, StubSource([]))
    assert composite.get_by_id("a1") is not None
    assert composite.get_by_id("a1", geometry_format="wkb") is not None
    assert stub.geometry_formats == ["geojson", "wkb"]


def test_get_by_id_returns_none_when_not_found():
    composite = CompositeDataSource(StubSource([]))
    assert composite.get_by_id("missing") is None


# --- get_available_types ---


def test_get_available_types_returns_union():
    composite = CompositeDataSource(
        StubSource([], types=["city", "lake"]),
        StubSource([], types=["lake", "river"]),
    )
    assert composite.get_available_types() == ["city", "lake", "river"]


def test_get_available_types_sorted():
    composite = CompositeDataSource(
        StubSource([], types=["river", "city"]),
        StubSource([], types=["lake"]),
    )
    types = composite.get_available_types()
    assert types == sorted(types)


# --- preload ---


def test_preload_calls_preloadable_sources():
    p = PreloadableStub([])
    s = StubSource([])
    composite = CompositeDataSource(p, s)
    composite.preload()
    assert p.preloaded is True


def test_preload_skips_non_preloadable_sources():
    s = StubSource([])
    composite = CompositeDataSource(s)
    composite.preload()  # must not raise
