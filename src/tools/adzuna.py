"""Adzuna source (optional, needs ADZUNA_APP_ID / ADZUNA_APP_KEY). Local jobs in 19 countries; description is a snippet."""
import os

import requests  # noqa: F401  (tests patch requests.get / time.sleep through this module)
import time  # noqa: F401

from src import config
from src.tools.http import JobsAPIError, cache_path, get_json, read_cache, write_cache

BASE = "https://api.adzuna.com/v1/api/jobs"
SOURCE = "Adzuna"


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
        "salary_currency": None,          # Adzuna does not say; the country's currency is assumed
        "salary_period": None,            # unknown: annual vs hourly is inferred by magnitude
        # Adzuna sends "0"/"1" (sometimes ints). Anything other than a clear "0" is treated as predicted/unknown.
        "salary_is_predicted": False if str(predicted) == "0" else True,
    }


def fetch_page(country: str, title: str, location: str = "", max_days_old: int = config.DEFAULT_MAX_DAYS_OLD,
               page: int = 1) -> dict:
    """Return {"count": <API total matches>, "postings": [...], "has_more": bool, "from_cache": bool}."""
    country = (country or "").lower()
    if country not in config.ADZUNA_COUNTRIES:
        raise JobsAPIError(f"Country '{country}' is not supported by Adzuna "
                           f"(supported: {', '.join(sorted(config.ADZUNA_COUNTRIES))})")
    params = {"what": title, "where": location or "", "max_days_old": int(max_days_old),
              "results_per_page": config.RESULTS_PER_PAGE, "content-type": "application/json"}
    path = cache_path({"country": country, "page": int(page), **params})

    cached = read_cache(path, allow_stale=config.jobs_mode() == "replay")
    if cached is not None:
        return {**cached, "from_cache": True}
    if config.jobs_mode() == "replay":
        raise JobsAPIError("Replay mode: no cached response for this query")

    app_id, app_key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        raise JobsAPIError("ADZUNA_APP_ID / ADZUNA_APP_KEY are not set")
    query = {k: v for k, v in params.items() if v != ""}
    data = get_json(f"{BASE}/{country}/search/{int(page)}", {**query, "app_id": app_id, "app_key": app_key}, SOURCE)
    postings = [normalize_posting(r) for r in data.get("results", []) if r.get("id")]
    result = {"count": int(data.get("count") or 0), "postings": postings,
              "has_more": len(data.get("results", [])) >= config.RESULTS_PER_PAGE}
    write_cache(path, result)
    return {**result, "from_cache": False}
