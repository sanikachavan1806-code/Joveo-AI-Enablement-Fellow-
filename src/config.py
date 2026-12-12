"""Central constants. Thresholds live here so they are easy to explain and tune."""
import os

from dotenv import load_dotenv

load_dotenv(override=True)   # the project .env wins over stale keys exported in the shell

# --- Search / loop limits -------------------------------------------------
TARGET_POSTINGS = 250        # try to fetch up to this many postings (shows batching)
MIN_RELEVANT = 30            # "enough postings" = at least this many relevant, after dedupe
MIN_BRIEF_POSTINGS = 3       # fewer relevant postings than this -> 'insufficient data' brief
MAX_RETRIES = 2              # broaden-and-refetch at most twice
MAX_TOOL_CALLS = 30          # hard cap on search_jobs calls per run (quota + cost guard)
MAX_CALLS_PER_FETCH = 14     # cap per fetch round (Himalayas pages hold only 20 postings)
RESULTS_PER_PAGE = 50        # Adzuna page size
HIMALAYAS_PAGE_SIZE = 20     # Himalayas search page size (fixed by the API)
SKILL_TEXT_CHARS = 1200      # characters of each posting shown to the skill-extraction LLM
BATCH_SIZE = 50              # postings per LLM batch for the relevance filter
SKILL_BATCH_SIZE = 25        # postings per parallel skill-extraction batch (more output per posting)
EVIDENCE_CAP = 25            # max posting ids listed per insight (posting_count is always the full count)
RECENCY_DAYS = 14            # an ad is 'fresh' if posted within this many days
DEFAULT_MAX_DAYS_OLD = 30

# --- Confidence rules (code decides, never the LLM) -----------------------
HIGH_MIN_POSTINGS = 30
MEDIUM_MIN_POSTINGS = 10
MIN_SALARIES = 5             # fewer usable salaries than this -> no salary band
HIGH_MAX_SPREAD = 0.40       # High salary confidence needs (P75-P25)/median <= 40%

# --- Hiring outlook scoring (demand-based, documented in README) ----------
VOLUME_STRONG = 150          # relevant postings -> +2 points
VOLUME_MODERATE = 50         # relevant postings -> +1 point
MANY_EMPLOYERS = 20          # distinct employers -> +1 point
FRESH_SHARE = 0.50           # share of ads <= 14 days old -> +1 point
HARD_SCORE = 3               # score >= 3 -> Hard to fill
FAVOURABLE_MAX = 0           # score <= 0 -> Favourable; anything in between -> Competitive

# --- Job data sources ------------------------------------------------------
# Currency of each country, used as the single reporting currency for salary statistics.
COUNTRY_CURRENCY = {
    "at": "EUR", "au": "AUD", "be": "EUR", "br": "BRL", "ca": "CAD", "ch": "CHF", "de": "EUR", "es": "EUR",
    "fr": "EUR", "gb": "GBP", "in": "INR", "it": "EUR", "mx": "MXN", "nl": "EUR", "nz": "NZD", "pl": "PLN",
    "sg": "SGD", "us": "USD", "za": "ZAR", "ie": "EUR", "pt": "EUR", "se": "SEK", "no": "NOK", "dk": "DKK",
    "fi": "EUR", "ae": "AED", "jp": "JPY", "kr": "KRW", "cn": "CNY", "hk": "HKD", "ph": "PHP", "id": "IDR",
    "my": "MYR", "th": "THB", "vn": "VND", "ng": "NGN", "ke": "KES", "eg": "EGP", "tr": "TRY", "ar": "ARS",
    "cl": "CLP", "co": "COP", "pe": "PEN", "ua": "UAH", "ro": "RON", "cz": "CZK", "il": "ILS", "pk": "PKR",
    "bd": "BDT", "lk": "LKR",
}
ADZUNA_COUNTRIES = {"at", "au", "be", "br", "ca", "ch", "de", "es", "fr", "gb", "in", "it", "mx", "nl", "nz",
                    "pl", "sg", "us", "za"}
SUPPORTED_COUNTRIES = {c: COUNTRY_CURRENCY[c] for c in ADZUNA_COUNTRIES}     # kept for the Adzuna source
SOURCES = {
    "himalayas": {
        "name": "Himalayas", "full_text": True,
        "attribution": "Job data from Himalayas (https://himalayas.app). Links open the original postings on Himalayas.",
        "scope": "Remote jobs by country eligibility; no city-level filter",
    },
    "adzuna": {
        "name": "Adzuna", "full_text": False,
        "attribution": "Job data provided by Adzuna (https://www.adzuna.com).",
        "scope": "Local and remote jobs in 19 countries",
    },
}
HTTP_TIMEOUT = (5, 20)       # connect, read seconds
HTTP_MAX_ATTEMPTS = 4        # exponential backoff on 429 / 5xx / timeouts
CACHE_TTL_SECONDS = 24 * 3600



def jobs_source() -> str:
    src = os.getenv("JOBS_SOURCE", "himalayas").lower()
    return src if src in SOURCES else "himalayas"


def source_info() -> dict:
    return SOURCES[jobs_source()]


def country_supported(country: str) -> bool:
    """Himalayas accepts any ISO alpha-2 code (the API rejects unknown ones); Adzuna has a fixed list."""
    c = (country or "").lower()
    return c in ADZUNA_COUNTRIES if jobs_source() == "adzuna" else (len(c) == 2 and c.isalpha())


def currency_for(country: str) -> str | None:
    return COUNTRY_CURRENCY.get((country or "").lower())


def jobs_mode() -> str:
    return os.getenv("JOBS_MODE", "live").lower()


def cache_dir() -> str:
    return os.path.join(os.getenv("CACHE_DIR", ".cache/jobs"), jobs_source())


def default_country() -> str:
    return os.getenv("DEFAULT_COUNTRY", "us").lower()
