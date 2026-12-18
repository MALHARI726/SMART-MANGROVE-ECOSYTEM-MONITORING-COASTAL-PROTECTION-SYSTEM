import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image as PILImage, ImageDraw
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from config import Config
from database.db import db_session
from services.alert_service import list_alerts
from services.change_detection_service import get_latest_change_detection, run_change_detection
from services.environment_service import fetch_live_coastal_conditions, get_dataset_metadata
from services.satellite_service import get_coverage_timeseries
from services.vulnerability_service import get_latest_vulnerability


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _resolve_static_image(web_path: str | None) -> Path | None:
    if not web_path:
        return None
    rel = web_path.lstrip("/")
    candidate = Config.BASE_DIR / rel
    return candidate if candidate.exists() else None


def _render_coverage_chart_png(timeseries: List[Dict[str, Any]], out_path: Path) -> Path:
    """Render a crisp multi-year mangrove coverage trend chart using Pillow."""
    w, h = 920, 330
    img = PILImage.new("RGB", (w, h), (10, 25, 44))
    draw = ImageDraw.Draw(img)

    pad_l, pad_r, pad_t, pad_b = 70, 30, 38, 46
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    vals = [float(r["total_coverage_km2"]) for r in timeseries]
    min_y = max(0.0, min(vals) - 10.0)
    max_y = max(vals) + 8.0
    span_y = max(1.0, max_y - min_y)

    # Grid lines & Y-axis labels
    for i in range(5):
        frac = i / 4.0
        y = int(pad_t + (1.0 - frac) * plot_h)
        val = min_y + frac * span_y
        draw.line([(pad_l, y), (w - pad_r, y)], fill=(30, 58, 92), width=1)
        draw.text((12, y - 6), f"{val:.0f} km2", fill=(148, 163, 184))

    draw.text((pad_l, 12), "Thane Creek Annual Mangrove Coverage (Copernicus Sentinel-2 L2A)", fill=(241, 245, 249))

    n = len(timeseries)
    pts = []
    for idx, row in enumerate(timeseries):
        x = int(pad_l + (idx / max(1, n - 1)) * plot_w)
        y = int(pad_t + (1.0 - (float(row["total_coverage_km2"]) - min_y) / span_y) * plot_h)
        pts.append((x, y))
        draw.text((x - 14, h - pad_b + 12), str(row["year"]), fill=(148, 163, 184))

    if len(pts) >= 2:
        draw.line(pts, fill=(16, 185, 129), width=4)
    for (x, y), row in zip(pts, timeseries):
        draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=(16, 185, 129), outline=(255, 255, 255), width=2)
        draw.text((x - 18, y - 20), f"{row['total_coverage_km2']:.1f}", fill=(226, 232, 240))

    img.save(out_path, format="PNG")
    return out_path


