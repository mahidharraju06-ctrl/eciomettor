"""Calculations: NumPy for statistics, Pandas for grouping and comparisons."""
import numpy as np
import pandas as pd

from db import rows

ALERT_THRESHOLD = 1.5   # alert when daily usage is more than 150% of the historical average
MIN_HISTORY = 3         # at least three previous valid daily readings are required
COLUMNS = ["reading_date", "consumption", "days", "meter_number", "building_id", "building", "type"]


# ------------------------------------------------------------------ NumPy
def numpy_stats(values):
    """Total, average, maximum and minimum using NumPy functions."""
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return {"total": 0.0, "average": 0.0, "maximum": 0.0, "minimum": 0.0, "count": 0}
    return {
        "total": round(float(np.sum(arr)), 2),
        "average": round(float(np.mean(arr)), 2),
        "maximum": round(float(np.max(arr)), 2),
        "minimum": round(float(np.min(arr)), 2),
        "count": int(arr.size),
    }


def flag_series(daily_values, threshold=ALERT_THRESHOLD, min_history=MIN_HISTORY):
    """For each daily value, compare it with the average of all EARLIER valid daily values.

    A value is 'high' when it is above threshold x average and at least `min_history`
    earlier readings exist.
    """
    out = []
    for i, value in enumerate(daily_values):
        history = np.asarray(daily_values[:i], dtype=float)
        if history.size >= min_history:
            avg = float(np.mean(history))
            out.append({"average": round(avg, 2), "high": bool(avg > 0 and value > threshold * avg),
                        "percent": round(value / avg * 100, 1) if avg > 0 else None})
        else:
            out.append({"average": None, "high": False, "percent": None})
    return out


def meter_series(conn, meter_id):
    """Valid daily readings of one meter (opening readings are excluded), oldest first."""
    data = rows(conn, "SELECT reading_date, consumption, days FROM readings WHERE meter_id=? AND days>0 "
                      "ORDER BY reading_date", (meter_id,))
    for r in data:
        r["daily"] = r["consumption"] / r["days"]
    return data


def flagged_readings(conn, meter_id):
    data = meter_series(conn, meter_id)
    flags = flag_series([r["daily"] for r in data])
    for r, f in zip(data, flags):
        r.update(average=f["average"], high=f["high"], percent=f["percent"])
    return data


def latest_alert(conn, meter_id):
    """Alert for the most recent reading of a meter, or None."""
    data = flagged_readings(conn, meter_id)
    if data and data[-1]["high"]:
        last = data[-1]
        meter = rows(conn, "SELECT m.meter_number, b.name AS building FROM meters m JOIN buildings b ON b.id=m.building_id "
                           "WHERE m.id=?", (meter_id,))[0]
        return {"meter_id": meter_id, **meter, "date": last["reading_date"], "usage": round(last["daily"], 2),
                "average": last["average"], "percent": last["percent"]}
    return None


def all_alerts(conn):
    alerts = []
    for m in rows(conn, "SELECT id FROM meters WHERE status='Active' ORDER BY id"):
        a = latest_alert(conn, m["id"])
        if a:
            alerts.append(a)
    return alerts


# ----------------------------------------------------------------- Pandas
def readings_df(conn, building_id=None, start=None, end=None):
    sql = ("SELECT r.reading_date, r.consumption, r.days, m.meter_number, b.id AS building_id, b.name AS building, "
           "b.type AS type FROM readings r JOIN meters m ON m.id=r.meter_id JOIN buildings b ON b.id=m.building_id "
           "WHERE r.days>0")
    args = []
    if building_id:
        sql += " AND b.id=?"; args.append(building_id)
    if start:
        sql += " AND r.reading_date>=?"; args.append(start)
    if end:
        sql += " AND r.reading_date<=?"; args.append(end)
    data = rows(conn, sql, args)
    if not data:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame(data)
    df["reading_date"] = pd.to_datetime(df["reading_date"])
    return df


