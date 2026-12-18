# Smart Mangrove Ecosystem Monitoring and Coastal Protection System

A Python Flask + SQLite geospatial monitoring platform for **Thane Creek, Maharashtra, India**, processing real satellite imagery and environmental datasets.

## Tech Stack
- **Backend**: Python 3, Flask, SQLite
- **Geospatial & Reporting**: Rasterio, PyProj, NumPy, Pillow, ReportLab, Requests
- **Frontend**: HTML5, CSS3, Vanilla JavaScript, Leaflet.js (Esri World Imagery), Chart.js

## Real Data Sources
- **Copernicus Sentinel-2 L2A** (Element84 Earth Search STAC & Cloud-Optimized GeoTIFFs: Red, Green, Blue, NIR, SCL)
- **ESA WorldCover 10m v200/v100** (AWS Open Data tile `N18E072`)
- **NASA Earthdata** (CMR Granule Catalog & NASA POWER Daily Climatology)
- **Open-Meteo Marine & Atmospheric API** (Live coastal temperature, rainfall, wave height, sea level height)
- **Global Mangrove Watch (v3.0)** (Probed live; displays `Data Unavailable` when live API is unreachable)

## Setup & Installation

### 1. Create a Virtual Environment
```bash
cd smart_mangrove_monitoring
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure `.env`
```bash
cp .env.example .env
# Edit .env to set SECRET_KEY and PORT (default 3000)
```

### 4. Initialize Database & Process Real Satellite Data
```bash
python3 -c "from services.bootstrap import ensure_initialized; ensure_initialized(process_all_years=True)"
```

### 5. Run the Flask Server
```bash
python3 app.py
```
Open `http://localhost:3000` in your browser.
