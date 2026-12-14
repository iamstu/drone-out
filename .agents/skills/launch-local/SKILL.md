---
name: launch-local
description: Launching Drone Out locally for interactive desktop and mobile testing (dev server, production preview, PMTiles behavior, and troubleshooting).
---

# Launch Local Skill

Use this skill when starting the Drone Out web app locally, previewing the exact production build, or debugging map tiles and live wind in the browser.

## Quick Start (Dev Server with HMR)
Pre-generated city datasets (`web/public/data/foco/`, `web/public/data/sf/`, and `web/public/data/austin/`) are committed to git, so you do not need to run the Python pipeline first.

```bash
cd drone-out
make dev
```
Open `http://localhost:5173`.

## Previewing the Exact Production Build
To test the exact static bundle deployed to Render (including production S3 PMTiles streaming with zero local tile `HEAD` probe):
```bash
cd drone-out/web
npm run build
npm run preview
```
Open the URL printed by Vite (default `http://localhost:4173`) in an **Incognito** window and verify DevTools Console shows **zero 404 or CORS errors**.

## How Basemap PMTiles Behave Locally vs. Production
- **Default dev city (`foco`):** In `make dev` (`import.meta.env.DEV === true`), `useSpots.ts` probes `/data/tiles/base.pmtiles`.
  - If you ran `make basemap`, Fort Collins streams from local `web/public/data/tiles/` (~75 MB, gitignored).
  - Otherwise it falls back automatically to Overture's public CORS-enabled S3 PMTiles.
- **Additional cities (`sf`, `austin`, etc.) & all production builds:** Always stream directly from Overture S3 PMTiles (no local tile extract required and no `HEAD` probe in production).

## Quick Interactive Smoke Checklist
1. **City switcher:** Click `Fort Collins, CO` under the title -> switch to `San Francisco, CA` (`#city=sf`) and `Austin, TX` (`#city=austin`) -> verify smooth `flyTo`, updated spot counts, and URL hash sync.
2. **Spot sheet & live wind:** Click a green spot -> confirm clear-radius circle draws on the map, plain-language reasons render, and NOAA/NWS 6-hour wind loads (or degrades gracefully when offline).
3. **Map controls:** Toggle `Layers` (FAA grid, Natural Areas, Stadium ring, Obstacles), open `Legend`, verify the top-right `i` attribution starts collapsed and expands on click.
4. **Mobile viewport (390 px):** Verify 3-row compact `TopBar`, rating popover dropdown, bottom sheet (`peek` / `half` / `full`) staying cleanly attached with zero map overlap, and compass visible on mobile only.

## Troubleshooting
- **Port 5173 already in use:** Vite automatically falls back to the next free port (e.g., `5174`), or run `cd web && npx vite --port 5174` explicitly.
- **Stale NWS wind cache:** `wind.ts` caches forecasts for 15 minutes in `sessionStorage` (`droneout:nws:v2:*`); clear Session Storage in DevTools to force a fresh `api.weather.gov` fetch.
- **Offline sandbox `uv run` errors:** Prefix Python commands with `UV_NO_SYNC=1` when no network access is available.