def add_period(df, period):
    """Add a text column 'period' that labels each reading as a day, a week or a month."""
    d = df["reading_date"]
    if period == "weekly":
        monday = d - pd.to_timedelta(d.dt.weekday, unit="D")
        label = "Week of " + monday.dt.strftime("%Y-%m-%d")
    elif period == "monthly":
        label = d.dt.strftime("%Y-%m")
    else:
        label = d.dt.strftime("%Y-%m-%d")
    out = df.copy()
    out["period"] = label
    return out


def grouped_stats(df, keys):
    """Group with Pandas, then calculate each group's statistics with NumPy."""
    result = []
    if df.empty:
        return result
    for key, g in df.groupby(keys, sort=True):
        key = key if isinstance(key, tuple) else (key,)
        s = numpy_stats(g["consumption"].to_numpy())
        result.append({**dict(zip(keys, key)), "total_kwh": s["total"], "average_kwh": s["average"],
                       "max_kwh": s["maximum"], "min_kwh": s["minimum"], "readings": s["count"]})
    return result


def period_summary(df, period):
    """Daily / weekly / monthly consumption per building and overall."""
    if df.empty:
        return {"by_building": [], "overall": []}
    df = add_period(df, period)
    return {"by_building": grouped_stats(df, ["period", "building"]), "overall": grouped_stats(df, ["period"])}


def compare_buildings(df):
    """Compare buildings: totals, averages, extremes and share of the overall consumption."""
    data = grouped_stats(df, ["building", "type"])
    grand = sum(r["total_kwh"] for r in data) or 1
    for r in data:
        r["share_pct"] = round(r["total_kwh"] / grand * 100, 1)
    return data


def trend_table(df):
    """One row per day with a column for each building (for line charts)."""
    if df.empty:
        return []
    pivot = df.assign(day=df["reading_date"].dt.strftime("%Y-%m-%d")).pivot_table(
        index="day", columns="building", values="consumption", aggfunc="sum", fill_value=0)
    pivot["Total"] = pivot.sum(axis=1)
    return pivot.round(2).reset_index().to_dict("records")


def monthly_comparison(df):
    """Rows = months, columns = buildings (for grouped bar charts)."""
    if df.empty:
        return []
    pivot = df.assign(month=df["reading_date"].dt.strftime("%Y-%m")).pivot_table(
        index="month", columns="building", values="consumption", aggfunc="sum", fill_value=0)
    return pivot.round(2).reset_index().to_dict("records")


# ------------------------------------------------------------ sustainability
def sustainability_frame(conn, factor):
    """Monthly consumption, renewable use and carbon estimate for every building."""
    cons = readings_df(conn)
    cols = ["month", "building", "type", "total_kwh", "renewable_kwh", "grid_kwh", "carbon_kg", "avoided_kg", "renewable_pct"]
    if cons.empty:
        return pd.DataFrame(columns=cols)
    cons["month"] = cons["reading_date"].dt.strftime("%Y-%m")
    frame = cons.groupby(["month", "building", "type"], as_index=False)["consumption"].sum().rename(
        columns={"consumption": "total_kwh"})
    ren = rows(conn, "SELECT r.record_date, r.renewable_kwh, b.name AS building FROM renewable_records r "
                     "JOIN buildings b ON b.id=r.building_id")
    if ren:
        rdf = pd.DataFrame(ren)
        rdf["month"] = rdf["record_date"].str[:7]
        rdf = rdf.groupby(["month", "building"], as_index=False)["renewable_kwh"].sum()
        frame = frame.merge(rdf, on=["month", "building"], how="left")
    else:
        frame["renewable_kwh"] = 0.0
    frame["renewable_kwh"] = frame["renewable_kwh"].fillna(0.0)
    frame["grid_kwh"] = frame["total_kwh"] - frame["renewable_kwh"]
    frame["carbon_kg"] = frame["grid_kwh"] * factor          # emissions from grid electricity
    frame["avoided_kg"] = frame["renewable_kwh"] * factor    # emissions avoided by renewables
    frame["renewable_pct"] = np.where(frame["total_kwh"] > 0, frame["renewable_kwh"] / frame["total_kwh"] * 100, 0.0)
    return frame[cols].round(2).sort_values(["month", "building"]).reset_index(drop=True)


