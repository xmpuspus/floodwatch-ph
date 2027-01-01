# Changelog

All notable changes to FloodWatch.PH are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- Use synthetic observations to test road refreshes when the published rainfall feed is empty.
- Report interval counts and alignment when an IMERG rainfall window is rejected.

## [1.5.0] - 2026-05-18 - Accountability deepening

v1.5 deepens the v1.4.x flood-control accountability layer without changing
the population: still 36,711 flood-control projects and PHP 1,740,510,212,408
allocated, computed from the BetterGovPH CC0 snapshot, not estimated. Four
read paths are added over the same subset.

- Temporal "spent then still flooded". A project is counted only when DPWH
  records it completed and a dated Sentinel-1 pass after that recorded
  completion date still observed water at the recorded location. The only
  dated observed extent is Carina 2024, so the figure is bounded to that
  event; in this snapshot 1 project (PHP 46,501,239) meets it. It is not a
  finding of project failure. New by-province
  `n_completed_then_flooded`, `allocation_completed_then_flooded_php`,
  `post_completion_flagged_rate` and by-id `completion_date`,
  `post_completion_observed_passes`.
- Confidence honesty. The share of a province's allocation resolved only by
  province-text fallback because the project carried no usable coordinate is
  now stated, not hidden: PHP 80,687,557,662 of allocation (4.6 percent of
  the national total) is province-text only. New by-province
  `allocation_low_confidence_php`, `share_low_confidence`.
- COA cross-reference. Public COA/Ombudsman findings, compiled and every row
  individually cited (`pipeline/coa_extract.py` -> `pipeline/_coa_flagged.json`,
  gated by `scripts/check_coa_cited.py`); 8 cited findings, all in Bulacan in
  this snapshot. `contract_id` is null in the compiled set, so the province
  count is the signal and a per-project tag is set only on a confident
  description match. FloodWatch does not independently verify and makes no
  accusation. New by-province `coa_flagged_findings_count`, `coa_findings`,
  `coa_source_orgs` and by-id `coa_flagged`, `coa_finding`, `coa_source`.
- Satellite corroboration. Coarse Sentinel-1 VH built-change corroboration at
  the recorded coordinate (`pipeline/satellite_verify.py`, committed
  `pipeline/_satellite_verify_cache.json`, `make satellite-verify`); 8
  projects checked in this snapshot. Coverage is a resumable sample that grows
  with the weekly refresh. Absence of a change signal is not evidence of a
  missing project because the recorded coordinate itself may be wrong (the
  MYPS problem). New by-province `satellite_checked_count`,
  `satellite_no_change_rate` and by-id `satellite_checked`,
  `built_change_signal`.
- `_meta` gains `temporal_rule`, `confidence_rule`, `coa_rule`, `coa_source`,
  `satellite_rule`, `satellite_method`, each the verbatim caveat string the
  UI renders for its surface.
- Auto-refresh. A new weekly `.github/workflows/refresh-accountability.yml`
  re-pulls the BetterGovPH snapshot, runs the governance gates and deploys
  via Vercel Git auto-deploy on merge to main.
- Deploy marker fix. The freshness marker in `scripts/deploy_realias.py`
  moved from `__fwCorridor` (set only on /map) to `__fwAccountability`, set
  on the homepage by AccountabilitySurface, so live verification checks the
  accountability surface that now leads. v1.5 ships via Vercel Git
  auto-deploy on merge to main.

## [1.4.3] - 2026-05-18 - Plain language across the whole site

The site described its own spine in words only a GIS or statistics person
parses. A full plain-language pass replaced the jargon with how a normal
person talks, identically everywhere:

- "modeled-prone / under-observed / the recurrence-vs-record gap" became
  "predicted to flood, but barely on record". The homepage H1 is now
  "Predicted to flood, but barely on record."
