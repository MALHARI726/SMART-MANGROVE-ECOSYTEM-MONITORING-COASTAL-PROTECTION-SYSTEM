# Smart Mangrove Ecosystem Monitoring and Coastal Protection System (Python + Flask)

Thane Creek, Maharashtra coastal mangrove monitoring platform built with **Python, Flask, HTML5, CSS3, Vanilla JavaScript, SQLite, Leaflet.js, and Chart.js**.

All monitoring modules run **without Google Earth Engine (GEE)** and use a pre-built **Thane Creek Demo Dataset** so every chart, map overlay, spectral index comparison, vulnerability breakdown, and alert workflow runs immediately out of the box with zero external API setup.

## Features Included
1. **Overview Dashboard (`/dashboard`)** — Thane Creek summary metrics, interactive Leaflet overview map, recent alerts, coverage trend chart, vulnerability breakdown, and latest Change Detection run summary.
2. **Mangrove Change Detection (`/change-detection`)** — Interactive year-over-year and seasonal comparison (`Dry Winter`, `Pre-Monsoon`, `Post-Monsoon`, `Dry Season Composite`) across Thane Creek using Demo Sentinel-2 Level-2A sample data. Computes **NDVI**, **NDWI**, and **NBR** index comparisons, generates spatial Red (Loss), Green (Gain), and Yellow (Requires Investigation) GeoJSON polygons plus SVG visual overlays, supports Side-by-Side & Slider Before/After inspection, and logs each analysis run in SQLite.
3. **Coastal Vulnerability Hotspot Detection (`/vulnerability`)** — Weighted multi-indicator scoring (`Low: 0–33`, `Medium: 34–66`, `High: 67–100`) with clear `"Why is this zone High/Medium/Low Risk?"` explanations, primary driver breakdowns, and transparent missing-indicator exclusion.
4. **Smart Alerts & Human Verification (`/alerts`)** — Alert screening with duplicate prevention, manual reviewer audit trail, and an inline field observation submission modal.

## Architecture
- `app.py` — Flask server, HTML page routes, REST APIs, and SVG map overlay endpoints.
- `satellite/demo_change_detection.py` — Deterministic Thane Creek Demo Change Detection generator (NDVI/NDWI/NBR statistics, GeoJSON loss/gain/investigation polygons, and spatial SVG layers).
- `modules/vulnerability.py` — Multi-factor coastal vulnerability scorer and human-readable risk explanation generator.
- `modules/alerts.py` — Alert duplicate screening and manual verification helpers.
- `database/database.py` & `database/demo_data.py` — SQLite schema initialization, baseline seeding, and dataset reset helpers.

## Running Locally (Windows PowerShell)

```powershell
cd Mangrove_Monitoring_System
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

## Running Locally (Linux / macOS)

```bash
cd Mangrove_Monitoring_System
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Running Automated Tests

```bash
python -m unittest discover -s tests -v
```
