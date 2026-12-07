"""Flask API for EcoWatt Monitor."""
import os
import sqlite3
from datetime import timedelta

import numpy as np
import pandas as pd
from flask import Flask, Response, jsonify, request, send_from_directory
from flask.json.provider import DefaultJSONProvider

import analytics
import reports
import scraper
import services
from db import get_conn, init_db, one, rows
from validators import ApiError, matches, parse_date, parse_number, parse_month, require, text_length, today

DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")


class Provider(DefaultJSONProvider):
    """Lets jsonify() handle NumPy / Pandas values."""

    @staticmethod
    def default(o):
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, pd.Timestamp):
            return o.strftime("%Y-%m-%d")
        return DefaultJSONProvider.default(o)


app = Flask(__name__, static_folder=None)
app.json = Provider(app)


@app.errorhandler(ApiError)
def handle_api_error(e):
    return jsonify(error=e.message, field=e.field), e.status


@app.errorhandler(sqlite3.IntegrityError)
def handle_integrity(e):
    return jsonify(error="This record conflicts with an existing one (duplicate or still in use)."), 409


@app.errorhandler(404)
def handle_404(e):
    if request.path.startswith("/api/"):
        return jsonify(error="Not found."), 404
    index = os.path.join(DIST, "index.html")
    if os.path.exists(index):
        return send_from_directory(DIST, "index.html")
    return jsonify(error="Frontend not built. Run the React dev server (npm run dev)."), 404


@app.errorhandler(Exception)
def handle_unexpected(e):
    app.logger.exception(e)
    return jsonify(error="Something went wrong on the server."), 500


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be JSON.")
    return data


def like(q):
    return f"%{(q or '').strip()}%"


# ======================================================================= dashboard
@app.get("/api/dashboard")
def dashboard():
    conn = get_conn()
    df = analytics.readings_df(conn)
    last30 = df[df["reading_date"] >= pd.Timestamp(today() - timedelta(days=29))] if not df.empty else df
    bills = one(conn, "SELECT COUNT(*) AS n, COALESCE(SUM(amount),0) AS total FROM bills")
    alerts = analytics.all_alerts(conn)
    result = {
        "consumers": one(conn, "SELECT COUNT(*) AS n FROM consumers")["n"],
        "buildings": one(conn, "SELECT COUNT(*) AS n FROM buildings")["n"],
        "meters": one(conn, "SELECT COUNT(*) AS n FROM meters")["n"],
        "active_meters": one(conn, "SELECT COUNT(*) AS n FROM meters WHERE status='Active'")["n"],
        "consumption": analytics.numpy_stats(df["consumption"].to_numpy() if not df.empty else []),
        "consumption_30d": analytics.numpy_stats(last30["consumption"].to_numpy() if not last30.empty else []),
        "bills_count": bills["n"], "bills_total": round(bills["total"], 2),
        "alerts": alerts,
        "trend": [{"date": r["period"], "kwh": r["total_kwh"]} for r in analytics.period_summary(last30, "daily")["overall"]],
        "by_building": [{"building": r["building"], "kwh": r["total_kwh"]} for r in analytics.compare_buildings(last30)],
    }
    conn.close()
    return jsonify(result)


# ======================================================================= management
@app.get("/api/next-ids")
def next_ids():
    conn = get_conn()
    c = one(conn, "SELECT MAX(CAST(substr(consumer_id,5) AS INTEGER)) AS n FROM consumers")["n"] or 0
    m = one(conn, "SELECT MAX(CAST(substr(meter_number,5) AS INTEGER)) AS n FROM meters")["n"] or 10000
    conn.close()
    return jsonify(consumer_id=f"CON-{c + 1:03d}", meter_number=f"MTR-{m + 1:05d}")


def consumer_fields(data, conn, existing_id=None):
    name = require("person_name", data.get("name"), "Name", "name")
    phone = require("phone", data.get("phone"), "Phone number", "phone")
    address = text_length(data.get("address"), "Address", 5, 120, "address")
    if one(conn, "SELECT id FROM consumers WHERE phone=? AND id IS NOT ?", (phone, existing_id)):
        raise ApiError("Another consumer already uses this phone number.", 409, "phone")
    return name, phone, address


