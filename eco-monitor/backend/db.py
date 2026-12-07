"""SQLite database: schema + fictional demonstration data."""
import os
import sqlite3
from datetime import date, timedelta

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def db_path():
    return os.environ.get("ECO_DB", os.path.join(HERE, "ecomonitor.db"))


def get_conn():
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def rows(conn, sql, args=()):
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def one(conn, sql, args=()):
    r = conn.execute(sql, args).fetchone()
    return dict(r) if r else None


SCHEMA = """
CREATE TABLE IF NOT EXISTS consumers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    consumer_id TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    address TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS buildings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    type TEXT NOT NULL CHECK (type IN ('Residential','Commercial')),
    address TEXT NOT NULL,
    consumer_id INTEGER NOT NULL REFERENCES consumers(id)
);
CREATE TABLE IF NOT EXISTS meters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meter_number TEXT NOT NULL UNIQUE,
    building_id INTEGER NOT NULL REFERENCES buildings(id),
    installed_on TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Inactive'))
);
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meter_id INTEGER NOT NULL REFERENCES meters(id),
    reading_date TEXT NOT NULL,
    reading_value REAL NOT NULL CHECK (reading_value >= 0),
    consumption REAL NOT NULL CHECK (consumption >= 0),
    days INTEGER NOT NULL CHECK (days >= 0),
    UNIQUE (meter_id, reading_date)
);
CREATE TABLE IF NOT EXISTS bills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id TEXT NOT NULL UNIQUE,
    meter_id INTEGER NOT NULL REFERENCES meters(id),
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    units REAL NOT NULL,
    rate REAL NOT NULL,
    amount REAL NOT NULL,
    reading_days INTEGER NOT NULL,
    generated_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS renewable_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    building_id INTEGER NOT NULL REFERENCES buildings(id),
    record_date TEXT NOT NULL,
    renewable_kwh REAL NOT NULL CHECK (renewable_kwh >= 0),
    UNIQUE (building_id, record_date)
);
CREATE TABLE IF NOT EXISTS environment_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL UNIQUE,
    total_kwh REAL NOT NULL,
    renewable_kwh REAL NOT NULL,
    grid_kwh REAL NOT NULL,
    carbon_kg REAL NOT NULL,
    avoided_kg REAL NOT NULL,
    renewable_pct REAL NOT NULL,
    emission_factor REAL NOT NULL,
    recorded_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS public_info (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    url TEXT NOT NULL,
    retrieved_on TEXT NOT NULL,
    page_title TEXT,
    items_json TEXT NOT NULL
);
"""

DEFAULT_SETTINGS = {"tariff_residential": "6", "tariff_commercial": "9", "emission_factor": "0.82"}


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    for key, value in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings VALUES (?, ?)", (key, value))
    conn.commit()
    if conn.execute("SELECT COUNT(*) FROM consumers").fetchone()[0] == 0:
        seed(conn)
    conn.close()


# ---------------------------------------------------------------- demo data
CONSUMERS = [
    ("CON-001", "Anita Sharma", "9845012301", "12 Lake View Road, Bengaluru"),
    ("CON-002", "Rahul Verma", "9845012302", "45 Park Street, Bengaluru"),
    ("CON-003", "Meera Nair", "9845012303", "Tech Park Avenue, Bengaluru"),
    ("CON-004", "Karthik Reddy", "9845012304", "88 Market Road, Bengaluru"),
    ("CON-005", "Sunita Rao", "9845012305", "7 Garden Layout, Bengaluru"),
]
# name, type, address, owner index, average kWh per day
BUILDINGS = [
    ("Green Residency Apartments", "Residential", "12 Lake View Road, Bengaluru", 0, 11),
    ("Lotus Villa", "Residential", "45 Park Street, Bengaluru", 1, 9),
    ("TechPark Office Block", "Commercial", "Tech Park Avenue, Bengaluru", 2, 62),
    ("City Mart Store", "Commercial", "88 Market Road, Bengaluru", 3, 48),
    ("Sunrise Apartments B", "Residential", "7 Garden Layout, Bengaluru", 4, 14),
]
SOLAR_SHARE = [0.22, 0.30, 0.12, 0.05, 0.28]   # fraction of each day's usage met by rooftop solar
DEMO_DAYS = 65


def seed(conn):
    from services import save_history, create_bill  # imported here to avoid a circular import

    rng = np.random.RandomState(10)  # fixed seed so the demo data is repeatable
    today = date.today()
    for c in CONSUMERS:
        conn.execute("INSERT INTO consumers (consumer_id, name, phone, address) VALUES (?,?,?,?)", c)
    for i, b in enumerate(BUILDINGS, start=1):
        conn.execute("INSERT INTO buildings (name, type, address, consumer_id) VALUES (?,?,?,?)", b[:3] + (b[3] + 1,))
        conn.execute(
            "INSERT INTO meters (meter_number, building_id, installed_on, status) VALUES (?,?,?,'Active')",
            (f"MTR-{10000 + i}", i, (today - timedelta(days=500 + i * 20)).isoformat()),
        )

    start = today - timedelta(days=DEMO_DAYS - 1)
    for i, b in enumerate(BUILDINGS, start=1):
        meter_id, commercial, base = i, b[1] == "Commercial", b[4]
        value = float(rng.randint(1500, 9000))
        conn.execute("INSERT INTO readings (meter_id, reading_date, reading_value, consumption, days) VALUES (?,?,?,0,0)",
                     (meter_id, start.isoformat(), value))
        for d in range(1, DEMO_DAYS):
            day = start + timedelta(days=d)
            weekend = day.weekday() >= 5
            factor = (0.7 if weekend else 1.0) if commercial else (1.15 if weekend else 1.0)
            use = round(float(base * factor * rng.normal(1, 0.07)), 2)
            if d == DEMO_DAYS - 1 and i in (3, 5):           # today's spike -> live alerts
                use = round(base * (2.1 if i == 3 else 1.8), 2)
            if d == DEMO_DAYS - 12 and i == 1:               # an older spike, visible in history
                use = round(base * 1.9, 2)
            value = round(value + use, 2)
            conn.execute("INSERT INTO readings (meter_id, reading_date, reading_value, consumption, days) VALUES (?,?,?,?,1)",
                         (meter_id, day.isoformat(), value, use))
            solar = round(min(use, use * SOLAR_SHARE[i - 1] * rng.normal(1, 0.1)), 2)
            conn.execute("INSERT INTO renewable_records (building_id, record_date, renewable_kwh) VALUES (?,?,?)",
                         (i, day.isoformat(), max(solar, 0)))
    conn.commit()

    # Billing history for last calendar month (when the demo data covers it fully)
    period_end = today.replace(day=1) - timedelta(days=1)
    period_start = period_end.replace(day=1)
    if period_start > start:
        for m in range(1, 6):
            create_bill(conn, m, period_start.isoformat(), period_end.isoformat())
        save_history(conn, period_start.strftime("%Y-%m"))
    conn.commit()
