.PHONY: help install test lint format clean repl demo demo-composition demo-seed docker-build docker-build-loader docs-preview smoke-test

help:
	@echo "Setup:"
	@echo "  make install          	Install dependencies"
	@echo "  make install-dev       	Install with dev dependencies"
	@echo "  make install-dev-full  	Install with dev and PostGIS dependencies"
	@echo "  make download-data    	Download SwissNames3D dataset"
	@echo "  make download-data-ign  	Download IGN BD-CARTO dataset"
	@echo ""
	@echo "Running:"
	@echo "  make repl             	Run interactive REPL"
	@echo "  make demo             	Run the demo app (requires ETTER_DB_URL)"
	@echo "  make demo-composition 	Run the demo app with Docker Compose"
	@echo "  make demo-seed        	Load demo data into the Compose PostGIS database"
	@echo "  make docker-build     	Build the etter-demo runtime image"
	@echo "  make docker-build-loader 	Build the etter-demo-loader image"
	@echo ""
	@echo "Docs:"
	@echo "  make docs-preview     	Build and preview the documentation site"
	@echo ""
	@echo "  make smoke-test       	Build dist and run smoke checks against wheel and sdist"
	@echo ""
	@echo "Maintenance:"
	@echo "  make clean            	Clean build artifacts"

install:
	uv sync

install-dev:
	uv sync --extra dev

install-dev-full:
	uv sync --extra dev --extra postgis

DATA_PKT = data/swissNAMES3D_PLY.shp

BDCARTO_ARCHIVE_NAME = BDCARTO_5-0_TOUSTHEMES_GPKG_LAMB93_FXX_2025-09-15
BDCARTO_URL = https://data.geopf.fr/telechargement/download/BDCARTO/$(BDCARTO_ARCHIVE_NAME)/$(BDCARTO_ARCHIVE_NAME).7z
BDCARTO_ARCHIVE = data/bdcarto.7z
BDCARTO_DIR = data/bdcarto
DATA_PKT_IGN = $(BDCARTO_DIR)/commune.gpkg

SWISSBOUNDARIES_DIR = data/swissboundaries
SWISSBOUNDARIES_URL = https://data.geo.admin.ch/ch.swisstopo.swissboundaries3d/swissboundaries3d_2026-01/swissboundaries3d_2026-01_2056_5728.shp.zip
SWISSBOUNDARIES_ARCHIVE = data/swissboundaries3d_2026-01_2056_5728.shp.zip
DATA_PKT_SWISSBOUNDARIES = $(SWISSBOUNDARIES_DIR)/swissBOUNDARIES3D_1_5_TLM_HOHEITSGEBIET.shp

repl:
	uv run python repl.py

demo:
	uv run uvicorn demo.main:app --port 8000 --reload

demo-composition:
	docker compose -f demo/docker-compose.yml --profile seed run --build --rm --user "$$(id -u):$$(id -g)" data-loader
	docker compose -f demo/docker-compose.yml up --build -d

demo-seed:
	docker compose -f demo/docker-compose.yml --profile seed run --build --rm --user "$$(id -u):$$(id -g)" data-loader

docker-build:
	docker build -f demo/Dockerfile --target runtime -t etter-demo .

docker-build-loader:
	docker build -f demo/Dockerfile --target loader -t etter-demo-loader .

download-data: $(DATA_PKT)

download-data-ign: $(DATA_PKT_IGN)

download-data-swissboundaries: $(DATA_PKT_SWISSBOUNDARIES)

CURL = curl -L --retry 5 --retry-delay 10 --retry-all-errors --continue-at -

$(DATA_PKT):
	mkdir -p data
	$(CURL) https://data.geo.admin.ch/ch.swisstopo.swissnames3d/swissnames3d_2025/swissnames3d_2025_2056.shp.zip -o data/swissnames3d.zip
	unzip -o data/swissnames3d.zip -d data/
	rm data/swissnames3d.zip

$(DATA_PKT_IGN):
	mkdir -p $(BDCARTO_DIR)
	$(CURL) $(BDCARTO_URL) -o $(BDCARTO_ARCHIVE)
	bash scripts/extract_bdcarto.sh $(BDCARTO_ARCHIVE) $(BDCARTO_DIR)
	rm $(BDCARTO_ARCHIVE)

$(DATA_PKT_SWISSBOUNDARIES):
	mkdir -p $(SWISSBOUNDARIES_DIR)
	$(CURL) $(SWISSBOUNDARIES_URL) -o $(SWISSBOUNDARIES_ARCHIVE)
	unzip -o $(SWISSBOUNDARIES_ARCHIVE) -d $(SWISSBOUNDARIES_DIR)
	rm $(SWISSBOUNDARIES_ARCHIVE)

docs-preview:
	uv run pdoc etter --docformat google -t docs/pdoc-templates -o docs/public/api/
	npm --prefix docs run build
	npm --prefix docs run preview

clean:
	rm -rf .pytest_cache htmlcov .coverage dist build
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

smoke-test:
	uv build
	uv run -n --isolated --no-project --with dist/*.whl python tests/smoke_check.py
	uv run -n --isolated --no-project --with dist/*.tar.gz python tests/smoke_check.py
