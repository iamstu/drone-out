# M7 Spot Validation & Tuning Log

> Audited against Fort Collins Overture `2026-11-18.0`, FAA UAS Facility Map, and USGS 3DEP 10 m DEM (`2026-12-11`).
> Goal: confirm that top-rated launch spots are genuinely open public sites, mid-tier scores reflect real constraints, and `nofly` spots have accurate, specific reasons.

---

## 1. Real-Data Findings & Tuning Applied

Auditing the initial M3 export (256 spots: 114 great, 90 ok, 52 no-fly; 54% unnamed) surfaced **five concrete data-quality issues** that we fixed before locking the dataset:

| # | Issue found during audit | Root cause | Fix applied |
|---|---|---|---|
| 1 | **Private farmland & corporate lawns ranked #1–#3** (`Unnamed open space near East Vine Drive`, `East Horsetooth Road`, `Poudre River Trail`) | `candidates_raw` included OSM `agriculture/meadow` (17 private pastures, 0 named) and standalone `managed/grass` parcels (HOA medians, corporate campuses) | Restricted candidate cores in `candidates.py` to public recreation land (`park`, `pitch`, `recreation_ground`), retaining `managed/grass` only where it directly touches a park/pitch/rec ground. Flyable spots shifted from **46% named → 74% named** (`172` total: `61 great`, `60 ok`, `51 nofly`; `spots.geojson` dropped `329 KB → 222 KB`). |
| 2 | **Grassy parks labeled `"recreation_paved"`** (`Spring Canyon Park`, `Lee Martinez Park`) | Surface was taken from the first non-null contributing polygon in a dissolved park, so a tiny roller rink or tennis court overwrote a 45 ha grassy park | `features.py` now resolves `surface` at the exact `launch_point` (smallest containing raw polygon first). Both parks now report `park grass` / `grass`. |
| 3 | **Dumpster rental company flagged a park as a critical utility no-fly zone** (`Skyline Roll Off Services`) | Overture Places `basic_category = 'public_utility'` is dominated by junk-removal and dumpster-rental businesses in Fort Collins | Removed `public_utility` from `HARD_NO_PLACE_BUFFERS_M` in `config.py`, keeping specific water/electric/gas utility providers and Overture `infrastructure` `substation`/`plant` polygons (which still correctly flag the North Whitcomb St power plant). |
| 4 | **Unmapped outer fields beat well-mapped city parks** ("missing data ≠ clear") | Spots with 0 mapped OSM trees within 300 m (`trees_under_mapped = True`) still received `trees = 1.0` (15/15 pts), inflating scores in under-mapped neighborhoods | Capped `trees` subscore at `0.6` when `trees_under_mapped` is true (`score.py`) and widened the `open` saturation radius from `60 m → 65 m` (`130 m` diameter). |
| 5 | **Confusing rounded slope text** (`Fossil Creek Park`: `10.5°` printed as `≈10°` against a `>10°` threshold) | Integer `.0f` formatting rounded `10.5°` down to `10°` | Formatted steep-slope hard-no text to 1 decimal place (`≈10.5°`). |

---

## 2. 20-Spot Validation Sample (Post-Tuning)

### Top-Rated Spots (10 sampled)

| Spot ID | Name | Tier / Score | Coords | Key metrics | Assessment |
|---|---|---|---|---|---|
| `foco-b195d8183e` | **City Park** (west athletic fields) | Great · **100** | `40.58456, -105.10707` | 137 m clear · grass · uncontrolled · 1.1° | ✅ Large flat open turf away from Sheldon Lake & trees. |
| `foco-4a28aa981d` | **Lee Martinez Park** (south fields) | Great · **100** | `40.59441, -105.08000` | 141 m clear · grass · uncontrolled · 1.4° | ✅ Wide public athletic fields along Poudre corridor; good clearance. |
| `foco-b4a2a6c307` | **Spring Canyon Park** (central lawn) | Great · **100** | `40.54317, -105.12649` | 191 m clear · park grass · uncontrolled · 0.7° | ✅ One of Fort Collins' widest flat community parks; clear of playgrounds/dog park (excluded). |
| `foco-56b1fa5c60` | **City Park** (east lawn) | Great · **97** | `40.58348, -105.10081` | 126 m clear · park grass · uncontrolled · 5.4° | ✅ Genuine open park lawn; minor slope penalty accurately applied. |
| `foco-591b1076e2` | **Aggie Greens** | Great · **96** | `40.55872, -105.13587` | 235 m clear · park grass · uncontrolled | 🟡 Large open disc-golf/recreation course near CSU Foothills — wide open, though pilots should watch for disc golfers. |
| `foco-d0b814be0d` | **Greenbriar Park** | Great · **95** | `40.60933, -105.05981` | 131 m clear · grass · uncontrolled | ✅ Large north-side neighborhood park with big open turf. |
| `foco-218f96f38c` | **Legacy Park** | Great · **95** | `40.59967, -105.08136` | 111 m clear · park grass · uncontrolled | ✅ Open turf north of Poudre River; clear of power lines. |
| `foco-93741657d7` | **Unnamed open space near SW I-25 Frontage Rd** | Great · **95** | `40.54428, -104.99868` | 135 m clear · grass · uncontrolled | ✅ Fort Collins Soccer Complex athletic fields (unlabeled in Overture land_use, rightly kept via `pitch`). |
| `foco-club-a9c52c3959` | **FoCo FPV - McConnell Raceway** | Great · **94** | `40.62855, -105.14218` | Club field · 240 m · uncontrolled | ✅ Official FAA Recreational Flyer Fixed Site in Laporte. |
| `foco-club-f7b3509ac0` | **Rocky Mountain Modeleers - N CR 5** | Great · **94** | `40.76431, -104.98005` | Club field · 240 m · uncontrolled | ✅ Official FAA AMA flying field north of Fort Collins. |

