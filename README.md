# Smart Mangrove Ecosystem Monitoring and Coastal Protection System

Native **Python Flask + HTML5 + CSS3 + Vanilla JavaScript + SQLite** GIS platform monitoring mangrove ecosystems in **Thane Creek, Maharashtra, India** using real Sentinel-2 L2A satellite reflectance, ESA WorldCover 10m land cover, OpenStreetMap Thane Creek Flamingo Sanctuary boundaries, and Open-Meteo coastal/meteorological telemetry.

## Project Structure

```text
smart_mangrove_monitoring/
├── app.py
├── config.py
├── requirements.txt
├── database/
├── routes/
├── services/
├── utils/
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   ├── change_detection.html
│   ├── vulnerability_map.html
│   ├── alerts_verification.html
│   └── components/
│       ├── navbar.html
│       └── trend_chart.html
├── static/
│   ├── css/style.css
│   ├── js/
│   ├── images/
│   └── maps/
├── data/
│   ├── mangrove_monitoring.db
│   ├── boundaries/
│   ├── landcover/
│   └── satellite/
└── tests/
```

## Windows Installation & Execution

1. Extract or open the `smart_mangrove_monitoring` folder in Command Prompt / PowerShell:
   ```cmd
   cd smart_mangrove_monitoring
   ```
2. Create and activate a Python virtual environment:
   ```cmd
   python -m venv venv
   venv\Scripts\activate
   ```
3. Install Python dependencies:
   ```cmd
   pip install -r requirements.txt
   ```
4. Configure environment variables:
   - Copy `.env.example` to `.env` and set `FLASK_SECRET_KEY`.
   - Public Planetary Computer STAC & Copernicus STAC search work without credentials; optional Copernicus OAuth downloads can use `COPERNICUS_CLIENT_ID` and `COPERNICUS_CLIENT_SECRET`.
5. Initialize / verify the SQLite database (already pre-populated with real Thane Creek observations):
   ```cmd
   python -c "from database.db import init_db; init_db()"
   ```
6. Run the Flask server:
   ```cmd
   python app.py
   ```
7. Open `http://127.0.0.1:5000` in your browser.

8. Optional test suite:
   ```cmd
   pytest
   ```
