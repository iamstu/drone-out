---
name: build-and-verify
description: Building, linting, testing, checking branch coverage, syncing schemas, and packaging Drone Out for deployment or submission.
---

# Build and Verify Skill

Use this skill when installing dependencies, regenerating TypeScript types from the Python schema, running quality gates, building production assets, or creating a clean submission archive.

## Prerequisites
- Python 3.12+ with `uv` (`https://docs.astral.sh/uv/`)
- Node.js 20+ with `npm`
- Optional: `pmtiles` CLI (`brew install pmtiles`) for local offline basemap extracts

## Standard Commands (run from `drone-out/`)
1. **Install dependencies:**
   ```bash
   make setup
   ```
2. **Regenerate schema & TypeScript types** (required whenever `pipeline/droneout/schema.py` changes):
   ```bash
   make schema
   ```
   Generates `web/src/types/spot.schema.json` and `web/src/types/spot.ts`. Never edit `spot.ts` by hand.
3. **Format code:**
   ```bash
   make format
   ```
   Runs `ruff format .` (Python) and `prettier --write "src/**/*.{ts,tsx,css}"` (web). (`make lint` checks lint/ASCII/types, not formatting.)
4. **Full lint, ASCII check, and typecheck:**
   ```bash
   make lint
   ```
   Runs:
   - `ruff check .` (including `ANN2`/`ANN001` return/arg types and complexity checks)
   - Pure-ASCII source check across `pipeline/droneout/`, `pipeline/tests/`, and `web/src/`
   - `eslint .` (`recommendedTypeChecked`, `@eslint-react/strict-type-checked`, `react-you-might-not-need-an-effect/strict`, `explicit-function-return-type`, `local/ascii-only`)
   - `tsc -b --noEmit`
5. **Unit & end-to-end tests:**
   ```bash
   make test
   ```
   Runs `pytest` (pipeline) and `vitest --run` (web).
6. **Branch coverage reports:**
   ```bash
   make coverage
   ```
   Runs `pytest --cov=droneout --cov-branch --cov-report=term-missing` and `vitest --run --coverage` (also writes an HTML report to gitignored `web/coverage/`). Note: in offline sandboxes, prefix `uv` / `make` commands with `UV_NO_SYNC=1`; `vitest --coverage` resolves parent directories for `@vitest/coverage-v8` and may require running outside a workspace-restricted sandbox.
7. **Production static build** (matches Render Static Site `render.yaml`):
   ```bash
   make build
   ```
   Runs `tsc -b && vite build` and outputs the deployable bundle to `web/dist/` (the >500 kB chunk warning for `maplibre` is expected).
8. **Submission archive:**
   ```bash
   make zip
   ```
   Creates `../drone-out-submission.zip` from `git HEAD` and copies it to `../drone-out-submission.pdf` (for upload forms like Ashby that reject `.zip` extensions). Always commit changes first since `git archive` packages `HEAD`.

## Pipeline Refactor Verification
When refactoring `pipeline/droneout/` without intended data changes, re-run offline stages for a city (`foco`, `sf`, `austin`) and verify zero GeoJSON drift:
```bash
cd pipeline
DRONEOUT_CITY=foco uv run python -m droneout.candidates
DRONEOUT_CITY=foco uv run python -m droneout.features
DRONEOUT_CITY=foco uv run python -m droneout.export
cd ..
git diff web/public/data/foco/spots.geojson web/public/data/foco/overlays.geojson
```
