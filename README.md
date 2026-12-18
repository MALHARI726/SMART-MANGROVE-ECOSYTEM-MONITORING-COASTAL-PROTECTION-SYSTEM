# Smart Mangrove Monitoring

A Flask + SQLite application for the Thane Creek mangrove monitoring demo.

## Pages

- Dashboard: `/`
- Change Detection: `/change-detection`
- Vulnerability Map: `/vulnerability-map`
- Alerts & Verification: `/alerts-verification`

## Run on Windows

1. Install Python 3.10 or newer.
2. Open this folder in VS Code.
3. In the VS Code terminal, run:

```powershell
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```

4. Open `http://127.0.0.1:5000` in Chrome.

## Run on macOS / Linux

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

## Notes

- Flask serves the pages and the JSON API. Node.js, npm, and Vite are not required.
- SQLite data is stored in `database/mangrove.db`. The app initializes missing tables and seeds an empty database on startup.
- The included historical coverage and spatial layers are demo/reference baseline data, not a claim of newly processed satellite imagery.
- CSV/JSON uploads containing `ndvi` or `nir` and `red` values are analyzed. GeoTIFF uploads are currently stored and identified, but full raster-band analysis requires optional Rasterio/GDAL support and is not enabled by the default requirements.
- Leaflet maps, Chart.js, and web fonts load from CDNs, so an internet connection is needed for those external assets.