- "recurrence model" -> "the flood-prediction model"; "hazard gap layer" ->
  "prediction-vs-record gap"; "acquisition date" -> "satellite pass date";
  "the observed substrate" -> "the satellite data the model learns from";
  "ungauged" -> "with no official measured record"; "exposure" -> "who and
  what is exposed"; "FAO GAUL level-2" dropped inline (one methodology
  footnote); "civic-tech research artifact" -> "an open research project".
- The lookup result sentences, the map slider label and legend, and the
  default site description were all rewritten in plain language.
- Bare "IoU 0.054 / F1 0.065" removed from the home and map pages and
  replaced with a plain validation sentence; the numbers live on the
  methodology page only. Credibility anchors (Sentinel-1, DPWH, COA, PAGASA)
  stay, glossed once on first use.
- Code identifiers, data values, the accountability disclaimer, the
  public-record block, and "warrants independent investigation" are
  unchanged. qa_live updated to assert the new H1.

## [1.4.2] - 2026-05-18 - Plain English: no more "corridor"

Nobody calls expressways "corridors". The "Corridor watch" surface is now
"Expressway watch", and the two-point lookup is "a route", not "a corridor".
Every user-visible "corridor" in the site copy (the /map watch headline and
gloss, the lookup tab and prompts, the gazetteer scope, the privacy and
methodology pages) is replaced with how a person actually talks: "expressways"
for SLEX/NLEX, "route" for the band between two picked points. Internal code
symbols are unchanged; "corridor" stays only in the GIS algorithm comments
where it is the literal technical term for a buffered band around a line.
qa_live updated to assert the new headline.

## [1.4.1] - 2026-05-17 - Coherent accountability lead sentence

The home flood-control accountability section picked the highest-allocation
province regardless of whether Sentinel-1 actually observed flooding there,
producing the contradictory sentence "Sentinel-1 observed flooding on 0 dated
passes here" for Metropolitan Manila. The lead now prefers the
highest-allocation province that actually has an observed Sentinel-1 pass (the
strongest "money spent and the water still came" case) and falls back to a
recurrence-only sentence that never asserts an observation when there is none.
A contradictory-envelope invariant was added in both qa_live and a unit test
so the observed-flooding-on-zero pairing can never reappear.

## [1.4.0] - 2026-05-17 - North Star re-center: flood-control accountability

FloodWatch was drifting toward a weather app: the defensible spine (the
recurrence-vs-record gap, single-repo bit-exact reproducibility, the
pluvial/urban class the forecasters exclude) sat two-thirds down the homepage
behind realtime rain chrome. This release re-centers on the project's actual
goal, correlating flood-control spending against where the water still came.

Wave A, narrative re-center, no new data. The homepage leads with the
recurrence-vs-record gap as step one of the accountability question. The /map
default tab is now the civic observed and hazard-gap view; the realtime rain
and expressway view is the second tab, attributed to RainViewer and PAGASA,
never "freshest", never the lead. /lookup states the modeled-prone-versus-thin-
record gap as one conservative sentence per result. The cinematic basemap is
retired as a default concern. All site copy was rewritten in plain English.

Wave B, the flood-control accountability layer. DPWH flood-control project
locations from the BetterGovPH CC0 dataset (36,711 projects, ₱1.74 trillion
allocated, computed from the source not estimated) are cross-referenced against
FloodWatch's own Sentinel-1 observed flood extent and recurrence model. Output
is conservative and aggregate-only (by province, project type, budget tranche),
with a hardcoded un-strippable disclaimer and an all-data-is-public-record
block in every generated artifact, named project detail only by direct id
lookup, and the language "warrants independent investigation", never "ghost"
or any claim of project failure or causation. The ~10 to 15 percent MYPS
coordinate uncertainty is stated, not hidden. New CI gates enforce the
governance, an AI-fingerprint scan, and a guard that FloodWatch's 337
modeled-prone provinces can never be conflated with the unrelated COA
337-ghost figure.

## [1.3.1] - 2026-05-17 - Display times in Philippine time

