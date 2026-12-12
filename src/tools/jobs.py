"""The `search_jobs` LangChain tool bound to the model. Dispatches to the configured source (JOBS_SOURCE)."""
from langchain_core.tools import tool

from src import config
from src.tools import adzuna, himalayas
from src.tools.http import JobsAPIError

SOURCES = {"himalayas": himalayas, "adzuna": adzuna}


def fetch_page(country: str, title: str, location: str = "", max_days_old: int = config.DEFAULT_MAX_DAYS_OLD,
               page: int = 1) -> dict:
    return SOURCES[config.jobs_source()].fetch_page(country, title, location, max_days_old, page)


@tool
def search_jobs(country: str, title: str, location: str = "", max_days_old: int = config.DEFAULT_MAX_DAYS_OLD,
                page: int = 1) -> dict:
    """Search real, current job postings.

    Args:
        country: lowercase ISO 3166 alpha-2 country code, e.g. 'us', 'gb', 'in', 'de', 'ca', 'au'.
        title: job title keywords to search for, e.g. 'data analyst'.
        location: city/state/region text from the plan (an empty string means the whole country).
        max_days_old: only postings created within this many days.
        page: 1-based page number; keep requesting the next page while has_more is true.

    Returns a dict with 'count' (total matches the API reports, NOT the number returned), 'postings'
    (this page), 'has_more' and 'from_cache'. On failure returns {'error': ...} instead of raising.
    """
    try:
        return fetch_page(country, title, location, max_days_old, page)
    except JobsAPIError as exc:
        return {"error": str(exc), "count": 0, "postings": [], "has_more": False, "from_cache": False}