### Mid-Tier (`OK`) Spots (5 sampled)

| Spot ID | Name | Tier / Score | Coords | Key metrics | Assessment |
|---|---|---|---|---|---|
| `foco-fc08f431e7` | **Aggie Greens** (west pocket) | OK · **74** | `40.55654, -105.13924` | 59 m clear · uncontrolled | ✅ Appropriately scored lower than central clearing due to smaller radius & edge obstacles. |
| `foco-2fcd2d7f61` | **Windsor Highlands Park** | OK · **70** | `40.47507, -104.97785` | 85 m clear · controlled FAA grid | ✅ Penalized appropriately for controlled airspace + under-mapped trees. |
| `foco-33d59f3228` | **Rendezvous Park** | OK · **67** | `40.54647, -105.03808` | 38 m clear · uncontrolled | ✅ Tighter neighborhood park pocket; `OK` tier fits well. |
| `foco-3fcbbb53cb` | **Avery Park** | OK · **63** | `40.57164, -105.11268` | 41 m clear · residential border | ✅ Smaller residential park surrounded by homes/trees; `OK` is accurate. |
| `foco-4f2714f742` | **Unnamed open space near Hastings Dr** | OK · **61** | `40.55107, -105.10143` | 33 m clear · tight clearing | ✅ Small neighborhood pocket field; correctly ranked below major parks. |

### Hard No-Fly (`nofly`) Spots (5 sampled)

| Spot ID | Name | Tier | Coords | Disqualifying reason | Assessment |
|---|---|---|---|---|---|
| `foco-a4e40a4128` | **Unnamed open space near Mummy Range Dr** | No-fly | `40.46795, -104.99438` | FAA limit is 0 ft here (near Northern Colorado Rgnl) | ✅ Directly inside KFNL 0 ft LAANC grid. |
| `foco-bb13e4a8d6` | **Unnamed open space near N Whitcomb St** | No-fly | `40.61593, -105.08378` | Near Power facility (power plant) | ✅ Real power infrastructure from Overture `infrastructure`. |
| `foco-06299c54c3` | **Fossil Creek Park** (hillside spot #2) | No-fly | `40.50617, -105.06222` | Ground too steep to launch (≈10.5°) | ✅ Catches the sloped embankment while the flat sports fields in the same park remain `Great`. |
| `foco-prot-075f2cdb0f` | **Arapaho Bend Natural Area** | No-fly | `40.53474, -104.99825` | Fort Collins bans drones in Natural Areas (Muni Code §23-193) | ✅ Enforced directly from Overture `protected` land use. |
| `foco-prot-f65b4b3913` | **Cathy Fromme Prairie Natural Area** | No-fly | `40.50910, -105.11062` | Fort Collins bans drones in Natural Areas (Muni Code §23-193) | ✅ Accurate municipal Natural Area ban. |

---

## 3. Known Remaining Limitations (Documented for README)
- **Active sports / disc golf crowds:** Open athletic complexes (Fort Collins Soccer Complex, Aggie Greens) score highly on physical openness, but Overture has no game schedules or live crowd counts — pilots must still avoid flying over people.
- **Unmapped neighborhood trees:** Over half of Fort Collins spots have 0 mapped OSM tree points within 300 m; those spots now receive a cautious `0.6` tree subscore and an explicit `"tree data may be incomplete"` warning rather than a false green checkmark.
- **City park municipal policy:** Fort Collins explicitly bans drones in Natural Areas (§23-193), whereas general city park launch rules remain subject to local signage/permits — every spot card links to FAA B4UFLY and states that scores are suitability estimates, not legal flight permission.