Every user-visible timestamp now shows Philippine time (PHT, UTC+8, no DST)
with an explicit "PHT" label, instead of UTC — the audience is in the
Philippines. The change is display-only: the freshness banner lead, the
per-layer freshness clocks, the global ticker, the rain-playback per-frame
readout, the GPM rainfall-context line, the lookup evidence rows, the
honest-empty attempt strings, and the site-rebuilt line. Stored source values
stay UTC ISO; only the rendered string is localised. A date-only acquisition
value (a Sentinel-1 pass date) stays a bare calendar date — converting a date
with no time to a timezone would be invented precision. The explicit "PHT"
label is mandatory so a timestamp is never ambiguous, preserving the dated,
unambiguous honesty rule. qa_live updated to assert a dated, explicitly
timezone-labelled timestamp is present.

## [1.3.0] - 2026-05-17 - Cinematic satellite-first visuals

The Corridor watch was honest but text-heavy: a text grid of expressways, a
flat basemap, a text-only home. v1.3 turns it into a cinematic satellite-first
experience while keeping every honest constraint. The whole wave is Agent-F
honesty-gated (12 ways cinematic pixels could imply "live/forecast/current"
were enumerated and each given a hard, fail-safe mitigation). Nothing claims
"live", nothing is a forecast, every imagery layer carries its own
acquisition date in the same view, and the public data chain, the recurrence
classifier sha256, and the CSP are unchanged.

### Added