@app.get("/api/consumers")
def list_consumers():
    q = like(request.args.get("q"))
    conn = get_conn()
    data = rows(conn, "SELECT c.*, (SELECT COUNT(*) FROM buildings b WHERE b.consumer_id=c.id) AS buildings FROM consumers c "
                      "WHERE c.consumer_id LIKE ? OR c.name LIKE ? OR c.phone LIKE ? OR c.address LIKE ? ORDER BY c.consumer_id", (q,) * 4)
    conn.close()
    return jsonify(data)


@app.post("/api/consumers")
def add_consumer():
    d, conn = body(), get_conn()
    cid = require("consumer_id", d.get("consumer_id"), "Consumer ID", "consumer_id")
    if one(conn, "SELECT id FROM consumers WHERE consumer_id=?", (cid,)):
        raise ApiError(f"Consumer ID {cid} already exists.", 409, "consumer_id")
    name, phone, address = consumer_fields(d, conn)
    conn.execute("INSERT INTO consumers (consumer_id, name, phone, address) VALUES (?,?,?,?)", (cid, name, phone, address))
    conn.commit(); conn.close()
    return jsonify(ok=True), 201


@app.put("/api/consumers/<int:cid>")
def edit_consumer(cid):
    d, conn = body(), get_conn()
    if not one(conn, "SELECT id FROM consumers WHERE id=?", (cid,)):
        raise ApiError("Consumer not found.", 404)
    name, phone, address = consumer_fields(d, conn, cid)
    conn.execute("UPDATE consumers SET name=?, phone=?, address=? WHERE id=?", (name, phone, address, cid))
    conn.commit(); conn.close()
    return jsonify(ok=True)


@app.delete("/api/consumers/<int:cid>")
def delete_consumer(cid):
    conn = get_conn()
    if one(conn, "SELECT id FROM buildings WHERE consumer_id=? LIMIT 1", (cid,)):
        raise ApiError("This consumer still owns buildings. Delete or reassign the buildings first.", 409)
    conn.execute("DELETE FROM consumers WHERE id=?", (cid,)); conn.commit(); conn.close()
    return jsonify(ok=True)


def building_fields(d, conn, existing_id=None):
    name = require("building_name", d.get("name"), "Building name", "name")
    btype = d.get("type")
    if btype not in ("Residential", "Commercial"):
        raise ApiError("Building type must be Residential or Commercial.", 400, "type")
    address = text_length(d.get("address"), "Address", 5, 120, "address")
    if not one(conn, "SELECT id FROM consumers WHERE id=?", (d.get("consumer_id"),)):
        raise ApiError("Please choose the consumer who owns this building.", 400, "consumer_id")
    if one(conn, "SELECT id FROM buildings WHERE name=? COLLATE NOCASE AND id IS NOT ?", (name, existing_id)):
        raise ApiError(f"A building named '{name}' already exists.", 409, "name")
    return name, btype, address, int(d["consumer_id"])


@app.get("/api/buildings")
def list_buildings():
    q = like(request.args.get("q"))
    conn = get_conn()
    data = rows(conn, "SELECT b.*, c.name AS consumer, c.consumer_id AS consumer_code, "
                      "(SELECT COUNT(*) FROM meters m WHERE m.building_id=b.id) AS meters FROM buildings b "
                      "JOIN consumers c ON c.id=b.consumer_id WHERE b.name LIKE ? OR b.type LIKE ? OR b.address LIKE ? OR c.name LIKE ? "
                      "ORDER BY b.name", (q,) * 4)
    conn.close()
    return jsonify(data)


@app.post("/api/buildings")
def add_building():
    d, conn = body(), get_conn()
    conn.execute("INSERT INTO buildings (name, type, address, consumer_id) VALUES (?,?,?,?)", building_fields(d, conn))
    conn.commit(); conn.close()
    return jsonify(ok=True), 201


@app.put("/api/buildings/<int:bid>")
def edit_building(bid):
    d, conn = body(), get_conn()
    if not one(conn, "SELECT id FROM buildings WHERE id=?", (bid,)):
        raise ApiError("Building not found.", 404)
    conn.execute("UPDATE buildings SET name=?, type=?, address=?, consumer_id=? WHERE id=?", building_fields(d, conn, bid) + (bid,))
    conn.commit(); conn.close()
    return jsonify(ok=True)


@app.delete("/api/buildings/<int:bid>")
def delete_building(bid):
    conn = get_conn()
    if one(conn, "SELECT id FROM meters WHERE building_id=? LIMIT 1", (bid,)):
        raise ApiError("This building still has meters. Delete the meters first.", 409)
    conn.execute("DELETE FROM buildings WHERE id=?", (bid,)); conn.commit(); conn.close()
    return jsonify(ok=True)


