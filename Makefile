.PHONY: help setup fetch data basemap schema dev build test coverage lint format zip

CITY ?= foco

help:
	@echo "Targets:"
	@echo "  make setup    Install Python (uv) and web (npm) dependencies"
	@echo "  make fetch    Download Overture, FAA, and USGS DEM inputs (CITY=foco|sf|austin)"
	@echo "  make data     Run full offline data pipeline -> web/public/data/<CITY>/"
	@echo "  make basemap  Extract local Fort Collins PMTiles for offline dev"
	@echo "  make schema   Export JSON Schema from Pydantic -> web/src/types/spot.ts"
	@echo "  make dev      Start Vite dev server"
	@echo "  make build    Typecheck and build web app for production"
	@echo "  make test     Run Python (pytest) and web (vitest) tests"
	@echo "  make coverage Run Python and web tests with branch coverage reports"
	@echo "  make lint     Run ruff, eslint, and tsc --noEmit"
	@echo "  make format   Format Python (ruff) and web (prettier)"
	@echo "  make zip      Create submission .zip and Ashby-ready .pdf from git HEAD"

setup:
	cd pipeline && uv sync --dev
	cd web && npm install

fetch:
	cd pipeline && DRONEOUT_CITY=$(CITY) uv run python -m droneout.fetch_overture
	cd pipeline && DRONEOUT_CITY=$(CITY) uv run python -m droneout.fetch_faa
	cd pipeline && DRONEOUT_CITY=$(CITY) uv run python -m droneout.fetch_dem

data: fetch
	cd pipeline && DRONEOUT_CITY=$(CITY) uv run python -m droneout.candidates
	cd pipeline && DRONEOUT_CITY=$(CITY) uv run python -m droneout.features
	cd pipeline && DRONEOUT_CITY=$(CITY) uv run python -m droneout.nws_grid
	cd pipeline && DRONEOUT_CITY=$(CITY) uv run python -m droneout.export

basemap:
	cd pipeline && DRONEOUT_CITY=$(CITY) uv run python -m droneout.fetch_basemap

schema:
	cd pipeline && uv run python -m droneout.schema > ../web/src/types/spot.schema.json
	cd web && npx json2ts -i src/types/spot.schema.json -o src/types/spot.ts --bannerComment "/* Generated from pipeline/droneout/schema.py - do not edit manually. */"

dev:
	cd web && npm run dev

build:
	cd web && npm run build

test:
	cd pipeline && uv run pytest
	cd web && npm test -- --run

coverage:
	cd pipeline && uv run pytest --cov=droneout --cov-branch --cov-report=term-missing
	cd web && npm run coverage

lint:
	cd pipeline && uv run ruff check .
	cd pipeline && uv run python -c "import pathlib,sys; bad=[f'{p}:{i}' for b in (pathlib.Path('droneout'),pathlib.Path('tests'),pathlib.Path('../web/src')) for p in sorted(b.rglob('*')) if p.suffix in {'.py','.ts','.tsx','.css'} for i,l in enumerate(p.read_text('utf-8').splitlines(),1) if not l.isascii()]; bad and sys.exit('Non-ASCII source lines:\n'+'\n'.join(bad))"
	cd web && npm run lint
	cd web && npm run typecheck

format:
	cd pipeline && uv run ruff format .
	cd web && npm run format

zip:
	git archive --format=zip --prefix=drone-out/ HEAD -o ../drone-out-submission.zip
	cp ../drone-out-submission.zip ../drone-out-submission.pdf
	@ls -lh ../drone-out-submission.zip ../drone-out-submission.pdf
