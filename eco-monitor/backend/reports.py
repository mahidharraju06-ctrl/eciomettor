"""Report data builders and CSV / PDF writers."""
import io
from datetime import date

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import analytics
import services
from db import rows

GREEN = colors.HexColor("#166534")
LIGHT = colors.HexColor("#ecf6ef")
TITLE = "EcoWatt Monitor - Sustainability Monitoring System"


def build_report(conn, kind, period="monthly"):
    """Return dict(title, filename, summary[list of text], sections[list of (heading, columns, rows)])."""
    today = date.today().isoformat()
    if kind == "bills":
        data = rows(conn, services.BILL_SQL + " ORDER BY bl.period_end DESC, bl.bill_id")
        cols = ["bill_id", "consumer_id", "consumer", "building", "type", "meter_number", "period_start", "period_end",
                "units", "rate", "amount", "generated_on"]
        table = [[r[c] for c in cols] for r in data]
        total = round(sum(r["amount"] for r in data), 2)
        units = round(sum(r["units"] for r in data), 2)
        return {"title": "Electricity Bills Report", "filename": f"bills_report_{today}",
                "summary": [f"Bills generated: {len(data)}", f"Total units billed: {units} kWh", f"Total billed amount: Rs. {total:,.2f}"],
                "sections": [("Billing history", cols, table)]}
    if kind == "consumption":
        period = period if period in ("daily", "weekly", "monthly") else "monthly"
        df = analytics.readings_df(conn)
        s = analytics.numpy_stats(df["consumption"].to_numpy()) if not df.empty else analytics.numpy_stats([])
        summary = analytics.period_summary(df, period)
        cols = ["period", "building", "total_kwh", "average_kwh", "max_kwh", "min_kwh", "readings"]
        table = [[r[c] for c in cols] for r in summary["by_building"]]
        return {"title": f"Consumption Summary Report ({period.capitalize()})", "filename": f"consumption_{period}_{today}",
                "summary": [f"Total consumption: {s['total']} kWh", f"Average per reading: {s['average']} kWh",
                            f"Maximum: {s['maximum']} kWh", f"Minimum: {s['minimum']} kWh", f"Readings analysed: {s['count']}"],
                "sections": [(f"{period.capitalize()} consumption by building", cols, table)]}
    if kind == "sustainability":
        factor = services.get_settings(conn)["emission_factor"]
        frame = analytics.sustainability_frame(conn, factor)
        t = analytics.sustainability_totals(frame)
        cols = ["month", "building", "type", "total_kwh", "renewable_kwh", "grid_kwh", "carbon_kg", "avoided_kg", "renewable_pct"]
        table = frame[cols].values.tolist() if not frame.empty else []
        by_month = analytics.summarise(frame, "month")
        mcols = ["month", "total_kwh", "renewable_kwh", "carbon_kg", "avoided_kg", "renewable_pct"]
        return {"title": "Environmental Sustainability Report", "filename": f"sustainability_report_{today}",
                "summary": [f"Total consumption: {t['total_kwh']} kWh", f"Renewable electricity: {t['renewable_kwh']} kWh ({t['renewable_pct']}%)",
                            f"Estimated carbon emissions: {t['carbon_kg']} kg CO2", f"Emissions avoided by renewables: {t['avoided_kg']} kg CO2",
                            f"Demonstration emission factor: {factor} kg CO2 per kWh"],
                "sections": [("Monthly summary", mcols, [[r[c] for c in mcols] for r in by_month]),
                             ("Month and building detail", cols, table)]}
    raise KeyError(kind)


def to_csv(report):
    """Flat CSV: the last (most detailed) section of the report."""
    _, cols, table = report["sections"][-1]
    return pd.DataFrame(table, columns=cols).to_csv(index=False)


def _table(cols, table, width):
    head = [c.replace("_", " ").title() for c in cols]
    t = Table([head] + [[("" if v is None else v) for v in row] for row in table], repeatRows=1,
              colWidths=[width / len(cols)] * len(cols))
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), GREEN), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c8d9ce")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return t


def to_pdf(report):
    buf = io.BytesIO()
    page = landscape(A4)
    doc = SimpleDocTemplate(buf, pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=report["title"], author="EcoWatt Monitor")
    styles = getSampleStyleSheet()
    story = [Paragraph(report["title"], styles["Title"]),
             Paragraph(f"{TITLE}<br/>Generated on {date.today().isoformat()}", styles["Normal"]), Spacer(1, 6 * mm)]
    story += [Paragraph(line, styles["Normal"]) for line in report["summary"]]
    for heading, cols, table in report["sections"]:
        story += [Spacer(1, 6 * mm), Paragraph(heading, styles["Heading3"])]
        story.append(_table(cols, table, page[0] - 24 * mm) if table else Paragraph("No records yet.", styles["Normal"]))
    doc.build(story)
    return buf.getvalue()


def bill_pdf(bill):
    """A one-page bill for a single meter."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, title=bill["bill_id"])
    styles = getSampleStyleSheet()
    lines = [("Billing ID", bill["bill_id"]), ("Generated on", bill["generated_on"]), ("Consumer", f"{bill['consumer']} ({bill['consumer_id']})"),
             ("Address", bill["address"]), ("Building", f"{bill['building']} ({bill['type']})"), ("Meter number", bill["meter_number"]),
             ("Billing period", f"{bill['period_start']} to {bill['period_end']}"), ("Days with readings", str(bill["reading_days"])),
             ("Units consumed", f"{bill['units']:.2f} kWh"), ("Tariff rate", f"Rs. {bill['rate']:.2f} per kWh")]
    t = Table(lines, colWidths=[50 * mm, 115 * mm])
    t.setStyle(TableStyle([("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, LIGHT]),
                           ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c8d9ce")), ("TOPPADDING", (0, 0), (-1, -1), 6),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    total = Table([["Amount payable", f"Rs. {bill['amount']:,.2f}"]], colWidths=[50 * mm, 115 * mm])
    total.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GREEN), ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                               ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 13),
                               ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    doc.build([Paragraph("Electricity Bill", styles["Title"]), Paragraph(TITLE, styles["Normal"]), Spacer(1, 8 * mm), t, Spacer(1, 6 * mm), total,
               Spacer(1, 8 * mm), Paragraph("Demonstration tariff for a college project. This is not a real electricity bill.", styles["Italic"])])
    return buf.getvalue()
