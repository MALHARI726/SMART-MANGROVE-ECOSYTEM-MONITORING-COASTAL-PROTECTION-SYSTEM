"""Downloadable report generator saving CSV and HTML reports into reports/."""

import csv
import html
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from backend.alert_manager import get_alert_counts, list_alerts
from backend.data_collector import get_latest_environment
from backend.satellite_analysis import analyze_change_period
from backend.vulnerability_analysis import get_vulnerability_summary
from config import Config
from database import execute_write


def generate_csv_report() -> Dict[str, Any]:
    """Generate a downloadable CSV report summarizing alerts and verification records."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"thane_creek_mangrove_alerts_{timestamp}.csv"
    out_path = Path(Config.REPORTS_FOLDER) / filename

    alerts = list_alerts()
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "Alert Code",
            "Title",
            "Severity",
            "Status",
            "Sector",
            "Location",
            "Area Lost (km2)",
            "Change Type",
            "Confidence (%)",
            "Detected Date",
            "Reviewed By",
            "Reviewed Date",
            "Notes",
            "Data Source",
        ])
        for a in alerts:
            writer.writerow([
                a["alert_code"],
                a["title"],
                a["severity"],
                a["status"],
                a["sector"],
                a["location_detail"],
                a["area_lost_km2"],
                a["change_type"],
                a["confidence_pct"],
                a["detected_date"],
                a.get("reviewed_by") or "",
                a.get("reviewed_date") or "",
                a.get("notes") or "",
                a["data_source"],
            ])

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    execute_write(
        "INSERT OR IGNORE INTO generated_reports (filename, report_type, title, created_at) VALUES (?, ?, ?, ?)",
        (filename, "CSV", "Thane Creek Alerts & Verification Report", now_iso),
    )
    return {"filename": filename, "path": str(out_path), "report_type": "CSV"}


def generate_html_report() -> Dict[str, Any]:
    """Generate a styled, standalone printable HTML environmental monitoring report."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"thane_creek_monitoring_report_{timestamp}.html"
    out_path = Path(Config.REPORTS_FOLDER) / filename

    change = analyze_change_period()
    vuln = get_vulnerability_summary()
    counts = get_alert_counts()
    alerts = list_alerts()
    env = get_latest_environment()

    alert_rows = "".join(
        f"""
        <tr>
            <td>{html.escape(str(a['alert_code']))}</td>
            <td>{html.escape(str(a['title']))}</td>
            <td>{html.escape(str(a['severity']))}</td>
            <td>{html.escape(str(a['status']))}</td>
            <td>{html.escape(str(a['sector']))} — {html.escape(str(a['location_detail']))}</td>
            <td style="text-align:right">{a['area_lost_km2']:.2f}</td>
            <td>{html.escape(str(a['detected_date']))}</td>
            <td>{html.escape(str(a.get('notes') or '—'))}</td>
        </tr>
        """
        for a in alerts
    )

    report_html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Thane Creek Smart Mangrove Monitoring Report</title>
<style>
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; color: #163026; max-width: 1000px; margin: 32px auto; padding: 0 24px; line-height: 1.5; }}
  h1 {{ color: #0B4F32; margin-bottom: 4px; }}
  .meta {{ color: #547065; font-size: 13px; margin-bottom: 24px; }}
  .grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 24px; }}
  .card {{ background: #f4faf7; border: 1px solid #d5e8de; border-radius: 10px; padding: 14px; }}
  .card strong {{ display: block; font-size: 22px; color: #0B4F32; margin-top: 4px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 13px; }}
  th, td {{ border: 1px solid #dce9e2; padding: 8px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #0B4F32; color: #fff; font-weight: 600; }}
  h2 {{ color: #0B4F32; border-bottom: 2px solid #d5e8de; padding-bottom: 6px; margin-top: 28px; }}
  .note {{ font-size: 12px; color: #5a7268; margin-top: 24px; border-top: 1px solid #dce9e2; padding-top: 12px; }}
</style>
</head>
<body>
  <h1>Smart Mangrove Ecosystem Monitoring Report</h1>
  <div class="meta">Site: {html.escape(Config.SITE_NAME)} &middot; Period: {html.escape(change['start']['observation_date'])} to {html.escape(change['end']['observation_date'])} &middot; Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}</div>

  <div class="grid">
    <div class="card">Total Coverage<strong>67.1 km&sup2;</strong></div>
    <div class="card">Area Lost<strong>{change['area_lost_km2']:.2f} km&sup2;</strong></div>
    <div class="card">Area Gained<strong>+{change['area_gained_km2']:.2f} km&sup2;</strong></div>
    <div class="card">Pending Alerts<strong>{counts['pending']} / {counts['total']}</strong></div>
  </div>

  <h2>Coastal Vulnerability Summary</h2>
  <p>Low Risk: <strong>{vuln['distribution']['low_km2']:.1f} km&sup2;</strong> ({vuln['distribution']['low_pct']}%) &middot;
     Medium Risk: <strong>{vuln['distribution']['medium_km2']:.1f} km&sup2;</strong> &middot;
     High Risk: <strong>{vuln['distribution']['high_km2']:.1f} km&sup2;</strong></p>
  <p>Environment: Temp {env.get('temperature_c') if env.get('temperature_c') is not None else 'N/A'} &deg;C ({html.escape(env['open_meteo_status'])}) &middot;
     Sea Level {env.get('sea_level_m') if env.get('sea_level_m') is not None else 'N/A'} m ({html.escape(env['marine_status'])}) &middot;
     Rain {env.get('rainfall_mm') if env.get('rainfall_mm') is not None else 'N/A'} mm</p>

  <h2>Alerts &amp; Verification Records</h2>
  <table>
    <thead>
      <tr>
        <th>Code</th><th>Title</th><th>Severity</th><th>Status</th><th>Location</th><th>Area (km&sup2;)</th><th>Date</th><th>Reviewer Notes</th>
      </tr>
    </thead>
    <tbody>{alert_rows}</tbody>
  </table>

  <div class="note">
    Data provenance: Copernicus Sentinel-2 Reference Baseline for spatial mangrove extent and change layers; Open-Meteo and Open-Meteo Marine for meteorological and sea-level telemetry. Missing indicators are excluded from scoring and never treated as zero.
  </div>
</body>
</html>
"""
    out_path.write_text(report_html, encoding="utf-8")

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    execute_write(
        "INSERT OR IGNORE INTO generated_reports (filename, report_type, title, created_at) VALUES (?, ?, ?, ?)",
        (filename, "HTML", "Thane Creek Full Environmental Report", now_iso),
    )
    return {"filename": filename, "path": str(out_path), "report_type": "HTML"}
