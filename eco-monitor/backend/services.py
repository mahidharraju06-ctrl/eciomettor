"""Business logic: readings, bills, settings and sustainability records."""
import numpy as np
from datetime import datetime, timedelta

import analytics
from db import rows, one
from validators import ApiError, parse_date, parse_number, parse_month, require, matches, today


# ------------------------------------------------------------------ settings
def get_settings(conn):
    s = {r["key"]: float(r["value"]) for r in rows(conn, "SELECT key, value FROM settings")}
    return {"tariff_residential": s["tariff_residential"], "tariff_commercial": s["tariff_commercial"],
            "emission_factor": s["emission_factor"]}


def update_settings(conn, data):
    clean = {}
    for key, label in (("tariff_residential", "Residential tariff"), ("tariff_commercial", "Commercial tariff")):
        if key in data:
            clean[key] = parse_number(data[key], label, key, "amount", allow_zero=False)
    if "emission_factor" in data:
        clean["emission_factor"] = parse_number(data["emission_factor"], "Emission factor", "emission_factor", "factor", allow_zero=False)
    if not clean:
        raise ApiError("Nothing to update.")
    for key, value in clean.items():
        conn.execute("UPDATE settings SET value=? WHERE key=?", (str(value), key))
    conn.commit()
    return get_settings(conn)


# ------------------------------------------------------------------ readings
METER_SQL = ("SELECT m.id, m.meter_number, m.status, b.id AS building_id, b.name AS building, b.type, "
             "c.consumer_id, c.name AS consumer FROM meters m JOIN buildings b ON b.id=m.building_id "
             "JOIN consumers c ON c.id=b.consumer_id WHERE m.id=?")


def get_meter(conn, meter_id):
    try:
        meter = one(conn, METER_SQL, (int(meter_id),))
    except (TypeError, ValueError):
        meter = None
    if not meter:
        raise ApiError("Please choose a valid meter.", 400, "meter_id")
    return meter


def previous_reading(conn, meter_id):
    return one(conn, "SELECT reading_date, reading_value FROM readings WHERE meter_id=? ORDER BY reading_date DESC LIMIT 1",
               (meter_id,))


def add_reading(conn, data):
    meter = get_meter(conn, data.get("meter_id"))
    if meter["status"] != "Active":
        raise ApiError("This meter is Inactive. Set it to Active in Management before adding readings.", 400, "meter_id")
    day = parse_date(data.get("reading_date"), "Reading date", "reading_date")
    value = parse_number(data.get("reading_value"), "Current reading", "reading_value", "reading")
    if day > today():
        raise ApiError("Reading date cannot be in the future.", 400, "reading_date")
    if one(conn, "SELECT id FROM readings WHERE meter_id=? AND reading_date=?", (meter["id"], day.isoformat())):
        raise ApiError(f"A reading for {meter['meter_number']} on {day} already exists.", 409, "reading_date")
    prev = previous_reading(conn, meter["id"])
    if prev:
        prev_day = datetime.strptime(prev["reading_date"], "%Y-%m-%d").date()
        if day < prev_day:
            raise ApiError(f"Reading date must be after the last reading ({prev['reading_date']}).", 400, "reading_date")
        if value < prev["reading_value"]:
            raise ApiError(f"Current reading ({value}) cannot be lower than the previous reading ({prev['reading_value']}).",
                           400, "reading_value")
        consumption, days = round(value - prev["reading_value"], 2), (day - prev_day).days
    else:
        consumption, days = 0.0, 0   # first reading of a meter = opening reading
    conn.execute("INSERT INTO readings (meter_id, reading_date, reading_value, consumption, days) VALUES (?,?,?,?,?)",
                 (meter["id"], day.isoformat(), value, consumption, days))
    conn.commit()
    alert = analytics.latest_alert(conn, meter["id"]) if days else None
    return {"meter": meter["meter_number"], "reading_date": day.isoformat(), "reading_value": value,
            "previous_value": prev["reading_value"] if prev else None, "consumption": consumption, "days": days,
            "opening": not prev, "alert": alert}


# --------------------------------------------------------------------- bills
BILL_SQL = ("SELECT bl.bill_id, bl.period_start, bl.period_end, bl.units, bl.rate, bl.amount, bl.reading_days, bl.generated_on, "
            "m.meter_number, b.name AS building, b.type, c.consumer_id, c.name AS consumer, c.address "
            "FROM bills bl JOIN meters m ON m.id=bl.meter_id JOIN buildings b ON b.id=m.building_id "
            "JOIN consumers c ON c.id=b.consumer_id")