def meter_fields(d, conn):
    if not one(conn, "SELECT id FROM buildings WHERE id=?", (d.get("building_id"),)):
        raise ApiError("Please choose a building for this meter.", 400, "building_id")
    installed = parse_date(d.get("installed_on"), "Installation date", "installed_on")
    if installed > today():
        raise ApiError("Installation date cannot be in the future.", 400, "installed_on")
    if d.get("status") not in ("Active", "Inactive"):
        raise ApiError("Status must be Active or Inactive.", 400, "status")
    return int(d["building_id"]), installed.isoformat(), d["status"]


@app.get("/api/meters")
def list_meters():
    q = like(request.args.get("q"))
    conn = get_conn()
    data = rows(conn, "SELECT m.*, b.name AS building, b.type, c.name AS consumer, "
                      "(SELECT reading_value FROM readings r WHERE r.meter_id=m.id ORDER BY reading_date DESC LIMIT 1) AS last_reading, "
                      "(SELECT reading_date FROM readings r WHERE r.meter_id=m.id ORDER BY reading_date DESC LIMIT 1) AS last_date "
                      "FROM meters m JOIN buildings b ON b.id=m.building_id JOIN consumers c ON c.id=b.consumer_id "
                      "WHERE m.meter_number LIKE ? OR b.name LIKE ? OR c.name LIKE ? ORDER BY m.meter_number", (q,) * 3)
    conn.close()
    return jsonify(data)


@app.post("/api/meters")
def add_meter():
    d, conn = body(), get_conn()
    number = require("meter_number", d.get("meter_number"), "Meter number", "meter_number")
    if one(conn, "SELECT id FROM meters WHERE meter_number=?", (number,)):
        raise ApiError(f"Meter number {number} already exists.", 409, "meter_number")
    conn.execute("INSERT INTO meters (meter_number, building_id, installed_on, status) VALUES (?,?,?,?)", (number,) + meter_fields(d, conn))
    conn.commit(); conn.close()
    return jsonify(ok=True), 201


@app.put("/api/meters/<int:mid>")
def edit_meter(mid):
    d, conn = body(), get_conn()
    if not one(conn, "SELECT id FROM meters WHERE id=?", (mid,)):
        raise ApiError("Meter not found.", 404)
    conn.execute("UPDATE meters SET building_id=?, installed_on=?, status=? WHERE id=?", meter_fields(d, conn) + (mid,))
    conn.commit(); conn.close()
    return jsonify(ok=True)


@app.delete("/api/meters/<int:mid>")
def delete_meter(mid):
    conn = get_conn()
    if one(conn, "SELECT id FROM readings WHERE meter_id=? LIMIT 1", (mid,)) or one(conn, "SELECT id FROM bills WHERE meter_id=? LIMIT 1", (mid,)):
        raise ApiError("This meter has readings or bills and cannot be deleted. Set it to Inactive instead.", 409)
    conn.execute("DELETE FROM meters WHERE id=?", (mid,)); conn.commit(); conn.close()
    return jsonify(ok=True)


# ======================================================================= consumption
@app.get("/api/readings/previous")
def previous():
    conn = get_conn()
    meter = services.get_meter(conn, request.args.get("meter_id"))
    prev = services.previous_reading(conn, meter["id"])
    conn.close()
    return jsonify(meter=meter, previous=prev)


@app.get("/api/readings")
def list_readings():
    conn = get_conn()
    meter_id = request.args.get("meter_id", type=int)
    limit = min(request.args.get("limit", 100, type=int), 500)
    meters = [meter_id] if meter_id else [m["id"] for m in rows(conn, "SELECT id FROM meters")]
    out = []
    for mid in meters:
        info = services.get_meter(conn, mid)
        flagged = {r["reading_date"]: r for r in analytics.flagged_readings(conn, mid)}
        for r in rows(conn, "SELECT reading_date, reading_value, consumption, days FROM readings WHERE meter_id=?", (mid,)):
            f = flagged.get(r["reading_date"], {})
            out.append({**r, "meter_id": mid, "meter_number": info["meter_number"], "building": info["building"],
                        "high": f.get("high", False), "average": f.get("average"), "percent": f.get("percent")})
    out.sort(key=lambda r: (r["reading_date"], r["meter_number"]), reverse=True)
    conn.close()
    return jsonify(out[:limit])


