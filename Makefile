.PHONY: help setup fetch data basemap schema dev build test lint format zip

help:
	@echo "Targets:"
	@echo "  make setup    Install Python (uv) and web (npm) dependencies"
	@echo "  make fetch    Download Overture, FAA, and USGS DEM inputs"
	@echo "  make data     Run full offline data pipeline -> web/public/data/"
	@echo "  make basemap  Extract Fort Collins PMTiles from Overture tiles"
	@echo "  make schema   Export JSON Schema from Pydantic -> web/src/types/spot.ts"
	@echo "  make dev      Start Vite dev server"
	@echo "  make build    Typecheck and build web app for production"
	@echo "  make test     Run Python (pytest) and web (vitest) tests"
	@echo "  make lint     Run ruff, eslint, and tsc --noEmit"
	@echo "  make format   Format Python (ruff) and web (prettier)"
	@echo "  make zip      Create clean submission zip from git HEAD"

setup:
	cd pipeline && uv sync --dev
	cd web && npm install

fetch:
	cd pipeline && uv run python -m droneout.fetch_overture
	cd pipeline && uv run python -m droneout.fetch_faa
	cd pipeline && uv run python -m droneout.fetch_dem

data: fetch
	cd pipeline && uv run python -m droneout.candidates
	cd pipeline && uv run python -m droneout.features
	cd pipeline && uv run python -m droneout.nws_grid
	cd pipeline && uv run python -m droneout.export

basemap:
	cd pipeline && uv run python -m droneout.fetch_basemap

schema:
	cd pipeline && uv run python -m droneout.schema > ../web/src/types/spot.schema.json
	cd web && npx json2ts -i src/types/spot.schema.json -o src/types/spot.ts --bannerComment "/* Generated from pipeline/droneout/schema.py — do not edit manually. */"

dev:
	cd web && npm run dev

build:
	cd web && npm run build

test:
	cd pipeline && uv run pytest
	cd web && npm test -- --run

lint:
	cd pipeline && uv run ruff check .
	cd web && npm run lint
	cd web && npm run typecheck

format:
	cd pipeline && uv run ruff format .
	cd web && npm run format

zip:
	git archive --format=zip --prefix=drone-out/ HEAD -o ../drone-out-submission.zip
	@ls -lh ../drone-out-submission.zip
