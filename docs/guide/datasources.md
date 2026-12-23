# Datasources

A datasource resolves a location name (e.g. `"Lausanne"`) to a geometry. etter ships with four implementations and a composable aggregator.

All datasources implement the [`GeoDataSource`](../api/etter.html#GeoDataSource) protocol — no inheritance required.

The file-backed datasources (SwissNames3D, SwissBoundaries3D and IGN BD-CARTO) read their data with geopandas, which is not installed with etter. Install the extra to use them:

```bash
pip install "etter[files]"
```

Without it, creating one raises an `ImportError` naming the extra.

## SwissNames3D

Wraps the [swisstopo SwissNames3D](https://www.swisstopo.admin.ch/en/landscape-model-swissnames3d) dataset (Shapefile/GDB). Covers Switzerland with ~80 geographic feature types.

```python
from etter.datasources import SwissNames3DSource

source = SwissNames3DSource("data/swissnames3d/")
results = source.search("Lausanne", type="settlement", max_results=5)
```

Handles EPSG:2056 → WGS84 reprojection and fuzzy name matching automatically. Data is loaded lazily on first use.

## SwissBoundaries3D

Wraps the [swisstopo swissBOUNDARIES3D](https://www.swisstopo.admin.ch/en/landscape-model-swissboundaries3d) dataset (Shapefile). Covers Swiss administrative boundaries: cantons, municipalities, and districts.

```python
from etter.datasources import SwissBoundaries3DSource

source = SwissBoundaries3DSource("data/swissboundaries3d/")
results = source.search("Bern", type="canton")
```

If given a directory, automatically loads and concatenates all three boundary shapefiles (BEZIRKSGEBIET, HOHEITSGEBIET, KANTONSGEBIET). Handles EPSG:2056 → WGS84 reprojection and drops 3D coordinates. Data is loaded lazily on first use.

## IGN BD-CARTO

Wraps the [IGN BD-CARTO](https://cartes.gouv.fr/rechercher-une-donnee/dataset/IGNF_BD-CARTO) GeoPackage for France. Covers 14 thematic layers (administrative boundaries, hydrography, named places, protected areas, etc.).

```python
from etter.datasources import IGNBDCartoSource

source = IGNBDCartoSource("data/bdcarto/")
results = source.search("Rhône", type="water")
```

Handles Lambert-93 (EPSG:2154) → WGS84 reprojection and French article stripping (`le`, `la`, `l'`, `les`, `de`, `du`, `des`).

## PostGIS

A generic PostGIS datasource that works with any table. The connection is validated at construction time (on an async engine, at the first search).

```python
from etter.datasources import PostGISDataSource

source = PostGISDataSource(
    connection="postgresql+psycopg2://...",
    table="public.my_geodata",
    type_map={"municipality": ["COMMUNE"], "river": ["COURS_EAU"]},
)
results = source.search("Genève", type="municipality")
```

The `type_map` maps **normalized type names** (as used by etter's type system) to lists of **raw values** in the database's type column — the same direction as the maps of the built-in datasets.

Those maps are exported, so a table loaded from SwissNames3D, swissBOUNDARIES3D or BD-CARTO with its raw type values needs no map of its own:

```python
from etter.datasources import SWISSNAMES3D_TYPE_MAP, PostGISDataSource

source = PostGISDataSource(
    connection="postgresql+psycopg2://...",
    table="public.swissnames3d",
    type_map=SWISSNAMES3D_TYPE_MAP,  # or SWISSBOUNDARIES3D_TYPE_MAP, IGN_BDCARTO_TYPE_MAP
)
results = source.search("Lac Léman", type="lake")
```

`get_matching_types` (the concrete types of a type or category) and `MERGE_TYPES` (the types whose segments are merged) are exported from `etter.datasources` too, for code that queries such a table itself.

Use the `TypeMap` type alias when defining your own map to get editor auto-complete and static validation of keys:

```python
from etter.datasources import PostGISDataSource, TypeMap

my_map: TypeMap = {
    "municipality": ["COMMUNE"],
    "river": ["COURS_EAU"],
}
source = PostGISDataSource(
    connection="postgresql+psycopg2://...",
    table="public.my_geodata",
    type_map=my_map,
)
```

Keys must be valid etter type names (concrete types such as `"lake"` or category names such as `"water"`). An invalid key like `"lac"` is caught by static analysis tools (mypy, pyright) at type-check time rather than silently producing wrong results at runtime.

Install the extra for PostGIS support:

```bash
pip install "etter[postgis]"
```

The search cascade is: exact match → fuzzy (`pg_trgm`) → ILIKE. Each step returns the closest names first: the name written as the query, the most similar name (`Rhône` finds `Le Rhône` before `Vieux Rhône`), the shortest name holding the query. Each step ignores case and accents (`Rhone` finds `Rhône`) with built-in functions (PostgreSQL 13 or later, on a UTF8 database), without the `unaccent` extension. CRS reprojection is done at query time via `ST_Transform` when the stored SRID differs from 4326.

Every step compares the folded name, so an index on the bare name column is not used, and without an index each step scans the table. On a large table, index the folded name: a B-tree serves the exact step, a trigram index the fuzzy and substring steps. `sql_folded_name()` gives the expression to index:

```python
from etter.datasources.text import sql_folded_name

folded = sql_folded_name("name")  # the name column
print(f"CREATE INDEX ON public.swissnames3d (({folded}));")
print(f"CREATE INDEX ON public.swissnames3d USING gin (({folded}) gin_trgm_ops);")
print("ANALYZE public.swissnames3d;")
```

`ANALYZE` gathers the statistics of the new indexes: until the table is analysed, the planner takes any folded name to match 0.5% of the rows.

On the full SwissNames3D (442,000 names), the two indexes build in a second each and take 25 MB; a search then takes 2 to 16 ms instead of 0.1 to 1.7 s, 2 ms for a name that is not there.

Inside an event loop (e.g. a FastAPI handler), build the datasource on a SQLAlchemy `AsyncEngine` and search it with `asearch`, so the queries do not block other requests, as [`aparse`](./using-the-parser#async-parsing) does for the LLM call:

```python
from sqlalchemy.ext.asyncio import create_async_engine

source = PostGISDataSource(
    connection=create_async_engine("postgresql+asyncpg://..."),
    table="public.swissnames3d",
    type_map=SWISSNAMES3D_TYPE_MAP,
)
results = await source.asearch("Lac Léman", type="lake")
```

`asearch` takes the same arguments and returns the same features as `search`. On an async engine the table is checked at the first `asearch`, and the sync methods (`search`, `get_by_id`, `get_available_types`) raise `TypeError`. On a sync engine, `asearch` runs `search` in a worker thread.

See [`PostGISDataSource`](../api/etter.html#PostGISDataSource) for the full constructor reference.

## CompositeDataSource

Fan-out across multiple datasources. Every source is queried in order and the results are concatenated. `max_results` is passed to each source individually, so the merged list can contain up to `max_results` features per source:

```python
from etter.datasources import (
    CompositeDataSource,
    IGNBDCartoSource,
    SwissBoundaries3DSource,
    SwissNames3DSource,
)

source = CompositeDataSource(
    SwissNames3DSource("data/swissnames3d/"),
    SwissBoundaries3DSource("data/swissboundaries3d/"),
    IGNBDCartoSource("data/bdcarto/"),
)
results = source.search("Geneva", type="settlement")
```

`asearch` searches the sources at once, without blocking the event loop: it awaits the `asearch` of a source that has one (`PostGISDataSource`) and runs the `search` of the others in a worker thread. The results are merged in the sources' order, as by `search`.

## Geometry Format

`search()` and `get_by_id()` return GeoJSON geometries by default. Pass `geometry_format="wkb"` (a hex-encoded WKB string), `"wkt"` or `"shapely"` to skip writing and parsing GeoJSON on the way to `apply_spatial_relation()`, which reads them all: a canton outline comes 20 to 35 times faster as WKB:

```python
from etter import apply_spatial_relation

features = source.search("Graubünden", type="canton", geometry_format="wkb")
area = apply_spatial_relation(
    features[0]["geometry"],
    geo_query.spatial_relation,
    geo_query.buffer_config,
    geometry_format="wkb",
)
```

The GeoJSON geometries are rounded to 6 decimals (about 10 cm); the other formats keep the full precision. `CompositeDataSource` passes the format to every source, and does not pass it when it is `"geojson"`, so a custom datasource written without the parameter still works there for GeoJSON.

## Preloading

`SwissNames3DSource`, `SwissBoundaries3DSource` and `IGNBDCartoSource` load their files into memory on the first search. For the full SwissNames3D dataset that takes around ten seconds, after which searches take milliseconds. Call `preload()` at application startup so the first user query doesn't pay that cost:

```python
source = CompositeDataSource(
    SwissNames3DSource("data/swissnames3d/"),
    IGNBDCartoSource("data/bdcarto/"),
)
source.preload()  # loads every source that supports preloading
```

`PostGISDataSource` has nothing to preload: it queries the database on every search.

## Type System

All datasources share a common type hierarchy for fuzzy type matching. Query with a category and it matches all concrete types within it:

| Category | Concrete types (examples) |
|----------|--------------------------|
| `water` | `lake`, `river`, `pond`, `spring`, `glacier` |
| `landforms` | `mountain`, `peak`, `hill`, `pass`, `valley` |
| `mountain` | `mountain`, `peak`, `massif`, `hill` |
| `natural` | `cave`, `forest`, `nature_reserve` |
| `island` | `island`, `peninsula` |
| `settlement` | `city`, `town`, `village`, `hamlet` |
| `administrative` | `country`, `canton`, `municipality`, `region` |
| `transport` | `train_station`, `airport`, `road`, `bridge` |
| `building` | `building`, `tower`, `monument`, `fountain` |
| `amenity` | `restaurant`, `hospital`, `school`, `park` |
| `infrastructure` | `power_plant`, `landfill`, `quarry` |
| `other` | `viewpoint`, `field_name`, `historical_site` |

```python
# Matches lake, river, pond, spring, ...
source.search("Morat", type="water")

# Matches only "lake"
source.search("Morat", type="lake")
```

In all bundled datasources `type` is a filter, not a ranking hint: features of other types are dropped, and a name that is neither a category nor a known type only matches features whose type is exactly that string.

One exception, because the type the LLM infers can be wrong: when the name matches exactly and no feature of that name has the hinted type, the features of the hinted type whose name contains it are returned: "Neuchâtel" hinted as a `lake` returns "Lac de Neuchâtel", not the city. Without any, the type is ignored and all the exact matches are returned: "Emmental" hinted as a `region` returns the valley of that name. These features carry `type_hint_ignored: true` in their `properties`, so check it before treating `features[0]` as a feature of the type you asked for. A wrong hint on an exact name costs what a search without `type` costs. A fuzzy match of another type is still dropped, as it is likely another place: a search can then come back empty; retry without `type` for a name-only search.

See [`location_types.py`](https://github.com/geoblocks/etter/blob/main/etter/datasources/location_types.py) for the complete hierarchy.

### TypeMap

`TypeMap` is a type alias (`dict[LocationTypeName, list[str]]`) that restricts dictionary keys to known etter type names. Use it when defining a `type_map` for `PostGISDataSource` or when building your own datasource map:

```python
from etter.datasources import TypeMap

# Editors auto-complete the keys; static checkers flag unknown keys.
my_map: TypeMap = {
    "lake": ["LAC", "RETENUE"],
    "river": ["COURS_EAU"],
}
```

`LocationTypeName` is the underlying `Literal[...]` type covering all concrete types (e.g. `"lake"`, `"mountain"`) and all category names (e.g. `"water"`, `"landforms"`). Both are importable from `etter.datasources`.

## Implementing a Custom Datasource

Any class with `search`, `get_by_id` and `get_available_types` methods matching the protocol qualifies:

```python
from etter import GeometryFormat


class MyDataSource:
    def get_available_types(self) -> list[str]:
        return ["city", "river", "lake"]

    def search(
        self,
        name: str,
        type: str | None = None,
        max_results: int = 10,
        geometry_format: GeometryFormat = "geojson",
    ) -> list[dict]:
        # Return Feature dicts in WGS84, best match first, their geometry in geometry_format
        ...

    def get_by_id(self, feature_id: str, geometry_format: GeometryFormat = "geojson") -> dict | None:
        # Return a feature by its unique ID, its geometry in geometry_format
        ...
```

Return features the way the bundled datasources do, so they can be mixed in a `CompositeDataSource`:

- coordinates in WGS84 (EPSG:4326), since `apply_spatial_relation()` expects them;
- the geometry in the [format asked for](#geometry-format): `convert_feature_geometry()` from `etter` writes a GeoJSON feature's geometry in any of them;
- a unique `id`, which `get_by_id()` looks up;
- `name`, `type` and `confidence` in `properties`, with `type` taken from the [type hierarchy](#type-system);
- `type_hint_ignored: true` in `properties` on the features returned although their type is not the hinted one, if your datasource falls back on the exact name as the bundled ones do. `CompositeDataSource` drops the features so marked when another source has a feature of the hinted type whose name contains the searched one, and only those: a datasource that ranks by `type` instead of filtering keeps its results.

`get_available_types()` lists the concrete types your datasource returns; `GeoFilterParser(datasource=...)` passes them to the LLM so it infers types your datasource can match. See [`GeoDataSource`](../api/etter.html#GeoDataSource) for the full protocol definition.
