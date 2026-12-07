"""Fetch public information from permitted official websites (Requests + BeautifulSoup).

Only the three sites below can be fetched. robots.txt is checked first, a timeout is used,
and every failure is turned into a readable message.
"""
import json
from datetime import date
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from db import one

SOURCES = {
    "BESCOM": {"name": "BESCOM (Bangalore Electricity Supply Company)", "url": "https://bescom.karnataka.gov.in/",
               "topic": "Electricity tariff information"},
    "MNRE": {"name": "MNRE (Ministry of New and Renewable Energy)", "url": "https://mnre.gov.in/",
             "topic": "Renewable energy information"},
    "CEA": {"name": "CEA (Central Electricity Authority)", "url": "https://cea.nic.in/",
            "topic": "Power sector statistics and reports"},
}
KEYWORDS = ("tariff", "renewable", "solar", "rooftop", "wind", "energy", "electricity", "power", "emission", "generation")
HEADERS = {"User-Agent": "EcoWattMonitor/1.0 (academic use; polite single request)"}
TIMEOUT = 10


def allowed_by_robots(url):
    """True unless the site's robots.txt forbids fetching this page."""
    parts = urlparse(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        r = requests.get(robots_url, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException:
        return True        # the main request will report the real network problem
    if r.status_code != 200:
        return True
    parser = robotparser.RobotFileParser()
    parser.parse(r.text.splitlines())
    return parser.can_fetch(HEADERS["User-Agent"], url)


def parse_page(html, base_url, limit=8):
    """Pick the page title, description and links whose text mentions tariff / renewable topics."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    meta = soup.find("meta", attrs={"name": "description"})
    description = meta["content"].strip() if meta and meta.get("content") else ""
    items, seen = [], set()
    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text(" ", strip=True).split())
        href = a["href"].strip()
        if href.lower().startswith(("javascript:", "mailto:", "#")) or not (8 <= len(text) <= 160):
            continue
        if not any(k in text.lower() for k in KEYWORDS):
            continue
        link = urljoin(base_url, href)
        if link in seen or text.lower() in seen:
            continue
        seen.update({link, text.lower()})
        items.append({"text": text, "link": link})
        if len(items) >= limit:
            break
    return {"page_title": title, "description": description, "items": items}


def fetch_source(key):
    """Download one source page. Returns a dict with either data or a readable error."""
    src = SOURCES[key]
    result = {"source": key, "name": src["name"], "topic": src["topic"], "url": src["url"],
              "retrieved_on": date.today().isoformat(), "page_title": "", "description": "", "items": [], "error": None}
    try:
        if not allowed_by_robots(src["url"]):
            result["error"] = "The website's robots.txt does not allow automated access, so nothing was fetched."
            return result
        response = requests.get(src["url"], headers=HEADERS, timeout=TIMEOUT)
        response.raise_for_status()
        result.update(parse_page(response.text, src["url"]))
        if not result["items"]:
            result["error"] = "The page was downloaded, but no tariff or renewable-energy links were found on it."
    except requests.exceptions.Timeout:
        result["error"] = f"The website did not respond within {TIMEOUT} seconds. Try again later."
    except requests.exceptions.SSLError:
        result["error"] = "A secure (SSL) connection to the website could not be established."
    except requests.exceptions.ConnectionError:
        result["error"] = "Could not connect to the website. Check your internet connection."
    except requests.exceptions.HTTPError as e:
        result["error"] = f"The website returned an error (HTTP {e.response.status_code})."
    except requests.exceptions.RequestException as e:
        result["error"] = f"The request failed: {e}"
    return result


def save_result(conn, result):
    conn.execute("INSERT INTO public_info (source, url, retrieved_on, page_title, items_json) VALUES (?,?,?,?,?)",
                 (result["source"], result["url"], result["retrieved_on"], result["page_title"],
                  json.dumps({"description": result["description"], "items": result["items"]})))
    conn.commit()


def last_saved(conn, key):
    """Most recent successful extraction stored in the database, or None."""
    r = one(conn, "SELECT * FROM public_info WHERE source=? ORDER BY id DESC LIMIT 1", (key,))
    if not r:
        return None
    stored = json.loads(r["items_json"])
    src = SOURCES[key]
    return {"source": key, "name": src["name"], "topic": src["topic"], "url": r["url"], "retrieved_on": r["retrieved_on"],
            "page_title": r["page_title"], "description": stored["description"], "items": stored["items"], "error": None}