def bill_preview(conn, meter_id, start_s, end_s):
    meter = get_meter(conn, meter_id)
    start = parse_date(start_s, "Period start", "period_start")
    end = parse_date(end_s, "Period end", "period_end")
    if start > end:
        raise ApiError("Period start must be on or before period end.", 400, "period_start")
    data = rows(conn, "SELECT consumption FROM readings WHERE meter_id=? AND days>0 AND reading_date BETWEEN ? AND ?",
                (meter["id"], start.isoformat(), end.isoformat()))
    if not data:
        raise ApiError(f"No readings found for {meter['meter_number']} between {start} and {end}.", 400, "period_start")
    units = round(float(np.sum([r["consumption"] for r in data])), 2)
    settings = get_settings(conn)
    rate = settings["tariff_residential"] if meter["type"] == "Residential" else settings["tariff_commercial"]
    amount = round(units * rate, 2)
    return {"meter": meter, "period_start": start.isoformat(), "period_end": end.isoformat(), "units": units,
            "rate": rate, "amount": amount, "reading_days": len(data)}


def create_bill(conn, meter_id, start_s, end_s):
    p = bill_preview(conn, meter_id, start_s, end_s)
    clash = one(conn, "SELECT bill_id FROM bills WHERE meter_id=? AND period_start<=? AND period_end>=?",
                (p["meter"]["id"], p["period_end"], p["period_start"]))
    if clash:
        raise ApiError(f"A bill ({clash['bill_id']}) already covers part of this period for {p['meter']['meter_number']}.", 409)
    require("amount", f"{p['amount']:.2f}", "Bill amount")
    prefix = "BILL-" + p["period_end"][:7].replace("-", "")
    seq = one(conn, "SELECT COUNT(*) AS n FROM bills WHERE bill_id LIKE ?", (prefix + "-%",))["n"] + 1
    bill_id = f"{prefix}-{seq:03d}"
    if not matches("billing_id", bill_id):
        raise ApiError("Could not create a valid billing ID.", 500)
    conn.execute("INSERT INTO bills (bill_id, meter_id, period_start, period_end, units, rate, amount, reading_days, generated_on) "
                 "VALUES (?,?,?,?,?,?,?,?,?)",
                 (bill_id, p["meter"]["id"], p["period_start"], p["period_end"], p["units"], p["rate"], p["amount"],
                  p["reading_days"], today().isoformat()))
    conn.commit()
    return one(conn, BILL_SQL + " WHERE bl.bill_id=?", (bill_id,))


# ------------------------------------------------------------- sustainability
def add_renewable(conn, data):
    building = one(conn, "SELECT id, name FROM buildings WHERE id=?", (data.get("building_id"),))
    if not building:
        raise ApiError("Please choose a building.", 400, "building_id")
    day = parse_date(data.get("record_date"), "Date", "record_date")
    kwh = parse_number(data.get("renewable_kwh"), "Renewable electricity (kWh)", "renewable_kwh", "reading")
    used = one(conn, "SELECT SUM(r.consumption) AS total FROM readings r JOIN meters m ON m.id=r.meter_id "
                     "WHERE m.building_id=? AND r.reading_date=? AND r.days>0", (building["id"], day.isoformat()))["total"]
    if used is None:
        raise ApiError(f"No consumption reading exists for {building['name']} on {day}. Add the meter reading first.", 400, "record_date")
    if kwh > used:
        raise ApiError(f"Renewable electricity ({kwh} kWh) cannot exceed the building's consumption that day ({round(used, 2)} kWh).",
                       400, "renewable_kwh")
    if one(conn, "SELECT id FROM renewable_records WHERE building_id=? AND record_date=?", (building["id"], day.isoformat())):
        raise ApiError(f"A renewable record for {building['name']} on {day} already exists.", 409, "record_date")
    conn.execute("INSERT INTO renewable_records (building_id, record_date, renewable_kwh) VALUES (?,?,?)",
                 (building["id"], day.isoformat(), kwh))
    conn.commit()


def save_history(conn, month_s):
    month = parse_month(month_s)
    factor = get_settings(conn)["emission_factor"]
    frame = analytics.sustainability_frame(conn, factor)
    frame = frame[frame["month"] == month]
    if frame.empty:
        raise ApiError(f"There is no consumption data for {month}.", 400, "month")
    t = analytics.sustainability_totals(frame)
    existed = one(conn, "SELECT id FROM environment_history WHERE month=?", (month,))
    values = (t["total_kwh"], t["renewable_kwh"], t["grid_kwh"], t["carbon_kg"], t["avoided_kg"], t["renewable_pct"],
              factor, today().isoformat())
    if existed:
        conn.execute("UPDATE environment_history SET total_kwh=?, renewable_kwh=?, grid_kwh=?, carbon_kg=?, avoided_kg=?, "
                     "renewable_pct=?, emission_factor=?, recorded_on=? WHERE month=?", values + (month,))
    else:
        conn.execute("INSERT INTO environment_history (total_kwh, renewable_kwh, grid_kwh, carbon_kg, avoided_kg, renewable_pct, "
                     "emission_factor, recorded_on, month) VALUES (?,?,?,?,?,?,?,?,?)", values + (month,))
    conn.commit()
    return {"month": month, "updated": bool(existed), **t}
