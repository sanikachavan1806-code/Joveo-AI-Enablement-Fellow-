"""Himalayas source (default): free public JSON API, no key required.

https://himalayas.app/api  (search endpoint: q, country, exclude_worldwide, sort, page; 20 jobs per page)
Gives full posting text and salary with explicit currency and period. It lists REMOTE jobs and filters by the
countries a candidate may work from, so there is no city-level filter.
"""
import html
import os
import re
from datetime import datetime, timedelta, timezone

from src import config
from src.tools.http import JobsAPIError, cache_path, get_json, read_cache, write_cache

URL = "https://himalayas.app/jobs/api/search"
SOURCE = "Himalayas"
MANY_COUNTRIES = 8


def html_to_text(s: str) -> str:
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", s or "")
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def normalize_posting(r: dict) -> dict:
    guid = r.get("guid") or r.get("applicationLink") or ""
    restr = r.get("locationRestrictions") or []
    if not isinstance(restr, list):
        restr = [str(restr)]
    pub = r.get("pubDate")
    created = datetime.fromtimestamp(int(pub), tz=timezone.utc).isoformat() if isinstance(pub, (int, float)) or str(pub).isdigit() else None
    return {
        "id": guid.split("?")[0].split("/companies/")[-1].rstrip("/") or guid,   # company/jobs/slug: unique across companies
        "title": (r.get("title") or "").strip(),
        "company": (r.get("companyName") or "").strip(),
        "location": ("Worldwide / many countries" if len(restr) > MANY_COUNTRIES else ", ".join(restr)) or "Remote",
        "created": created,
        "url": r.get("applicationLink") or guid,
        "description": html_to_text(r.get("description") or r.get("excerpt") or ""),
        "category": ", ".join(r.get("parentCategories") or []) if isinstance(r.get("parentCategories"), list) else "",
        "contract_time": r.get("employmentType"),
        "seniority": ", ".join(r.get("seniority") or []) if isinstance(r.get("seniority"), list) else "",
        "salary_min": _num(r.get("minSalary")),
        "salary_max": _num(r.get("maxSalary")),
        "salary_currency": r.get("currency"),
        "salary_period": (r.get("salaryPeriod") or "").lower() or None,
        "salary_is_predicted": False,       # Himalayas only shows salaries stated by the employer
    }


def fetch_page(country: str, title: str, location: str = "", max_days_old: int = config.DEFAULT_MAX_DAYS_OLD,
               page: int = 1) -> dict:
    """Return {"count", "postings" (within max_days_old), "has_more", "from_cache"}.

    `location` is only used to decide scope: a non-empty location means 'jobs restricted to this country'
    (exclude_worldwide), an empty location (whole-country retry) also includes jobs open worldwide.
    """
    country = (country or "").lower()
    if not config.country_supported(country):
        raise JobsAPIError(f"'{country}' is not a valid ISO alpha-2 country code")
    params = {"q": title, "country": country.upper(), "sort": "recent", "ai_training": "hide", "page": int(page)}
    if location:
        params["exclude_worldwide"] = "true"
    key = {**params, "src": "himalayas"}
    path = cache_path(key)

    cached = read_cache(path, allow_stale=config.jobs_mode() == "replay")
    if cached is None:
        if config.jobs_mode() == "replay":
            raise JobsAPIError("Replay mode: no cached response for this query")
        headers = {"Authorization": f"Bearer {os.environ['HIMALAYAS_API_KEY']}"} if os.getenv("HIMALAYAS_API_KEY") else {}
        data = get_json(URL, params, SOURCE, headers)
        raw = data.get("jobs") or []
        cached = {"count": int(data.get("totalCount") or 0), "raw_count": len(raw),
                  "postings": [normalize_posting(r) for r in raw if r.get("guid") or r.get("applicationLink")]}
        write_cache(path, cached)
        from_cache = False
    else:
        from_cache = True

    cutoff = datetime.now(timezone.utc) - timedelta(days=int(max_days_old))
    fresh = [p for p in cached["postings"] if p["created"] and datetime.fromisoformat(p["created"]) >= cutoff]
    # results are newest-first: once a whole page is older than the window, later pages are older still
    has_more = cached.get("raw_count", 0) >= config.HIMALAYAS_PAGE_SIZE and bool(fresh)
    return {"count": cached["count"], "postings": fresh, "has_more": has_more, "from_cache": from_cache}
