"""Input validation using Python regular expressions (re module).

Every value that enters the database passes through one of these checks.
"""
import re
from datetime import date, datetime


class ApiError(Exception):
    """An error that is shown to the user as a readable message."""

    def __init__(self, message, status=400, field=None):
        super().__init__(message)
        self.message, self.status, self.field = message, status, field


# One compiled pattern per kind of value (matched with fullmatch = whole value must fit)
PATTERNS = {
    "consumer_id": re.compile(r"CON-\d{3}"),
    "meter_number": re.compile(r"MTR-\d{5}"),
    "billing_id": re.compile(r"BILL-20\d{2}(0[1-9]|1[0-2])-\d{3}"),
    "date": re.compile(r"\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])"),
    "month": re.compile(r"\d{4}-(0[1-9]|1[0-2])"),
    "amount": re.compile(r"\d{1,8}(\.\d{1,2})?"),        # money / tariff: up to 2 decimals
    "reading": re.compile(r"\d{1,9}(\.\d{1,2})?"),       # meter reading in kWh
    "factor": re.compile(r"\d(\.\d{1,3})?"),             # emission factor, e.g. 0.82
    "phone": re.compile(r"[6-9]\d{9}"),
    "person_name": re.compile(r"[A-Za-z][A-Za-z .'-]{1,59}"),
    "building_name": re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,'&()-]{2,59}"),
}

FORMATS = {
    "consumer_id": "CON-001 (CON- followed by 3 digits)",
    "meter_number": "MTR-10001 (MTR- followed by 5 digits)",
    "billing_id": "BILL-202611-001 (BILL-YYYYMM-NNN)",
    "date": "YYYY-MM-DD, for example 2026-11-30",
    "month": "YYYY-MM, for example 2026-11",
    "amount": "a positive number with at most 2 decimals, for example 1250.50",
    "reading": "a number with at most 2 decimals, for example 4521.75",
    "factor": "a number with at most 3 decimals, for example 0.820",
    "phone": "a 10-digit Indian mobile number starting with 6-9",
    "person_name": "2-60 letters (spaces, . ' - allowed)",
    "building_name": "3-60 characters (letters, digits, spaces and . , ' & ( ) -)",
}


def matches(kind, value):
    """True when value fits the pattern for this kind."""
    return bool(PATTERNS[kind].fullmatch(str(value).strip()))


def require(kind, value, label, field=None):
    """Return the cleaned text, or raise a readable error if the format is wrong."""
    text = "" if value is None or isinstance(value, bool) else str(value).strip()
    if not text:
        raise ApiError(f"{label} is required.", field=field)
    if not PATTERNS[kind].fullmatch(text):
        raise ApiError(f"{label} is invalid. Expected {FORMATS[kind]}.", field=field)
    return text


def parse_date(value, label="Date", field="date"):
    """Check the YYYY-MM-DD format with a regex, then make sure it is a real calendar date."""
    text = require("date", value, label, field)
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ApiError(f"{label} {text} is not a real calendar date.", field=field)


def parse_number(value, label, field=None, kind="amount", allow_zero=True):
    """Regex-check a numeric value, reject negatives, and return it as a float."""
    text = "" if value is None or isinstance(value, bool) else str(value).strip()
    if not text:
        raise ApiError(f"{label} is required.", field=field)
    if text.startswith("-"):
        raise ApiError(f"{label} cannot be negative.", field=field)
    if not PATTERNS[kind].fullmatch(text):
        raise ApiError(f"{label} is invalid. Expected {FORMATS[kind]}.", field=field)
    number = float(text)
    if not allow_zero and number <= 0:
        raise ApiError(f"{label} must be greater than zero.", field=field)
    return number


def parse_month(value, label="Month", field="month"):
    return require("month", value, label, field)


def text_length(value, label, low, high, field=None):
    text = "" if value is None else str(value).strip()
    if not (low <= len(text) <= high):
        raise ApiError(f"{label} must be {low}-{high} characters long.", field=field)
    return text


def today():
    return date.today()