@app.post("/api/readings")
def add_reading():
    conn = get_conn()
    result = services.add_reading(conn, body())
    conn.close()
    return jsonify(result), 201


@app.get("/api/consumption/stats")
def consumption_stats():
    conn = get_conn()
    df = analytics.readings_df(conn, request.args.get("building_id", type=int))
    stats = analytics.numpy_stats(df["consumption"].to_numpy() if not df.empty else [])
    conn.close()
    return jsonify(stats)


@app.get("/api/consumption/summary")
def consumption_summary():
    period = request.args.get("period", "daily")
    if period not in ("daily", "weekly", "monthly"):
        raise ApiError("Period must be daily, weekly or monthly.")
    conn = get_conn()
    df = analytics.readings_df(conn, request.args.get("building_id", type=int))
    result = analytics.period_summary(df, period)
    conn.close()
    result["by_building"] = sorted(result["by_building"], key=lambda r: (r["period"], r["building"]), reverse=True)
    result["overall"] = sorted(result["overall"], key=lambda r: r["period"], reverse=True)
    return jsonify(result)


# ======================================================================= analytics
@app.get("/api/analytics")
def analytics_view():
    days = request.args.get("days", 30, type=int)
    building_id = request.args.get("building_id", type=int)
    start = (today() - timedelta(days=days - 1)).isoformat() if days > 0 else None
    conn = get_conn()
    everything = analytics.readings_df(conn, start=start)                      # all buildings, for comparison
    selected = analytics.readings_df(conn, building_id, start=start)           # the chosen building
    result = {
        "stats": analytics.numpy_stats(selected["consumption"].to_numpy() if not selected.empty else []),
        "by_building": analytics.compare_buildings(everything),
        "trend": analytics.trend_table(selected),
        "monthly": analytics.monthly_comparison(analytics.readings_df(conn)),
        "buildings": [b["name"] for b in rows(conn, "SELECT name FROM buildings ORDER BY name")],
        "alerts": analytics.all_alerts(conn),
        "threshold_pct": int(analytics.ALERT_THRESHOLD * 100), "min_history": analytics.MIN_HISTORY,
    }
    conn.close()
    return jsonify(result)


# ======================================================================= bills
@app.get("/api/settings")
def get_settings():
    conn = get_conn(); s = services.get_settings(conn); conn.close()
    return jsonify(s)


@app.put("/api/settings")
def put_settings():
    conn = get_conn(); s = services.update_settings(conn, body()); conn.close()
    return jsonify(s)


@app.get("/api/bills")
def list_bills():
    q = like(request.args.get("q"))
    conn = get_conn()
    data = rows(conn, services.BILL_SQL + " WHERE bl.bill_id LIKE ? OR c.name LIKE ? OR b.name LIKE ? OR m.meter_number LIKE ? "
                                          "ORDER BY bl.period_end DESC, bl.bill_id DESC", (q,) * 4)
    conn.close()
    return jsonify(data)


@app.get("/api/bills/preview")
def preview_bill():
    conn = get_conn()
    p = services.bill_preview(conn, request.args.get("meter_id"), request.args.get("period_start"), request.args.get("period_end"))
    conn.close()
    return jsonify(p)


@app.post("/api/bills")
def generate_bill():
    d, conn = body(), get_conn()
    bill = services.create_bill(conn, d.get("meter_id"), d.get("period_start"), d.get("period_end"))
    conn.close()
    return jsonify(bill), 201


@app.post("/api/bills/bulk")
def generate_all_bills():
    d, conn = body(), get_conn()
    created, skipped = [], []
    for m in rows(conn, "SELECT id, meter_number FROM meters WHERE status='Active' ORDER BY id"):
        try:
            created.append(services.create_bill(conn, m["id"], d.get("period_start"), d.get("period_end"))["bill_id"])
        except ApiError as e:
            if e.field in ("period_start", "period_end"):   # the dates themselves are wrong, so stop
                raise
            skipped.append(f"{m['meter_number']}: {e.message}")
    conn.close()
    return jsonify(created=created, skipped=skipped), 201 if created else 200


