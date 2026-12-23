# Changelog

## [0.12.1](https://github.com/geoblocks/etter/compare/v0.12.0...v0.12.1) (2026-12-23)


### Bug Fixes

* default to gpt-6-luna and update the distance tests ([#436](https://github.com/geoblocks/etter/issues/436)) ([e262fe0](https://github.com/geoblocks/etter/commit/e262fe0d66d6a86d4b353bb92dafaeaa146c2b3e))

## [0.12.0](https://github.com/geoblocks/etter/compare/v0.11.0...v0.12.0) (2026-12-14)


### Features

* search a PostGIS datasource on an async engine with asearch ([#429](https://github.com/geoblocks/etter/issues/429)) ([7d11120](https://github.com/geoblocks/etter/commit/7d11120fd97e6dd342729d1a75c9422267bff3ae))


### Bug Fixes

* leave a leading English article out of the location name ([#432](https://github.com/geoblocks/etter/issues/432)) ([bc2d073](https://github.com/geoblocks/etter/commit/bc2d073f0a570c5982adaaa379593490f0bb6aa9))


### Documentation

* link the live demo in the README ([#409](https://github.com/geoblocks/etter/issues/409)) ([ae52132](https://github.com/geoblocks/etter/commit/ae521326f0212eed86baadac55c3004a56554313))

## [0.11.0](https://github.com/geoblocks/etter/compare/v0.10.0...v0.11.0) (2026-12-11)


### Features

* count massifs and hills as mountains in the type hierarchy ([#426](https://github.com/geoblocks/etter/issues/426)) ([67d6d1f](https://github.com/geoblocks/etter/commit/67d6d1f2a56a9182202aece331528cd079ac2104))
* **demo:** split app config and add deployment images ([#406](https://github.com/geoblocks/etter/issues/406)) ([09972e1](https://github.com/geoblocks/etter/commit/09972e1d081202859fce09ac5237f7f5d9d69ebb))
* export the dataset type maps and type helpers from etter.datasources ([#428](https://github.com/geoblocks/etter/issues/428)) ([fc8f9aa](https://github.com/geoblocks/etter/commit/fc8f9aa1e62ae91a7053d409ae99b91db737bb07))
* let datasources return geometries as WKB, WKT or shapely ([#423](https://github.com/geoblocks/etter/issues/423)) ([daf2e9a](https://github.com/geoblocks/etter/commit/daf2e9ab478905e4cc30fc9a9c4b499f13a6906d))


### Bug Fixes

* match accented names in PostGIS without the unaccent extension ([#424](https://github.com/geoblocks/etter/issues/424)) ([9296d91](https://github.com/geoblocks/etter/commit/9296d91c0b2d9c425dc1e4a2dfcc4f44cec60d9e))
* rank PostGIS matches so the closest name comes first ([#425](https://github.com/geoblocks/etter/issues/425)) ([aa5b120](https://github.com/geoblocks/etter/commit/aa5b12043f027f913a4d7d21baac8bf08e44f8da))
* return a place once and order fuzzy ties in the datasources ([#427](https://github.com/geoblocks/etter/issues/427)) ([2b96011](https://github.com/geoblocks/etter/commit/2b96011e50303acc09659b2df54912cb3585fae1))
* type a missing OBJEKTART as unknown, not nan ([#420](https://github.com/geoblocks/etter/issues/420)) ([55ea339](https://github.com/geoblocks/etter/commit/55ea339decfc64c6645df216978f2690467bd963))

## [0.10.0](https://github.com/geoblocks/etter/compare/v0.9.0...v0.10.0) (2026-11-19)


### Features

* return the area as a shapely geometry on request ([#391](https://github.com/geoblocks/etter/issues/391)) ([4043f41](https://github.com/geoblocks/etter/commit/4043f41754359e2e0559434587c175bf1ef2d106))

## [0.9.0](https://github.com/geoblocks/etter/compare/v0.8.0...v0.9.0) (2026-11-19)


### ⚠ BREAKING CHANGES

* etter no longer installs langchain, geopandas, pandas or rapidfuzz. Install `langchain` to use `init_chat_model`, and `etter[files]` to use SwissNames3DSource, SwissBoundaries3DSource or IGNBDCartoSource; code that imports geopandas or pandas itself must declare them.

### Features

* accept WKB input and skip work on large outlines ([#389](https://github.com/geoblocks/etter/issues/389)) ([d1122ae](https://github.com/geoblocks/etter/commit/d1122aea3485db222dfefecaff0f10bc431b7152))
* size only proximity distances to the reference area ([#388](https://github.com/geoblocks/etter/issues/388)) ([18474a8](https://github.com/geoblocks/etter/commit/18474a8c582c1f57e39b4adf9365874bd0879b7a))
* trim core dependencies to what the parser needs ([#384](https://github.com/geoblocks/etter/issues/384)) ([bdd4f2b](https://github.com/geoblocks/etter/commit/bdd4f2b8aa6ec7e73d1dfea82612904a53180a6d))


### Bug Fixes

* one-sided buffer on lines with Z coordinates ([#387](https://github.com/geoblocks/etter/issues/387)) ([c797c3b](https://github.com/geoblocks/etter/commit/c797c3b28d527ce0a50a8475f48c0c2929bc8ac8))
* replace the deprecated shapely.ops.transform ([#385](https://github.com/geoblocks/etter/issues/385)) ([1ed05c1](https://github.com/geoblocks/etter/commit/1ed05c1128bc5ad6aee69c2ed821e7b2837306f3))


### Documentation

* review and restructure the guide ([#319](https://github.com/geoblocks/etter/issues/319)) ([ca1736f](https://github.com/geoblocks/etter/commit/ca1736fb7d2ed60154191d362adc41fcff87f2ef))

## [0.8.0](https://github.com/geoblocks/etter/compare/v0.7.1...v0.8.0) (2026-09-22)


### Features

* add LLMInvocationError, concurrent parse_batch and a proper-noun rule for locations ([#313](https://github.com/geoblocks/etter/issues/313)) ([b4145ad](https://github.com/geoblocks/etter/commit/b4145adf5dfd325d75bbf2ad50247e6a97065a54))
* **demo:** guard the LLM-backed endpoints against runaway cost and abuse ([#281](https://github.com/geoblocks/etter/issues/281)) ([c634539](https://github.com/geoblocks/etter/commit/c63453948d0ddef2e7ccc5cac0374fe8476e65e4))
* expose prompt/validation helpers for combining GeoQuery with a caller's own schema ([#311](https://github.com/geoblocks/etter/issues/311)) ([035d039](https://github.com/geoblocks/etter/commit/035d039433a6264d44ee9944d81999397e0c105c))


### Bug Fixes

* fall back to a buffer for containment on point/line geometries ([#279](https://github.com/geoblocks/etter/issues/279)) ([825f306](https://github.com/geoblocks/etter/commit/825f306f1034807ef82bd4dfc58a111c0e187f7e))

## [0.7.1](https://github.com/geoblocks/etter/compare/v0.7.0...v0.7.1) (2026-08-27)


### Bug Fixes

* consolidate duplicated datasource helper code ([#277](https://github.com/geoblocks/etter/issues/277)) ([b5a1fd7](https://github.com/geoblocks/etter/commit/b5a1fd7c87f5c3d03d2bf07e9c2f6e6a49796d87))


### Performance Improvements

* filter by type before building Features in search() ([#276](https://github.com/geoblocks/etter/issues/276)) ([b455935](https://github.com/geoblocks/etter/commit/b4559351122f7e0aaf8f5a7aef2c92ccab4baa57))


### Documentation

* document commit-type visibility rules for release-please ([#278](https://github.com/geoblocks/etter/issues/278)) ([c3d0f89](https://github.com/geoblocks/etter/commit/c3d0f89e5e24af4a4c679aad6f5ed99f4298a810))
* drop redundant model_provider from init_chat_model docstring examples ([#261](https://github.com/geoblocks/etter/issues/261)) ([5a75a59](https://github.com/geoblocks/etter/commit/5a75a596482ca0f818c1f9bae0eca9b65ad107be))

## [0.7.0](https://github.com/geoblocks/etter/compare/v0.6.0...v0.7.0) (2026-07-24)


### Features

* add Python 3.14 support ([#201](https://github.com/geoblocks/etter/issues/201)) ([fb8bab0](https://github.com/geoblocks/etter/commit/fb8bab0c5d5f0398b8ef39240bc16bdb3412d6cb))


### Bug Fixes

* correct word_similarity argument order in PostGIS fuzzy search ([#215](https://github.com/geoblocks/etter/issues/215)) ([02e5155](https://github.com/geoblocks/etter/commit/02e515587864ad8d6d96e56092d1edfdf77953bb))
* merge segments and serialize GeoDataFrame values correctly ([#191](https://github.com/geoblocks/etter/issues/191)) ([747b71c](https://github.com/geoblocks/etter/commit/747b71c1808d0236ce5423b2a8f277e9626455db))

## [0.6.0](https://github.com/geoblocks/etter/compare/v0.5.0...v0.6.0) (2026-06-19)


### Features

* add "around" spatial relation ([#178](https://github.com/geoblocks/etter/issues/178)) ([13bbde1](https://github.com/geoblocks/etter/commit/13bbde18f6a6ccdb64198d9f3825287c1f80da5c))

## [0.5.0](https://github.com/geoblocks/etter/compare/v0.4.3...v0.5.0) (2026-06-18)


### Features

* add swissboundaries3d ([#176](https://github.com/geoblocks/etter/issues/176)) ([e8ac572](https://github.com/geoblocks/etter/commit/e8ac57296d3761157ce029d9ff6b606876ddcd59))

## [0.4.3](https://github.com/geoblocks/etter/compare/v0.4.2...v0.4.3) (2026-06-11)


### Bug Fixes

* **composite:** align behavior with documented per-source max_results ([#162](https://github.com/geoblocks/etter/issues/162)) ([16e46fd](https://github.com/geoblocks/etter/commit/16e46fda81f10bb19eabb14033a7bdaa9e3692dd))
* raise ParsingError instead of assert for GeoQuery type check ([#161](https://github.com/geoblocks/etter/issues/161)) ([f314206](https://github.com/geoblocks/etter/commit/f314206f3a6a25ce0f2f9a6c7edd7680debdbe56))


### Documentation

* fix documentation drift ([#160](https://github.com/geoblocks/etter/issues/160)) ([63e7f1e](https://github.com/geoblocks/etter/commit/63e7f1ea74ee3bc88e7f9890d4ba8d93cd3d21b9))

## [0.4.2](https://github.com/geoblocks/etter/compare/v0.4.1...v0.4.2) (2026-06-05)


### Performance Improvements

* optimize geopandas/Shapely usage across datasources and spatial operations ([#143](https://github.com/geoblocks/etter/issues/143)) ([aaf9e9b](https://github.com/geoblocks/etter/commit/aaf9e9bbd5256acb93ab272c17c87256fe5d5776))

## [0.4.1](https://github.com/geoblocks/etter/compare/v0.4.0...v0.4.1) (2026-05-12)


### Bug Fixes

* address security issue with urllib3 (from 2.6.3 to 2.7.0) ([#123](https://github.com/geoblocks/etter/issues/123)) ([45a4fa0](https://github.com/geoblocks/etter/commit/45a4fa01252fb38fb0c4eb666bdaa2bfce405927))

## [0.4.0](https://github.com/geoblocks/etter/compare/v0.3.0...v0.4.0) (2026-05-11)


### Features

* add clipping and bordering spatial relations ([#118](https://github.com/geoblocks/etter/issues/118)) ([d2002df](https://github.com/geoblocks/etter/commit/d2002df51385a89b17f882e69c24f89ea7c64c99))
* area-based distance inference, geodesic spatial ops, type improvements ([#122](https://github.com/geoblocks/etter/issues/122)) ([a5ac40d](https://github.com/geoblocks/etter/commit/a5ac40d489c55ff99199b5f5da63afb568a7512f))
* union multiple geometries in apply_spatial_relation ([#119](https://github.com/geoblocks/etter/issues/119)) ([ec7525b](https://github.com/geoblocks/etter/commit/ec7525b642c22ec30a40000bc95472712c5c305c))

## [0.3.0](https://github.com/geoblocks/etter/compare/v0.2.1...v0.3.0) (2026-05-06)


### Features

* add geometry output format selection (GeoJSON, WKT, WKB) ([#107](https://github.com/geoblocks/etter/issues/107)) ([22ded27](https://github.com/geoblocks/etter/commit/22ded2762507a2e26650e1ac713b619cbf6c7e15))
* reject attribute-only queries with NoReferenceLocationError ([#112](https://github.com/geoblocks/etter/issues/112)) ([85432ff](https://github.com/geoblocks/etter/commit/85432ffa4c29172fd6629626f6cde1ceaa42d2de))
* store llm model as env var ([#16](https://github.com/geoblocks/etter/issues/16)) ([1dc9d05](https://github.com/geoblocks/etter/commit/1dc9d05888a65d884f1f05867507be4d8aa07f3f))

## [0.2.1](https://github.com/geoblocks/etter/compare/v0.2.0...v0.2.1) (2026-04-23)


### Bug Fixes

* align OBJEKTART_TYPE_MAP with swissNAMES3D 2025 catalogue ([#96](https://github.com/geoblocks/etter/issues/96)) ([e0a3fb4](https://github.com/geoblocks/etter/commit/e0a3fb4c421ec5163cea0148ce5bbabfa0831b93))
* reduce prompt token count by ~34% ([#94](https://github.com/geoblocks/etter/issues/94)) ([4e1876e](https://github.com/geoblocks/etter/commit/4e1876ef910502338dca5fcd42de8cf0ea942353))

## [0.2.0](https://github.com/geoblocks/etter/compare/v0.1.3...v0.2.0) (2026-04-22)


### Features

* add additional_instructions parameter to GeoFilterParser ([#87](https://github.com/geoblocks/etter/issues/87)) ([5a8c872](https://github.com/geoblocks/etter/commit/5a8c87220302ffac300a00658c368bf219c9371a))
* add async aparse method to GeoFilterParser ([#86](https://github.com/geoblocks/etter/issues/86)) ([008890b](https://github.com/geoblocks/etter/commit/008890b145c00a45278ddb896fd6b13b1649c78e))
* introduce LocationTypeName and TypeMap ([#78](https://github.com/geoblocks/etter/issues/78)) ([8bb8adf](https://github.com/geoblocks/etter/commit/8bb8adfbeedf14b62ed3813f08c0b3c11ac24703))

## [0.1.3](https://github.com/geoblocks/etter/compare/v0.1.2...v0.1.3) (2026-04-21)


### Documentation

* update installation instructions now that etter is on PyPI ([#83](https://github.com/geoblocks/etter/issues/83)) ([36ac9f8](https://github.com/geoblocks/etter/commit/36ac9f8e5bb961c0b205519792ec6909eac87efd))

## [0.1.2](https://github.com/geoblocks/etter/compare/v0.1.1...v0.1.2) (2026-04-21)


### Bug Fixes

* reorganize project metadata in pyproject.toml ([#81](https://github.com/geoblocks/etter/issues/81)) ([16244b2](https://github.com/geoblocks/etter/commit/16244b2b2d13055705af80d94637972223a3fd97))

## [0.1.1](https://github.com/geoblocks/etter/compare/v0.1.0...v0.1.1) (2026-04-21)


### Bug Fixes

* update package docstring ([8069885](https://github.com/geoblocks/etter/commit/8069885d9a97e486638f098353153e0c4ac2b328))

## 0.1.0 (2026-04-21)


### Features

* add datasources ([5fa2731](https://github.com/geoblocks/etter/commit/5fa2731e8b26dd87d53782b1cf6318274b54882a))
* add Docker support with Dockerfile and docker-compose configuration ([8c84c9e](https://github.com/geoblocks/etter/commit/8c84c9e814ee84d8d66b36318cb1e95184bce419))
* add MCP App ([dbbe8fa](https://github.com/geoblocks/etter/commit/dbbe8fa43a3ba4a1651761079e3d439672a13390))
* add rapidfuzz ([2d954b5](https://github.com/geoblocks/etter/commit/2d954b55540f4662793a7de6197edf3194307474))
* add sponsor ([a90fa2e](https://github.com/geoblocks/etter/commit/a90fa2e20018b864a4498296b4ca92243f096337))
* add sponsor ([ee6d29b](https://github.com/geoblocks/etter/commit/ee6d29b10cac655f1ff11fdffa46cf4d938d96f2))
* add support for IGN BD-CARTO data source ([a206c16](https://github.com/geoblocks/etter/commit/a206c16104759d584e50f075df76bf1d5f1c4f69))
* add timing to /api/query/stream ([fb16004](https://github.com/geoblocks/etter/commit/fb160046a7178f59c4c3c555a8669988a802ac4c))
* add timing to /api/query/stream ([3a5acc2](https://github.com/geoblocks/etter/commit/3a5acc21da935a32a4ea4ceb0b0523c34fbc0ac5))
* better near relation for polygon ([6b51ac2](https://github.com/geoblocks/etter/commit/6b51ac232647338c77dcd60417f09cd37cc2bafe))
* better near relation for polygon ([0e654f0](https://github.com/geoblocks/etter/commit/0e654f041a9d6cd4ce900a60dd7d4492fe379e02))
* **datasources:** add generic PostGISDataSource ([09bd020](https://github.com/geoblocks/etter/commit/09bd0203479d1a6c1b3e0c37a99f6e831cf5b132))
* **datasources:** add type mapping support for PostGISDataSource ([34dfeb4](https://github.com/geoblocks/etter/commit/34dfeb4ddea9d492aec786770a60e4b2a35fe845))
* **datasources:** add unaccent support for name matching in PostGISDataSource ([14da5f3](https://github.com/geoblocks/etter/commit/14da5f328754d9830e1e4345f4279e86610a86a3))
* **docs:** add VitePress site with guides and CI deployment ([aeaa203](https://github.com/geoblocks/etter/commit/aeaa203adcaf826ab5b566b5410babcdc9abf646))
* enhance apply_spatial_relation with spatial_config parameter ([11fdeef](https://github.com/geoblocks/etter/commit/11fdeef710c96e82b8589c3912b5db19b7f4111e))
* enhance PostGISDataSource with unaccent support and improve fuzzy search logic ([b9d0630](https://github.com/geoblocks/etter/commit/b9d0630ec9a5a9ff3d351eb42000090fdff84284))
* enhance type filtering in SwissNames3DSource with hierarchical matching ([382fbc0](https://github.com/geoblocks/etter/commit/382fbc0b155060f3d498f439ea44dc8fbf50993f))
* implement GeoLLM MCP server with query parsing functionality ([93a559e](https://github.com/geoblocks/etter/commit/93a559e24f61be8be3b16cbb62c2cfeb4c8103f0))
* implement streaming query processing with real-time reasoning ([ceb5009](https://github.com/geoblocks/etter/commit/ceb50095ee92abf4b2e400f2056649322237ce57))
* implement streaming query processing with real-time reasoning ([a758e57](https://github.com/geoblocks/etter/commit/a758e57b2f154d5b16ec80869ee66642cfe7f722))
* make sur doc is up to date ([c233589](https://github.com/geoblocks/etter/commit/c23358942c0d3cb714757e10f9ffaa84460765a4))
* make sur doc is up to date ([65cbb49](https://github.com/geoblocks/etter/commit/65cbb49d227c729962b763d30465b0876f13cda8))
* nicer repl ([9f1e3e6](https://github.com/geoblocks/etter/commit/9f1e3e61dc7432e2b80fb644b668e3938ee6d9c1))
* nicer repl ([8f9fdba](https://github.com/geoblocks/etter/commit/8f9fdbaafcf2fd26ff385fc3b321dc6e79b45fb1))
* right/left bank ([58e209b](https://github.com/geoblocks/etter/commit/58e209b834155e908b9e0b157689f916abeaafa5))
* right/left bank ([8424d26](https://github.com/geoblocks/etter/commit/8424d2667b645a812e8e2f2104427f5e72ee2c32))
* update Makefile to improve installation and demo commands ([77fb4c5](https://github.com/geoblocks/etter/commit/77fb4c5bce83d9d880b907cb42085c1bc82c91ff))


### Bug Fixes

* handle MultiLineString geometries for right and left buffer ([e07364e](https://github.com/geoblocks/etter/commit/e07364eceb867b03677254cdd7be152fa0fa9a39))
* improve database connection error handling in PostGISDataSource ([aef33a4](https://github.com/geoblocks/etter/commit/aef33a45c4f4f0b97e7e208f8ba6fc30fc69f4d3))
* remove deduplication from search results in CompositeDataSource ([6860f24](https://github.com/geoblocks/etter/commit/6860f2416c35befa869e0476858df4bf4f700eb8))
* update doc ([0175ce2](https://github.com/geoblocks/etter/commit/0175ce24f1aaa850c8d186d0392a6f76e3759160))
* update GeoLLM server URL in mcp.json ([e4b4bc6](https://github.com/geoblocks/etter/commit/e4b4bc6fd88449e744815e176f22660d6e85926e))
* update LLM invocation to use asynchronous method ([352b0db](https://github.com/geoblocks/etter/commit/352b0dbcb146c6f92b795970295c99da550c2fea))


### Documentation

* add README for GeoLLM MCP App with architecture and setup instructions ([e2d282c](https://github.com/geoblocks/etter/commit/e2d282c752a1d826b99818a3ca9fe2fe5b5f0061))
* clarify Phase 2 is fully implemented with datasources ([e62cd57](https://github.com/geoblocks/etter/commit/e62cd57fe61b8ce8fe93a55cd9a317e2e08f6419))
* clarify search method description in CompositeDataSource ([6490343](https://github.com/geoblocks/etter/commit/64903434d955aa198a32049fd31616d9c60dc9f9))
* update README to include streaming support and usage examples ([72663ce](https://github.com/geoblocks/etter/commit/72663cee05d1d11f001a9cde5037d03e5abbb90b))
