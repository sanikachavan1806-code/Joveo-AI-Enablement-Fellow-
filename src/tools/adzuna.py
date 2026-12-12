"""Adzuna jobs tool: pagination-friendly, timeouts, exponential backoff, disk cache, replay mode."""
import hashlib
import json
import os
import time
from typing import Optional

import requests
from langchain_core.tools import tool

from src import config

BASE = "https://api.adzuna.com/v1/api/jobs"


class JobsAPIError(RuntimeError):
    """A recoverable problem with the jobs API (bad country, auth, rate limit, timeout...)."""


def normalize_posting(r: dict) -> dict:
    """Map an Adzuna result to our flat posting schema. Tolerates missing fields."""
    predicted = r.get("salary_is_predicted")
    return {
        "id": str(r.get("id", "")),
        "title": (r.get("title") or "").strip(),
        "company": ((r.get("company") or {}).get("display_name") or "").strip(),
        "location": ((r.get("location") or {}).get("display_name") or "").strip(),
        "created": r.get("created"),
        "url": r.get("redirect_url") or "",
        "description": (r.get("description") or "").strip(),   # NOTE: Adzuna returns a truncated snippet
        "category": ((r.get("category") or {}).get("label") or ""),
        "contract_time": r.get("contract_time"),
        "salary_min": r.get("salary_min"),
        "salary_max": r.get("salary_max"),
        # Adzuna sends "0"/"1" (sometimes ints). Anything other than a clear "0" is treated as predicted/unknown.
        "salary_is_predicted": False if str(predicted) == "0" else True,
    }


def _cache_path(params: dict) -> str:
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:24]
    return os.path.join(config.cache_dir(), f"{key}.json")


def _read_cache(path: str, allow_stale: bool) -> Optional[dict]:
    try:
        if not allow_stale and time.time() - os.path.getmtime(path) > config.CACHE_TTL_SECONDS:
            return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _http_get(url: str, params: dict) -> dict:
    """GET with timeout and exponential backoff on 429, 5xx and network errors."""
    last = "unknown error"
    for attempt in range(config.HTTP_MAX_ATTEMPTS):
        try:
            resp = requests.get(url, params=params, timeout=config.HTTP_TIMEOUT)
        except (requests.Timeout, requests.ConnectionError) as exc:
            last = f"{type(exc).__name__}"
        else:
            if resp.status_code == 200:
                try:
                    return resp.json()
                except ValueError:
                    last = "invalid JSON from API"
            elif resp.status_code == 429 or resp.status_code >= 500:
                last = f"HTTP {resp.status_code}"
                retry_after = resp.headers.get("Retry-After", "")
                if retry_after.isdigit() and attempt < config.HTTP_MAX_ATTEMPTS - 1:
                    time.sleep(min(int(retry_after), 10))
                    continue
            elif resp.status_code in (401, 403):
                raise JobsAPIError("Adzuna rejected the credentials (check ADZUNA_APP_ID / ADZUNA_APP_KEY)")
            elif resp.status_code == 404:
                raise JobsAPIError("Adzuna returned 404 (unsupported country or bad request)")
            else:
                raise JobsAPIError(f"Adzuna returned HTTP {resp.status_code}")
        if attempt < config.HTTP_MAX_ATTEMPTS - 1:
            time.sleep(min(2 ** attempt, 8))                    # 1s, 2s, 4s
    raise JobsAPIError(f"Adzuna unavailable after {config.HTTP_MAX_ATTEMPTS} attempts ({last})")


def fetch_page(country: str, title: str, location: str = "", max_days_old: int = config.DEFAULT_MAX_DAYS_OLD,
               page: int = 1) -> dict:
    """Return {"count": <API total matches>, "postings": [...], "from_cache": bool}. Raises JobsAPIError."""
    country = (country or "").lower()
    if country not in config.SUPPORTED_COUNTRIES:
        raise JobsAPIError(f"Country '{country}' is not supported by Adzuna "
                           f"(supported: {', '.join(sorted(config.SUPPORTED_COUNTRIES))})")
    params = {"what": title, "where": location or "", "max_days_old": int(max_days_old),
              "results_per_page": config.RESULTS_PER_PAGE, "content-type": "application/json"}
    cache_key = {"country": country, "page": int(page), **params}
    path = _cache_path(cache_key)

    cached = _read_cache(path, allow_stale=config.jobs_mode() == "replay")
    if cached is not None:
        return {**cached, "from_cache": True}
    if config.jobs_mode() == "replay":
        raise JobsAPIError("Replay mode: no cached response for this query")

    app_id, app_key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        raise JobsAPIError("ADZUNA_APP_ID / ADZUNA_APP_KEY are not set")
    query = {k: v for k, v in params.items() if v != ""}
    data = _http_get(f"{BASE}/{country}/search/{int(page)}", {**query, "app_id": app_id, "app_key": app_key})
    result = {"count": int(data.get("count") or 0),
              "postings": [normalize_posting(r) for r in data.get("results", []) if r.get("id")]}
    os.makedirs(config.cache_dir(), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f)
    return {**result, "from_cache": False}


@tool
def search_jobs(country: str, title: str, location: str = "", max_days_old: int = config.DEFAULT_MAX_DAYS_OLD,
                page: int = 1) -> dict:
    """Search real job postings on Adzuna.

    Args:
        country: lowercase ISO 3166 alpha-2 code Adzuna supports, e.g. 'us', 'gb', 'in', 'ca', 'au'.
        title: job title keywords to search for, e.g. 'data analyst'.
        location: city, state or region text, e.g. 'Bangalore'. Empty string = whole country.
        max_days_old: only postings created within this many days.
        page: 1-based page number; each page returns up to 50 postings.

    Returns a dict with 'count' (total matches reported by the API, NOT the number returned),
    'postings' (this page) and 'from_cache'. On failure returns {'error': ...} instead of raising.
    """
    try:
        return fetch_page(country, title, location, max_days_old, page)
    except JobsAPIError as exc:
        return {"error": str(exc), "count": 0, "postings": [], "from_cache": False}