def generate_pdf_report(before_date: str | None = None, after_date: str | None = None) -> Dict[str, Any]:
    """Generate a comprehensive PDF monitoring report with embedded maps, charts, statistics, and sources."""
    Config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    if before_date and after_date:
        cd = run_change_detection(before_date, after_date)
    else:
        cd = get_latest_change_detection()
        if not cd:
            raise ValueError("No processed change detection data available.")

    vuln = get_latest_vulnerability()
    timeseries = get_coverage_timeseries()
    alerts = list_alerts("all")
    datasets = get_dataset_metadata()
    coastal = fetch_live_coastal_conditions()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    report_code = f"MANGROVE_PDF_{cd['before_date']}_{cd['after_date']}_{stamp}"
    filename = f"{report_code}.pdf"
    out_path = Config.REPORTS_DIR / filename

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title="Smart Mangrove Ecosystem Monitoring Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        textColor=colors.HexColor("#062338"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#475569"),
        spaceAfter=12,
    )
    h2_style = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        textColor=colors.HexColor("#0e7490"),
        spaceBefore=10,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1e293b"),
    )

    story: List[Any] = []
    story.append(Paragraph("Smart Mangrove Ecosystem Monitoring & Coastal Protection Report", title_style))
    story.append(
        Paragraph(
            f"Study Area: {Config.STUDY_AREA_NAME} | Period: {cd['before_date']} to {cd['after_date']} | "
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            subtitle_style,
        )
    )

    # 1. Executive Summary Statistics
    story.append(Paragraph("1. Executive Summary & Change Statistics", h2_style))
    summary_rows = [
        ["Metric", "Value", "Observation Context"],
        ["Latest Mangrove Coverage", f"{cd['after_coverage_km2']:.2f} km²", f"Scene {cd['after_scene_id']}"],
        ["Baseline Mangrove Coverage", f"{cd['before_coverage_km2']:.2f} km²", f"Scene {cd['before_scene_id']}"],
        ["Mangrove Loss", f"-{cd['loss_km2']:.2f} km²", f"{cd['before_date']} to {cd['after_date']}"],
        ["Mangrove Gain", f"+{cd['gain_km2']:.2f} km²", f"Net Change: {cd['net_change_pct']:+.2f}%"],
        ["Stable Mangrove Canopy", f"{cd['stable_km2']:.2f} km²", "Persistent estuarine vegetation"],
        [
            "High Vulnerability Area",
            f"{vuln['high_risk_km2']:.2f} km²" if vuln else "Data Unavailable",
            f"Overall Risk Score: {vuln['overall_score']:.1f}/100" if vuln else "Not computed",
        ],
        [
            "Coastal Conditions (Live)",
            f"Temp: {coastal['temperature_c']} °C | Sea Level: {coastal['sea_level_m']} m | Rain: {coastal['rain_mm']} mm"
            if coastal.get("temperature_c") is not None else "Data Unavailable",
            f"Observed: {coastal.get('observed_at', 'N/A')}",
        ],
    ]
    t_sum = Table(summary_rows, colWidths=[5.4 * cm, 5.2 * cm, 7.2 * cm])
    t_sum.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0a192c")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t_sum)
    story.append(Spacer(1, 8))

    # 2. Analysis Insights
    story.append(Paragraph("2. Key Analytical Insights", h2_style))
    for item in cd.get("insights", []):
        story.append(Paragraph(f"• {item}", body_style))
    story.append(Spacer(1, 8))

    # 3. Embedded Satellite Maps (Before, After, Change)
    story.append(Paragraph("3. Copernicus Sentinel-2 Satellite Imagery & Change Maps", h2_style))
    b_path = _resolve_static_image(cd.get("before_image_path"))
    a_path = _resolve_static_image(cd.get("after_image_path"))
    c_path = _resolve_static_image(cd.get("change_map_path"))

    img_cells = []
    cap_cells = []
    for label, p in [
        (f"Before ({cd['before_date']})", b_path),
        (f"After ({cd['after_date']})", a_path),
        ("Change Map (Red=Loss, Green=Gain)", c_path),
    ]:
        if p:
            img_cells.append(RLImage(str(p), width=5.4 * cm, height=9.6 * cm, kind="proportional"))
            cap_cells.append(Paragraph(f"<b>{label}</b>", body_style))

    if img_cells:
        img_table = Table([img_cells, cap_cells], colWidths=[5.8 * cm] * len(img_cells))
        img_table.setStyle(TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(img_table)
        story.append(Spacer(1, 10))

    # 4. Multi-Year Coverage Chart (rendered cleanly via Pillow)
    if timeseries:
        story.append(Paragraph("4. Multi-Year Mangrove Coverage Trend (km²)", h2_style))
        chart_path = _render_coverage_chart_png(timeseries, Config.REPORTS_DIR / f"chart_{stamp}.png")
        story.append(RLImage(str(chart_path), width=16.2 * cm, height=5.8 * cm))
        story.append(Spacer(1, 8))

    # 5. Vulnerability Breakdown
    if vuln:
        story.append(Paragraph("5. Coastal Vulnerability Analysis", h2_style))
        v_rows = [
            ["Risk Classification", "Area (km²)", "Share (%)"],
            ["Low Risk", f"{vuln['low_risk_km2']:.2f}", f"{vuln['low_risk_pct']:.1f}%"],
            ["Medium Risk", f"{vuln['medium_risk_km2']:.2f}", f"{vuln['medium_risk_pct']:.1f}%"],
            ["High Risk", f"{vuln['high_risk_km2']:.2f}", f"{vuln['high_risk_pct']:.1f}%"],
        ]
        t_vuln = Table(v_rows, colWidths=[6.5 * cm, 5.5 * cm, 5.8 * cm])
        t_vuln.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0a192c")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(t_vuln)
        story.append(Spacer(1, 6))
        for f in vuln.get("factors", []):
            story.append(Paragraph(f"• <b>{f['title']}:</b> {f['summary']}", body_style))
        story.append(Spacer(1, 8))

    # 6. Alerts & Verification Records
    story.append(Paragraph("6. Alerts & Verification Records", h2_style))
    alert_rows = [["Code", "Severity", "Location", "Loss (km²)", "Status", "Analyst Notes"]]
    for al in alerts[:15]:
        alert_rows.append([
            al["alert_code"][:20],
            al["severity"],
            al["sector_name"],
            f"{al['area_change_km2']:.2f}",
            al["status"],
            (al["notes"] or "")[:45],
        ])
    if len(alert_rows) > 1:
        t_al = Table(alert_rows, colWidths=[3.3 * cm, 1.8 * cm, 3.6 * cm, 1.9 * cm, 2.0 * cm, 5.2 * cm])
        t_al.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0a192c")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t_al)
    else:
        story.append(Paragraph("No alerts recorded for the selected period.", body_style))
    story.append(Spacer(1, 8))

    # 7. Real Dataset Sources & Provenance
    story.append(Paragraph("7. Dataset Sources & Availability", h2_style))
    ds_rows = [["Dataset", "Provider", "Status", "Details"]]
    for ds in datasets:
        ds_rows.append([ds["name"], ds["provider"], ds["status"], (ds.get("details") or "")[:60]])
    t_ds = Table(ds_rows, colWidths=[4.2 * cm, 4.2 * cm, 2.7 * cm, 6.7 * cm])
    t_ds.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0a192c")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t_ds)

    doc.build(story)
    file_size = out_path.stat().st_size
    now = _now_iso()

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO reports (report_code, title, report_format, before_date, after_date, file_path, file_size_bytes, created_at)
            VALUES (?, ?, 'PDF', ?, ?, ?, ?, ?)
            """,
            (
                report_code,
                f"Thane Creek Mangrove Monitoring Report ({cd['before_date']} to {cd['after_date']})",
                cd["before_date"],
                cd["after_date"],
                str(out_path),
                file_size,
                now,
            ),
        )

    return {
        "report_code": report_code,
        "format": "PDF",
        "filename": filename,
        "file_path": str(out_path),
        "file_size_bytes": file_size,
        "created_at": now,
    }


def generate_csv_report(before_date: str | None = None, after_date: str | None = None) -> Dict[str, Any]:
    """Generate a structured CSV report containing all real processed datasets, stats, and alerts."""
    Config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    if before_date and after_date:
        cd = run_change_detection(before_date, after_date)
    else:
        cd = get_latest_change_detection()
        if not cd:
            raise ValueError("No processed change detection data available.")

    vuln = get_latest_vulnerability()
    timeseries = get_coverage_timeseries()
    alerts = list_alerts("all")
    datasets = get_dataset_metadata()
    coastal = fetch_live_coastal_conditions()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    report_code = f"MANGROVE_CSV_{cd['before_date']}_{cd['after_date']}_{stamp}"
    filename = f"{report_code}.csv"
    out_path = Config.REPORTS_DIR / filename

    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(["SMART MANGROVE ECOSYSTEM MONITORING & COASTAL PROTECTION SYSTEM"])
    writer.writerow(["Study Area", Config.STUDY_AREA_NAME])
    writer.writerow(["Analysis Period", f"{cd['before_date']} to {cd['after_date']}"])
    writer.writerow(["Generated UTC", _now_iso()])
    writer.writerow([])

    writer.writerow(["CHANGE DETECTION SUMMARY"])
    writer.writerow(["Before Scene ID", cd["before_scene_id"]])
    writer.writerow(["After Scene ID", cd["after_scene_id"]])
    writer.writerow(["Before Coverage (km2)", cd["before_coverage_km2"]])
    writer.writerow(["After Coverage (km2)", cd["after_coverage_km2"]])
    writer.writerow(["Loss (km2)", cd["loss_km2"]])
    writer.writerow(["Gain (km2)", cd["gain_km2"]])
    writer.writerow(["Stable (km2)", cd["stable_km2"]])
    writer.writerow(["Net Change (%)", cd["net_change_pct"]])
    writer.writerow([])

    writer.writerow(["ANNUAL COVERAGE TIME SERIES"])
    writer.writerow(["Year", "Observation Date", "Scene ID", "Total Coverage (km2)", "Dense Canopy (km2)", "Sparse Canopy (km2)", "Mean NDVI"])
    for row in timeseries:
        writer.writerow([
            row["year"],
            row["observation_date"],
            row["scene_id"],
            row["total_coverage_km2"],
            row["dense_canopy_km2"],
            row["sparse_canopy_km2"],
            row["mean_ndvi"],
        ])
    writer.writerow([])

    if vuln:
        writer.writerow(["VULNERABILITY ANALYSIS"])
        writer.writerow(["Analysis Date", vuln["analysis_date"]])
        writer.writerow(["Total Area (km2)", vuln["total_area_km2"]])
        writer.writerow(["Low Risk (km2 / %)", f"{vuln['low_risk_km2']} ({vuln['low_risk_pct']}%)"])
        writer.writerow(["Medium Risk (km2 / %)", f"{vuln['medium_risk_km2']} ({vuln['medium_risk_pct']}%)"])
        writer.writerow(["High Risk (km2 / %)", f"{vuln['high_risk_km2']} ({vuln['high_risk_pct']}%)"])
        writer.writerow(["Overall Score", vuln["overall_score"]])
        writer.writerow([])

    writer.writerow(["COASTAL CONDITIONS"])
    writer.writerow(["Observed At", coastal.get("observed_at")])
    writer.writerow(["Temperature (C)", coastal.get("temperature_c") if coastal.get("temperature_c") is not None else "Data Unavailable"])
    writer.writerow(["Sea Level (m)", coastal.get("sea_level_m") if coastal.get("sea_level_m") is not None else "Data Unavailable"])
    writer.writerow(["Rain (mm)", coastal.get("rain_mm") if coastal.get("rain_mm") is not None else "Data Unavailable"])
    writer.writerow([])

    writer.writerow(["ALERTS & VERIFICATION RECORDS"])
    writer.writerow(["Alert Code", "Title", "Severity", "Location", "Area Change (km2)", "Confidence (%)", "Detection Date", "Status", "Notes"])
    for al in alerts:
        writer.writerow([
            al["alert_code"],
            al["title"],
            al["severity"],
            al["location"],
            al["area_change_km2"],
            al["confidence_pct"],
            al["detection_date"],
            al["status"],
            al["notes"],
        ])
    writer.writerow([])

    writer.writerow(["DATA SOURCES"])
    writer.writerow(["Name", "Provider", "Status", "Endpoint", "Details"])
    for ds in datasets:
        writer.writerow([ds["name"], ds["provider"], ds["status"], ds["endpoint"], ds["details"]])

    out_path.write_text(buf.getvalue(), encoding="utf-8")
    file_size = out_path.stat().st_size
    now = _now_iso()

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO reports (report_code, title, report_format, before_date, after_date, file_path, file_size_bytes, created_at)
            VALUES (?, ?, 'CSV', ?, ?, ?, ?, ?)
            """,
            (
                report_code,
                f"Thane Creek Mangrove Dataset Export ({cd['before_date']} to {cd['after_date']})",
                cd["before_date"],
                cd["after_date"],
                str(out_path),
                file_size,
                now,
            ),
        )

    return {
        "report_code": report_code,
        "format": "CSV",
        "filename": filename,
        "file_path": str(out_path),
        "file_size_bytes": file_size,
        "created_at": now,
    }


def list_reports() -> List[Dict[str, Any]]:
    """List generated PDF/CSV reports stored in SQLite."""
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM reports ORDER BY id DESC LIMIT 30").fetchall()
    return [dict(r) for r in rows]


def get_report_by_code(report_code: str) -> Dict[str, Any] | None:
    """Fetch report metadata by code."""
    with db_session() as conn:
        row = conn.execute("SELECT * FROM reports WHERE report_code = ?", (report_code,)).fetchone()
    return dict(row) if row else None
