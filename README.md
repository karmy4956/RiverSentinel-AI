# RiverSentinel AI — Website edition (V10)

**Observe. Understand. Protect.**

A responsive, animated environmental-monitoring website using the original RiverSentinel data and satellite evidence. The user interface is plain HTML, CSS and JavaScript, with a lightweight Python local scan server. No Node, npm, Streamlit or additional frontend frameworks are required.

## Quick start (Windows)

1. Stop older RiverSentinel dashboards with Ctrl+C in their PowerShell windows.
2. Extract **all** files in the ZIP into `C:\1M1B-MOHIT\Step-14_RiverSentinel_V10` (do not leave the code inside the ZIP).
3. Double-click `Start_RiverSentinel.bat`. It uses your existing `.riversentinel` environment and opens `http://127.0.0.1:8766`.
4. Keep the terminal open while scanning. Use Ctrl+C to stop the server after a scan has finished.

If the launcher cannot find the Python environment, use PowerShell in the extracted directory:

```powershell
cd C:\1M1B-MOHIT\Step-14_RiverSentinel_V10
..\.riversentinel\Scripts\python.exe server.py --enable-scan
```

If a dependency is missing (not required for the standalone preview):

```powershell
uv pip install --python ..\.riversentinel\Scripts\python.exe -r requirements.txt
```

The scan uses your previously authenticated Google Earth Engine account and the project `amd-river-ai-project`. If Google authorization expires, use your existing authorized account to reauthenticate. The first fresh scan is the real connectivity test. No credentials are packaged. If port 8766 is occupied, stop its previous server or use `server.py --enable-scan --port 8767` and open the printed address.

## Instant offline demonstration / public deployment

Double-click `index.html` in a browser, or publish that file as a static website (for example, through GitHub Pages). The file contains the saved data, original evidence PNGs, graphics and interface code. No install or server is required to explore the saved data. Scanning is disabled in this mode. No authentication secrets should be published.

## Features

- Responsive animated home page with the six actual monitoring locations and latest saved period.
- Street-map and satellite-map layers with geographic context, zoom, pan, fit-all and location selection. Internet access and provider availability are required. The offline mode deliberately displays only the original study boundaries and points, not a fabricated river background.
- 17 saved periods with 102 observations, including all six new observations from January–April 2026.
- Plain-language place cards, historical comparisons and an interactive same-season trend chart. Historical baseline rows are labelled unscored; model-training rows are identified separately from independent evaluation.
- Original 2024–2025 Sardar Bridge exports for offline access, plus automatic Earth Engine satellite comparisons for any two completed years from 2018 onwards, one of six places, and matching seasons.
- Editable sustainability scenario calculator. Assumptions are not measured savings.
- CSV and plain-text report downloads, plus saved evidence PNG downloads.
- Local-only authenticated on-demand seasonal retrieval, AI screening and automatic data refresh. Only completed periods after 2025 can be scanned with the existing model.
- Keyboard-accessible controls and reduced-motion support.

## Map backgrounds

Street view uses MapLibre GL JS (CDN) and OpenFreeMap Liberty (https://openfreemap.org/), with OpenStreetMap/OpenMapTiles attribution. The blocked tile.openstreetmap.org raster service is no longer requested. Satellite context remains Esri World Imagery. Both require internet; if unavailable, choose Offline or open the location externally. Offline shows original boundaries and locations only, not a fabricated river outline.

## Generate real satellite evidence

Run the local server with `--enable-scan` (the launcher does this). In Satellite Evidence choose a location, months, earlier year and later year. The selection automatically requests both seasonal composites; Compare years retries the request. No manual export or image generation is needed. Earth Engine authentication and project `amd-river-ai-project` must be working. Generated images and area metrics are cached in `Evidence_Cache` for repeated comparisons on the same machine. The standalone/public HTML contains only the original saved 2024–2025 image pair; new comparisons need an authorized local server. Keep this cache private unless you have reviewed the contents and sharing terms.

Actual Sentinel-2 L2A red/green/blue bands are rendered at a 10 m grid with identical contrast and gamma across the two dates; the same north-up UTM extent is used for both, with 200 m context. The Original tab displays these native-grid colours. Enhanced clarity applies a shared tone curve, Lanczos enlargement and gentle sharpening; this is conventional image processing, not a trained AI super-resolution model. The enhanced images are for display only. Water change shows an orange/blue overlay on the later image; the original masks drive all measurements. The initial saved 2024–2025 export also has an enhanced display copy derived from the original TIFFs. No generative AI, invented objects or claimed super-resolution. Water gain/loss uses the existing 20 m MNDWI > 0.10 rule, only common valid pixel centres inside the original monitoring polygon. Each selected pixel contributes 400 m². This pixel-count method can differ slightly from previous area-weighted tables and the original exported case study. Missing pixels are not treated as non-water. The output gives the comparable coverage and candidate scene counts, not validated classification accuracy. Earlier Sentinel-2 L2A coverage may be unavailable. Comparisons use completed, matching seasons only. `evidence_engine.py` implements the backend. Install requirements to ensure Pillow is available.

## V10 repair and checks

The previous decoder depended on Earth Engine's NumPy converter. V10 requests explicit PNG bytes for RGB and binary masks instead, verifies signatures, dimensions and binary values, and uses a fresh versioned cache. No `np.load` or pickle is used in evidence retrieval. Local server port 8766 distinguishes the new version from older servers. The browser verifies the backend version.

First, run the diagnostic against the authenticated project to reproduce the failing comparison (Sardar Bridge, October–December 2021 vs 2022):

```powershell
..\.riversentinel\Scripts\python.exe Diagnose_Evidence.py
```

This checks PNG channel order on a small constant test, then downloads the real selected years and prints the exact failing stage, if any. A successful comparison saves actual original, enhanced and overlay PNGs in `Diagnostic_Images` and caches the comparison for the website. The small synthetic constant test is never presented as evidence. Run with `--probe-only` to test the transport alone. For offline unit tests, use `..\.riversentinel\Scripts\python.exe test_evidence.py`.

## Update the public snapshot

The local scan server validates six new rows, runs the original AI configuration, and rebuilds `index.html`. Upload the updated `index.html` to your static hosting service when you have reviewed the results. To manually regenerate from saved CSV files:

```powershell
..\.riversentinel\Scripts\python.exe build_site.py
```

The existing V6/V5 files are not overwritten. The original 96 historical observations and the initial 6 post-2025 observations are included.

## Source and reproducibility

- `site/template.html`, `site/style.css`, `site/app.js` — website source
- `build_site.py`, `river_data.py` — verified data ingestion and standalone HTML generation
- `server.py` — local-only server and scan orchestration
- `riversentinel_step7_scan.py`, `riversentinel_step8_predict.py` — original Earth Engine and Isolation Forest scripts
- `data/`, `Scan_Output/`, `Prediction_Output/`, `RiverSentinel_Boundaries.geojson`, `evidence/` — original measurements, boundaries, outputs and evidence
- `index.html` — generated self-contained public/standalone website
- `TEST_STATUS.txt` — testing performed and limitations

AI screening is not proof of illegal sand mining. The study areas may contain urban surfaces. Reported 100% coverage requires independent review. No verified incident labels or real-world operational savings are available. The current site is a showcase and decision-support prototype, not a continuous live sensor or enforcement system.