def download(content, filename, mime):
    return Response(content, mimetype=mime, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/bills/<bill_id>/pdf")
def bill_pdf(bill_id):
    if not matches("billing_id", bill_id):
        raise ApiError("Invalid billing ID format.", 400)
    conn = get_conn()
    bill = one(conn, services.BILL_SQL + " WHERE bl.bill_id=?", (bill_id,))
    conn.close()
    if not bill:
        raise ApiError("Bill not found.", 404)
    return download(reports.bill_pdf(bill), f"{bill_id}.pdf", "application/pdf")


# ======================================================================= sustainability
@app.get("/api/sustainability")
def sustainability():
    conn = get_conn()
    factor = services.get_settings(conn)["emission_factor"]
    frame = analytics.sustainability_frame(conn, factor)
    by_building = analytics.summarise(frame, "building")
    alerts = analytics.all_alerts(conn)
    result = {"emission_factor": factor, "totals": analytics.sustainability_totals(frame), "by_building": by_building,
              "monthly": analytics.summarise(frame, "month"),
              "recommendations": analytics.recommendations(conn, frame, alerts, by_building),
              "history": rows(conn, "SELECT * FROM environment_history ORDER BY month DESC")}
    conn.close()
    return jsonify(result)


@app.get("/api/renewable")
def list_renewable():
    conn = get_conn()
    data = rows(conn, "SELECT r.id, r.record_date, r.renewable_kwh, b.name AS building FROM renewable_records r "
                      "JOIN buildings b ON b.id=r.building_id ORDER BY r.record_date DESC, b.name LIMIT 30")
    conn.close()
    return jsonify(data)


@app.post("/api/renewable")
def add_renewable():
    conn = get_conn(); services.add_renewable(conn, body()); conn.close()
    return jsonify(ok=True), 201


@app.post("/api/sustainability/history")
def save_history():
    conn = get_conn(); result = services.save_history(conn, body().get("month")); conn.close()
    return jsonify(result), 201


# ======================================================================= public information (scraping)
@app.get("/api/public-info")
def public_info():
    conn = get_conn()
    data = []
    for key, src in scraper.SOURCES.items():
        data.append(scraper.last_saved(conn, key) or {"source": key, "name": src["name"], "topic": src["topic"], "url": src["url"],
                                                      "retrieved_on": None, "page_title": "", "description": "", "items": [], "error": None})
    conn.close()
    return jsonify(data)


@app.post("/api/public-info/fetch")
def fetch_public_info():
    key = str(body().get("source", "")).upper()
    if key not in scraper.SOURCES:
        raise ApiError("Unknown source. Allowed sources: " + ", ".join(scraper.SOURCES), 400)
    conn = get_conn()
    result = scraper.fetch_source(key)
    if result["error"] is None:
        scraper.save_result(conn, result)
    else:   # keep showing the last good extraction, if there is one
        old = scraper.last_saved(conn, key)
        if old:
            old["error"] = result["error"] + f" Showing the result saved on {old['retrieved_on']}."
            result = old
    conn.close()
    return jsonify(result)


# ======================================================================= reports
@app.get("/api/reports/overview")
def reports_overview():
    conn = get_conn()
    result = {
        "bills": one(conn, "SELECT COUNT(*) AS count, COALESCE(SUM(amount),0) AS total FROM bills"),
        "consumption": one(conn, "SELECT COUNT(*) AS count, MIN(reading_date) AS first, MAX(reading_date) AS last FROM readings WHERE days>0"),
        "sustainability": one(conn, "SELECT COUNT(*) AS count, MAX(month) AS latest FROM environment_history"),
    }
    conn.close()
    return jsonify(result)


@app.get("/api/reports/<kind>")
def report(kind):
    fmt = request.args.get("format", "csv")
    if kind not in ("bills", "consumption", "sustainability"):
        raise ApiError("Unknown report.", 404)
    if fmt not in ("csv", "pdf"):
        raise ApiError("Format must be csv or pdf.")
    conn = get_conn()
    rep = reports.build_report(conn, kind, request.args.get("period", "monthly"))
    conn.close()
    if fmt == "pdf":
        return download(reports.to_pdf(rep), rep["filename"] + ".pdf", "application/pdf")
    return download(reports.to_csv(rep), rep["filename"] + ".csv", "text/csv")


# ======================================================================= frontend (after `npm run build`)
@app.get("/")
def index():
    if os.path.exists(os.path.join(DIST, "index.html")):
        return send_from_directory(DIST, "index.html")
    return jsonify(message="EcoWatt Monitor API is running. Start the React app with `npm run dev`.")


@app.get("/assets/<path:name>")
def assets(name):
    return send_from_directory(os.path.join(DIST, "assets"), name)


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