- **NASA GIBS true-colour satellite backdrop** on the Corridor watch and the
  2024 demo map. Off by default; the visitor opts in. It carries a dated
  credit chip ("NASA GIBS true-colour, {date} — daily mosaic, one pass per
  day, not live") and an optical-cloud caveat whenever it is active, sits at
  the bottom of the layer stack, and the mosaic date is resolved from the
  GIBS capabilities, never the clock. Fail-safe: if the date cannot resolve,
  the true-colour basemap does not render at all and the map stays on the
  plain basemap, so an undated photographic Earth is never shown.
- **Observed Sentinel-1 / GFM flood rendered as a textured raster** instead
  of a thin outline, with the explicit "the shaded water is a SAR detection
  on that pass, not a photograph" frame, the locked hero z-order, and the
  per-layer freshness clock unchanged.
- **Visitor-initiated observed-rain playback**: the RainViewer radar.past
  frames replayed with a per-frame UTC readout and a visible backward reset
  on wrap. radar.nowcast (forecast) is never used; the loop never
  extrapolates; it does not autoplay.
- **Dated 2024 Carina satellite hero on the home page**: the real observed
  Sentinel-1 Carina extent over Metro Manila with a server-rendered static
  "2024 demonstration, not current conditions" overlay and a Corridor-watch
  call to action. The v1.2.1 freshest-first banner stays above it.

### Notes

- qa_live extended with 30 v1.3 checks (the F1 satellite fail-safe, no rain
  autoplay, dated hero, guardrail non-regression); 86/86 deterministic-green
  against the live site across consecutive runs.
- Security re-checked: no new origin (GIBS host already allowed), no secret
  or user input on the cinematic surface, RA-10173 invariant intact.

## [1.2.1] - 2026-05-17 - Surface the freshest signal in the site-wide banner

The v1.2.0 site-wide freshness banner still led with the dated Sentinel-1
pass and "nothing here is live", with the minutes-fresh rain radar and the
per-layer freshness clock below the fold. That under-surfaced the
near-real-time work. The banner now leads with the freshest observed signal
and its ticking age, pulled from the same RainViewer manifest the Corridor
watch uses (CORS-open, already in the CSP, a fixed nationwide request with no
user input, so the lookup-stays-in-browser invariant is unchanged):
"Freshest observation: rain radar over the corridor, updated N min ago
({UTC}, PAGASA via RainViewer). Observed, not a forecast." The dated
Sentinel-1 flood extent is kept as secondary context. No "live" claim; the
PAGASA / MMDA / DRRMO redirect is unchanged; the Carina historical-demo
banner is unchanged. Falls back to the honest dated framing if the rain
manifest does not resolve (freshness is never fabricated).

## [1.2.0] - 2026-05-17 - Corridor watch: tiered observation surface, faster radar layers

v1.2.0 restructures the Now view into a "Corridor watch" — an observation
log of what the satellites and radar have observed over the expressways,
organized by how fresh each observation is rather than by importance.
Everything stays observed and dated; nothing is a forecast and nothing is
live. The public data chain stays 100% open with no paid dependencies and no
new server, function, or proxy; the recurrence classifier sha256 is still
b7c702532f92c43f and the permanent-water and event-disjoint CI gates are
unchanged.

### Added

- **Corridor watch surface.** A tiered view under the "Corridor watch"
  headline and its observation gloss: freshest observation (ground-radar
  rain), dated ground truth (the observed Sentinel-1 flood extent plus a
  faster Copernicus GFM SAR layer), and a supplementary cloud-limited
  optical layer that is off by default. Tier labels describe the kind of
  observation, not its priority; the observed-flood layer keeps its hero
  z-order.
- **Three client-fetched layers.** RainViewer ground-radar rain (PAGASA
  relay), Copernicus EMS GFM faster-observed Sentinel-1 flood extent via the
  EODC STAC catalogue, and NASA LANCE VIIRS near-real-time optical flood
  (default off). Each is fetched in the browser at view time against fixed
  nationwide tiles — no cron, no server, and the lookup query still never
  leaves the browser.
- **Per-layer freshness clock.** Every layer carries its own ticking age,
  acquisition timestamp, source, and latency class, plus a global ticker
  that names the freshest layer and its absolute time. Neutral grey by
  default; an amber dot only when a layer is staler than its own cadence;
  never red, never pulsing. A failed fetch shows an honest unavailable state,
  never a blank map and never "just now".

### Changed

- **Sentinel-1 revisit figure corrected everywhere.** The earlier "~6 to 12
  days" revisit figure was replaced with the accurate "~6-day revisit
  (Sentinel-1A + Sentinel-1C, restored ~May 2025), ~24 h product latency"
  across every public and shipped surface.
- **Privacy page.** Documents the added Corridor watch tile sources and
  reaffirms that none of them receive the lookup query.

### Notes

- GloFAS and riverine forecasting remain deliberately out of scope and are
  recorded as document-as-future; FloodWatch never forecasts.

## [1.1.0] - 2026-05-16 - near-real-time observed layers, area/route lookup

v1.1.0 adds a near-real-time "Now" view next to the kept v1.0 Carina-2024
historical demo. Everything new is observed and dated, never a forecast. The
public data chain stays 100% open (Sentinel-1, GPM IMERG, OpenStreetMap); no
paid dependencies; the permanent-water and event-disjoint CI gates are
unchanged and the recurrence classifier sha256 is still b7c702532f92c43f.

### Added

- **Track A latest pass.** `event/fetch_s1_latest.py` + `event/flood_latest.py`
  auto-detect the most recent usable Sentinel-1 acquisition over the Greater
  Metro Manila + Central Luzon corridor and run the identical Otsu +
  permanent-water + HAND detection, writing `flood_latest.geojson` with
  `_meta.scan_status` (ok / no_usable_pass / degenerate_threshold /
  low_confidence) and `_meta.as_of`. The first generated layer is the
  2026-05-15 pass: scan_status ok, 27 flood polygons, ~31 km2. No-pass,
  degenerate-Otsu and implausible-count guards emit an honest empty state
  rather than a fabricated polygon or a blank-map that reads as "clear".
- **Rainfall context.** `realtime/` derives 24 h and 72 h GPM IMERG V07
  accumulation over the Track B modeled-prone mask into
  `current_risk.geojson`, labeled rainfall accumulation as of a UTC stamp.
  It is context for the Sentinel-1 revisit gap, explicitly not a score and
  not a flood forecast. Bands are PAGASA advisory thresholds used as labels
  only, with the source cited in `_meta`.
- **Expressway / road flood-exposure.** `pipeline/road_exposure.py`
  intersects the latest observed extent with the OpenStreetMap motorway /
  trunk / named-expressway network (SLEX, NLEX, SCTEX, Skyway, CAVITEX,
  TPLEX, NAIAX, CALAX, C5, EDSA, Commonwealth) into
  `road_flood_exposure.geojson` with per-segment exposure
  (flooded / near / clear / unknown) and a per-expressway summary. The
  2026-05-15 pass honestly shows zero monitored segments intersecting the
  observed extent (the detected water was rural Pampanga / Bulacan farmland).
- **Area / route flood-prone lookup** (`/lookup`). A fully client-side check:
  a bundled 99-entry Greater Metro Manila gazetteer (public OSM / PSA points)
  matched in the browser, no third-party geocoder, the typed query never
  leaves the browser and is never logged (RA-10173-safe; preserves the
  published no-geocoders CSP posture). It returns five layered, as-of-dated
  evidence rows (Track B recurrence, GFD 2002-2017 history, latest Sentinel-1
  status, GPM rainfall context, nearby flagged expressway segments). It never
  outputs a verdict, a score, or a "will / will not flood" claim, and points
  to PAGASA, MMDA Flood Control and LGU DRRMO for live conditions.
- **Now view + freshness banners.** `/map` now has a default Now view and a
  clearly-labeled 2024 Carina historical tab. A site-wide banner states what
  is shown and its as-of date, read dynamically from each file's `_meta`, and
  says plainly when a satellite pass was not usable.
- **Scheduled refresh + ops.** `.github/workflows/refresh.yml` regenerates all
  three layers on a daily cron with a least-privilege, secret-scoped,
  SHA-pinned workflow. `scripts/gate_realtime.py` blocks broken or fabricated
  data from deploying while allowing honest-empty states through.
  `scripts/deploy_realias.py` makes the public-alias repoint explicit and
  verified, with rollback and a GitHub-issue pager on failure. Runbook in
  `docs/ops/runbook.md`.
- **Related-work and defensibility** (`docs/research/related-work.md`). Prior
  art surveyed against Google Flood Hub (Philippine coverage is riverine
  forecast only, not pluvial or urban), Project NOAH, PAGASA, Copernicus EMS
  GFM, the Global Flood Database and others. FloodWatch is positioned as an
  independent, open, reproducible observed-extent and recurrence-vs-record
  measurement, complementary to and never a replacement for those systems.

### Changed

- `/map` payload is lazy-loaded: the default Now view transfers about 289 KB
  gzip versus about 897 KB before; the recurrence and national hazard layers
  load only when their toggle or the Carina tab is opened.
- `earthengine-api` pinned to 1.7.26 across root and pipeline requirements;
  `pyproj==3.6.1` added for the metric-CRS road intersection.

### Fixed

- Copy audit corrections: the embedding scale is stated as its true 300 m
  (not 10 m) everywhere, the embeddings cache size as about 1 MB (not
  ~10 MB), v1.0 aggregation as province (not barangay), and several stale
  CHANGELOG and spec figures reconciled to the generated data.
- The locked `__fwMap` / `__fwReady` deploy-verification handles are exposed
  from the default Now view, and the Carina demo map now renders reliably
  when its tab is opened (it is created in a hidden panel, which previously
  left MapLibre's load event unfired).

## [1.0.0] - 2026-05-15 - inaugural public release

v1.0.0 ships one calibrated Track A demo event, the Track A IoU/F1 validation
against a GFD reference polygon, and the Track B recurrence model trained and
calibrated on the full GFD Philippines event history with an event-disjoint holdout.

### Added

- **Track A -- Sentinel-1 SAR flood-extent change detection.** Per-timestep flood
  polygon GeoJSON for Super Typhoon Carina / Gaemi + enhanced SW monsoon, Jul-Aug 2024,
  Metro Manila + Bulacan + Pampanga (bbox `[120.5, 14.4, 121.4, 15.3]`). Four real
  S1 event acquisition dates (2024-07-10, 07-22, 07-30, 08-03), with a dry
  pre-event baseline composite from 2024-06-16 and 06-28. Carina 2024 has no promptly-public official
  flood-extent polygon; the absence of a reference is documented explicitly in
  `_meta.gauged: false`.
- **Track A validation against GFD event 4300.** IoU and F1 of the Otsu change-detection
  method vs the GFD `flooded` polygon for Tropical Storm Koppu / Lando, 2015-10-22,
  central Luzon, using the 2015-10-26 Sentinel-1 post-onset acquisition. The method
  is parameter-free; no train/test leakage applies.
- **Permanent-water mask** (HAND from MERIT Hydro + JRC GSW occurrence >= 50% + OSM
  `natural=water` / `waterway`). CI gate `scripts/check_permanent_water.py` asserts
  every published flood GeoJSON carries `_meta.permanent_water_masked: true` and
  < 5% of flood area intersects JRC permanent water.
- **Track B -- `recurrence_clf_v1`.** LogisticRegression head on frozen Google
  AlphaEarth Satellite Embedding V1 (64-dim, 2017, CC-BY-4.0, produced by Google and
  Google DeepMind), trained on GFD Philippines events 2002-2017, Platt-sigmoid
  calibrated on an event-disjoint holdout. Committed cache:
  `model/embeddings/floodwatch_embeddings_v1.npz` (~1 MB). `make train` reproduces
  the model bit-exact in approximately 30 seconds with no GPU.
- **Event-disjoint holdout.** Whole typhoon events held out (named in
  `model/holdout_events.json`). CI gate `scripts/check_event_disjoint.py` enforces
  that no holdout event appears in any training fold; the split file hash is pinned
  in the Makefile.
- **`make hash-verify`.** Asserts `recurrence_clf_v1.joblib` sha256 `b7c702532f92c43f`.
  Deterministic from pinned deps in `requirements.txt`.
- **Province exposure join** (`pipeline/exposure.py`). WorldPop population and
  Microsoft GlobalML built-up area aggregated to province level (FAO GAUL level-2,
  ~82 Philippine provinces). City and barangay resolution is a documented v1.1
  refinement. Counts rounded to the nearest 10. CI gate `scripts/check_no_pii.py`
  asserts no per-dwelling geometry and no PII property keys in any published output.
- **Hazard gap layer** (`pipeline/hazard_gap.py`). Province-level comparison of
  modeled flood-proneness (Track B) vs the historical observed record (Global Flood
  Database). `gap: "under_observed_prone"` flags provinces modeled flood-prone but
  with few or no events in the historical observed record, the headline civic
  finding. The official UP NOAH / PAGASA / MGB hazard-map cross-reference is a
  documented v1.1 refinement (those layers are token-gated or SPA-only).
- **Astro + MapLibre site** (`site/`). Time-slider over the four Carina 2024 S1
  event acquisition dates. Click a province for exposed population, built-up area,
  observed historical events, and peak flood share. Pages: index, map, methodology,
  recurrence, privacy, faq, safety.
- **CI gate suite** (`scripts/`): `check_permanent_water.py`, `check_event_disjoint.py`,
  `check_no_pii.py`, site/src/data/events.json byte-identity vs event/events.json,
  `make hash-verify`, Astro typecheck + build, pytest.
- **Open-source release** under MIT (code) + CC-BY-4.0 (published data).
- **Community files:** `CITATION.cff`, `MODEL_CARD.md`, `CONTRIBUTING.md`,
  `CODE_OF_CONDUCT.md`, `SECURITY.md`, `docs/privacy-impact-assessment.md`,
  `site/public/data/SCHEMA.md`, `.zenodo.json`, GitHub issue templates.
- **`examples/run_on_new_event.md`:** recipe for registering a new typhoon event in
  `event/events.json` and running `make event`.

### Notes

- v1.1 scope (additional events Kristine / Trami Oct 2024, Odette 2021) is tracked
  in the issue backlog and will extend the multi-event arc after v1.0 ships calibrated
  and honest.