def sustainability_totals(frame):
    if frame.empty:
        return dict(total_kwh=0, renewable_kwh=0, grid_kwh=0, carbon_kg=0, avoided_kg=0, renewable_pct=0)
    total = float(np.sum(frame["total_kwh"]))
    ren = float(np.sum(frame["renewable_kwh"]))
    return dict(total_kwh=round(total, 2), renewable_kwh=round(ren, 2), grid_kwh=round(total - ren, 2),
                carbon_kg=round(float(np.sum(frame["carbon_kg"])), 2), avoided_kg=round(float(np.sum(frame["avoided_kg"])), 2),
                renewable_pct=round(ren / total * 100, 1) if total else 0)


def summarise(frame, key):
    """Sum the frame by building or by month and recompute the percentage."""
    if frame.empty:
        return []
    g = frame.groupby(key, as_index=False)[["total_kwh", "renewable_kwh", "grid_kwh", "carbon_kg", "avoided_kg"]].sum()
    g["renewable_pct"] = np.where(g["total_kwh"] > 0, g["renewable_kwh"] / g["total_kwh"] * 100, 0.0)
    return g.round(2).to_dict("records")


def recommendations(conn, frame, alerts, by_building):
    """Simple rule-based energy-saving advice built from the stored data."""
    tips = []
    for a in alerts:
        tips.append({"priority": "High", "title": f"Check {a['building']} for wasted power",
                     "detail": f"Usage on {a['date']} was {a['usage']} kWh, which is {a['percent']}% of its usual {a['average']} kWh. "
                               "Look for equipment left running, faulty air conditioners or heaters."})
    for b in by_building:
        if b["renewable_pct"] < 15:
            tips.append({"priority": "Medium", "title": f"Add rooftop solar at {b['building']}",
                         "detail": f"Only {b['renewable_pct']}% of its electricity comes from renewable sources. "
                                   "A rooftop solar system would cut grid use and emissions."})
    if by_building:
        top = max(by_building, key=lambda r: r["total_kwh"])
        tips.append({"priority": "Medium", "title": f"Audit the biggest consumer: {top['building']}",
                     "detail": f"It used {top['total_kwh']} kWh in total, the highest of all buildings. "
                               "An energy audit usually finds quick savings in lighting and cooling."})
    months = sorted(frame["month"].unique()) if not frame.empty else []
    if len(months) >= 2:
        def per_day(m):
            days = len(rows(conn, "SELECT DISTINCT reading_date FROM readings WHERE days>0 AND substr(reading_date,1,7)=?", (m,)))
            return float(frame.loc[frame["month"] == m, "total_kwh"].sum()) / max(days, 1)
        last, prev = per_day(months[-1]), per_day(months[-2])
        if prev > 0 and last > prev * 1.1:
            tips.append({"priority": "Medium", "title": "Daily consumption is rising",
                         "detail": f"Average daily use in {months[-1]} is {round((last / prev - 1) * 100, 1)}% higher than in {months[-2]}."})
    tips += [
        {"priority": "Low", "title": "Switch to LED lighting", "detail": "LED bulbs use up to 80% less electricity than old bulbs."},
        {"priority": "Low", "title": "Set air conditioners to 24-26 °C", "detail": "Each degree higher saves roughly 6% of cooling energy."},
        {"priority": "Low", "title": "Switch off standby devices", "detail": "Use a power strip to cut idle consumption of TVs, computers and chargers."},
    ]
    return tips
