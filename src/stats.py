"""Pure-Python maths. Every count, percentile and confidence tag in the brief comes from here.

The LLM never calculates anything. These functions have no side effects and are unit-tested.
"""
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Optional

from src import config

# ------------------------------------------------------------------ dedupe
def _norm(s: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def posting_key(p: dict) -> str:
    """Secondary dedupe key: same company + title + location = same job re-posted."""
    return "|".join(_norm(p.get(k)) for k in ("company", "title", "location"))


def dedupe(postings: list[dict]) -> tuple[list[dict], dict]:
    """Dedupe by posting id first, then by company+title+location. Keeps first occurrence."""
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    kept: list[dict] = []
    removed = {"by_id": 0, "by_key": 0}
    for p in postings:
        pid = str(p.get("id", ""))
        if pid in seen_ids:
            removed["by_id"] += 1
            continue
        seen_ids.add(pid)
        key = posting_key(p)
        if key.strip("|") and key in seen_keys:
            removed["by_key"] += 1
            continue
        seen_keys.add(key)
        kept.append(p)
    return kept, removed


# ------------------------------------------------------------------ percentiles
def percentile(values: list[float], q: float) -> float:
    """Linear-interpolated percentile, q in [0, 100]."""
    if not values:
        raise ValueError("percentile of empty list")
    s = sorted(values)
    if len(s) == 1:
        return float(s[0])
    pos = (len(s) - 1) * q / 100
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return float(s[lo] + (s[hi] - s[lo]) * (pos - lo))


# ------------------------------------------------------------------ salary
# Approximate USD value of one unit of local currency. Used ONLY to judge plausibility and to detect hourly-looking
# amounts when a source gives no period. Salaries are never converted between currencies: postings quoted in a
# currency other than the reporting one are excluded and counted, because fixed rates would invent precision.
USD_RATE = {
    "USD": 1.0, "GBP": 1.27, "EUR": 1.08, "INR": 0.012, "AUD": 0.66, "CAD": 0.74, "CHF": 1.1, "BRL": 0.2,
    "MXN": 0.055, "NZD": 0.6, "PLN": 0.25, "SGD": 0.74, "ZAR": 0.054, "SEK": 0.095, "NOK": 0.093, "DKK": 0.145,
    "AED": 0.272, "JPY": 0.0067, "KRW": 0.00073, "CNY": 0.138, "HKD": 0.128, "PHP": 0.0175, "IDR": 0.000063,
    "MYR": 0.22, "THB": 0.028, "VND": 0.00004, "NGN": 0.00065, "KES": 0.0077, "EGP": 0.02, "TRY": 0.03,
    "ARS": 0.001, "CLP": 0.00105, "COP": 0.00024, "PEN": 0.27, "UAH": 0.024, "RON": 0.22, "CZK": 0.043,
    "ILS": 0.27, "PKR": 0.0036, "BDT": 0.0083, "LKR": 0.0033,
}
HOURLY_BELOW_USD = 150          # with no stated period, an amount below this (USD-equivalent) is read as hourly
HOURS_PER_YEAR = 2080
PERIOD_TO_ANNUAL = {"hourly": HOURS_PER_YEAR, "hour": HOURS_PER_YEAR, "daily": 260, "day": 260, "weekly": 52,
                    "week": 52, "biweekly": 26, "monthly": 12, "month": 12, "annual": 1, "yearly": 1, "year": 1}
PLAUSIBLE_ANNUAL_USD = (2_000, 1_000_000)


def disclosed_salary(p: dict) -> Optional[float]:
    """Employer-stated salary midpoint, or None. Predicted salaries (flag != stated) are ignored."""
    if p.get("salary_is_predicted") is not False:     # True or missing -> do not trust
        return None
    vals = [float(v) for v in (p.get("salary_min"), p.get("salary_max")) if v not in (None, "", 0, 0.0)]
    if not vals:
        return None
    return sum(vals) / len(vals)


def to_annual(value: float, currency: str, period: Optional[str] = None) -> tuple[Optional[float], bool]:
    """Return (annual amount in the same currency, or None if implausible; was_period_converted).

    A stated period (hourly/monthly/...) is used when present; otherwise hourly is inferred from the magnitude.
    """
    rate = USD_RATE.get(currency)
    if rate is None:
        return None, False                              # unknown currency: cannot judge it, drop it
    mult = PERIOD_TO_ANNUAL.get((period or "").lower())
    if mult is None:                                    # period unknown -> infer from magnitude
        mult = HOURS_PER_YEAR if value * rate < HOURLY_BELOW_USD else 1
    annual = value * mult
    lo, hi = PLAUSIBLE_ANNUAL_USD
    if not (lo <= annual * rate <= hi):
        return None, mult != 1
    return annual, mult != 1


def salary_stats(postings: list[dict], currency: str) -> dict:
    """Median and middle 50% of employer-stated annual salaries in ONE currency, plus transparency counters."""
    n = len(postings)
    disclosed = predicted = period_converted = other_currency = implausible = 0
    items: list[tuple[str, float]] = []
    for p in postings:
        has_amount = any(p.get(k) not in (None, "", 0, 0.0) for k in ("salary_min", "salary_max"))
        if has_amount and p.get("salary_is_predicted") is not False:
            predicted += 1
            continue
        mid = disclosed_salary(p)
        if mid is None:
            continue
        disclosed += 1
        cur = (p.get("salary_currency") or currency).upper()
        if cur != currency:                              # never mix currencies in one band
            other_currency += 1
            continue
        annual, per_conv = to_annual(mid, cur, p.get("salary_period"))
        if annual is None:
            implausible += 1
            continue
        period_converted += per_conv
        items.append((str(p["id"]), annual))

    outliers = 0
    if len(items) >= 8:                                  # IQR fences, only with enough data
        vals = [v for _, v in items]
        q1, q3 = percentile(vals, 25), percentile(vals, 75)
        iqr = q3 - q1
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        kept = [(i, v) for i, v in items if lo <= v <= hi]
        outliers = len(items) - len(kept)
        items = kept

    out = {
        "currency": currency, "period": "annual", "postings": n,
        "disclosed": disclosed, "predicted_ignored": predicted,
        "implausible_removed": implausible, "outliers_removed": outliers,
        "hourly_converted": period_converted, "other_currency_excluded": other_currency, "used": len(items),
        "disclosure_rate": round(disclosed / n, 4) if n else 0.0,
        "used_ids": [i for i, _ in items], "band": None, "reason": "",
    }
    if len(items) < config.MIN_SALARIES:
        extra = f", {other_currency} more were quoted in other currencies and excluded" if other_currency else ""
        out["reason"] = (f"only {len(items)} usable employer-stated {currency} salaries{extra} "
                         f"(minimum {config.MIN_SALARIES}); no salary band is given")
        return out
    vals = [v for _, v in items]
    med = percentile(vals, 50)
    p25, p75 = percentile(vals, 25), percentile(vals, 75)
    out["band"] = {"p25": round(p25), "median": round(med), "p75": round(p75),
                   "spread_ratio": round((p75 - p25) / med, 3) if med else None}
    return out


# ------------------------------------------------------------------ skills
# canonical name -> lowercase spelling variants. Counting merges all variants into the canonical name.
SKILL_ALIASES: dict[str, list[str]] = {
    "PostgreSQL": ["postgres", "postgresql", "postgre sql", "psql"],
    "SQL": ["sql", "t-sql", "tsql", "pl/sql", "plsql"],
    "MySQL": ["mysql"],
    "MongoDB": ["mongodb", "mongo db", "mongo"],
    "Python": ["python", "python3", "python 3"],
    "R": ["r programming", "r language", "rstudio", "r studio"],
    "Java": ["java"],
    "JavaScript": ["javascript", "java script", "js", "ecmascript"],
    "TypeScript": ["typescript", "type script"],
    "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp", "c sharp"],
    "Go": ["golang", "go lang"],
    "React": ["react", "reactjs", "react.js"],
    "Node.js": ["node.js", "nodejs", "node js"],
    "Angular": ["angular", "angularjs"],
    "Excel": ["excel", "ms excel", "microsoft excel", "advanced excel"],
    "Power BI": ["power bi", "powerbi", "power-bi"],
    "Tableau": ["tableau"],
    "Looker": ["looker", "looker studio"],
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure", "microsoft azure"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Docker": ["docker"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Git": ["git", "github", "gitlab"],
    "Spark": ["spark", "apache spark", "pyspark"],
    "Hadoop": ["hadoop"],
    "Snowflake": ["snowflake"],
    "Airflow": ["airflow", "apache airflow"],
    "ETL": ["etl", "elt", "etl/elt"],
    "Machine Learning": ["machine learning", "ml"],
    "Statistics": ["statistics", "statistical analysis", "statistical"],
    "Data Visualization": ["data visualization", "data visualisation", "dashboards", "dashboarding"],
    "Data Modeling": ["data modeling", "data modelling"],
    "A/B Testing": ["a/b testing", "ab testing", "a/b tests"],
    "Communication": ["communication", "communication skills"],
    "Stakeholder Management": ["stakeholder management", "stakeholder engagement"],
    "Project Management": ["project management"],
    "Agile": ["agile", "scrum"],
    "REST APIs": ["rest api", "rest apis", "restful", "restful api", "restful apis"],
    "Linux": ["linux", "unix"],
    "CI/CD": ["ci/cd", "cicd", "continuous integration"],
    "Terraform": ["terraform"],
    "Jira": ["jira"],
    "SAP": ["sap"],
    "SAS": ["sas"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "TensorFlow": ["tensorflow"],
    "PyTorch": ["pytorch"],
}
_VARIANT_TO_CANON = {v: c for c, vs in SKILL_ALIASES.items() for v in vs}
_VARIANT_TO_CANON.update({c.lower(): c for c in SKILL_ALIASES})
# Canonical names whose bare spelling is too ambiguous to match in free text (e.g. the letter "R").
_AMBIGUOUS = {"R", "Go", "Spark"}


def normalize_skill(raw: str) -> str:
    """Merge spelling variants: 'Postgres' and 'PostgreSQL' -> 'PostgreSQL'. Unknown skills are tidied only."""
    s = re.sub(r"\s+", " ", (raw or "").strip().strip(".,;:()[]"))
    return _VARIANT_TO_CANON.get(s.lower(), s)


def _variants(canon: str) -> list[str]:
    vs = set(SKILL_ALIASES.get(canon, [])) | {canon.lower()}
    if canon in _AMBIGUOUS:
        vs = {v for v in vs if v != canon.lower()} | ({"golang", "go lang"} if canon == "Go" else set())
        if canon == "Spark":
            vs |= {"apache spark", "pyspark", "spark sql"}
    return sorted(vs)


def skill_in_text(canon: str, text: str) -> bool:
    """Guard against hallucinated skills: the skill (or a variant) must literally appear in the posting."""
    t = (text or "").lower()
    for v in _variants(canon):
        if re.search(r"(?<![a-z0-9+#])" + re.escape(v) + r"(?![a-z0-9+#])", t):
            return True
    return False


def keyword_skills(text: str) -> list[str]:
    """Deterministic fallback when the LLM extraction fails: match the known skill vocabulary."""
    return [c for c in SKILL_ALIASES if skill_in_text(c, text)]


def merge_skills(batches: list[dict], postings_by_id: dict[str, dict]) -> dict:
    """Merge per-batch extractions. Each skill counts ONCE per posting.

    batches: [{"method": "llm"|"keyword", "skills": {posting_id: [raw skill, ...]}}]
    """
    per_posting: dict[str, set[str]] = {}
    for b in batches:
        for pid, raw_skills in (b.get("skills") or {}).items():
            p = postings_by_id.get(str(pid))
            if p is None:
                continue
            text = f"{p.get('title', '')} {p.get('description', '')}"
            bucket = per_posting.setdefault(str(pid), set())
            for raw in raw_skills or []:
                canon = normalize_skill(raw)
                if canon and (b.get("method") == "keyword" or skill_in_text(canon, text)):
                    bucket.add(canon)
    counts: Counter = Counter()
    evidence: dict[str, list[str]] = {}
    for pid, skills in per_posting.items():
        for s in skills:
            counts[s] += 1
            evidence.setdefault(s, []).append(pid)
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    return {"ranked": ranked, "evidence": evidence, "analysed": len(postings_by_id)}


# ------------------------------------------------------------------ demand
def _age_days(created: Optional[str], now: datetime) -> Optional[float]:
    if not created:
        return None
    try:
        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return max((now - dt).total_seconds() / 86400, 0.0)


def demand_stats(postings: list[dict], now: Optional[datetime] = None) -> dict:
    now = now or datetime.now(timezone.utc)
    employers = Counter(p["company"].strip() for p in postings if (p.get("company") or "").strip())
    ages = [a for a in (_age_days(p.get("created"), now) for p in postings) if a is not None]
    fresh = sum(1 for a in ages if a <= 14)
    return {
        "relevant": len(postings),
        "distinct_employers": len(employers),
        "top_employers": [{"name": n, "postings": c} for n, c in sorted(employers.items(), key=lambda kv: (-kv[1], kv[0]))[:5]],
        "dated_postings": len(ages),
        "median_age_days": round(percentile(ages, 50), 1) if ages else None,
        "fresh_14d": fresh,
        "fresh_share": round(fresh / len(ages), 3) if ages else None,
    }


# ------------------------------------------------------------------ confidence + outlook
def confidence_for(n: int, consistent: bool = True, snippet_based: bool = False) -> tuple[str, str]:
    """Rule-based tag: the same data always gives the same tag.

    High   : >= 30 supporting postings AND a consistent result
    Medium : 10-29 postings, or mixed results
    Low    : < 10 postings
    Evidence drawn from truncated snippets is never higher than Medium.
    """
    if n < config.MEDIUM_MIN_POSTINGS:
        return "Low", f"only {n} supporting postings (< {config.MEDIUM_MIN_POSTINGS})"
    if n >= config.HIGH_MIN_POSTINGS and consistent:
        tag, why = "High", f"{n} supporting postings (>= {config.HIGH_MIN_POSTINGS}) and consistent"
    elif n >= config.HIGH_MIN_POSTINGS:
        tag, why = "Medium", f"{n} supporting postings but the result is spread out"
    else:
        tag, why = "Medium", f"{n} supporting postings ({config.MEDIUM_MIN_POSTINGS}-{config.HIGH_MIN_POSTINGS - 1})"
    if snippet_based and tag == "High":
        tag, why = "Medium", why + "; capped at Medium because descriptions are truncated snippets"
    return tag, why


def hiring_outlook(relevant: int, distinct_employers: int, fresh_share: Optional[float]) -> dict:
    """Demand-based score. Postings measure demand, not candidate supply, so this is an estimate."""
    score, parts = 0, []
    if relevant >= config.VOLUME_STRONG:
        score += 2; parts.append(f"{relevant} relevant postings (>= {config.VOLUME_STRONG}, +2)")
    elif relevant >= config.VOLUME_MODERATE:
        score += 1; parts.append(f"{relevant} relevant postings (>= {config.VOLUME_MODERATE}, +1)")
    else:
        parts.append(f"{relevant} relevant postings (< {config.VOLUME_MODERATE}, +0)")
    if distinct_employers >= config.MANY_EMPLOYERS:
        score += 1; parts.append(f"{distinct_employers} distinct employers (>= {config.MANY_EMPLOYERS}, +1)")
    else:
        parts.append(f"{distinct_employers} distinct employers (< {config.MANY_EMPLOYERS}, +0)")
    if fresh_share is not None and fresh_share >= config.FRESH_SHARE:
        score += 1; parts.append(f"{round(fresh_share * 100)}% of ads posted in the last 14 days (+1)")
    label = ("Hard to fill" if score >= config.HARD_SCORE
             else "Favourable" if score <= config.FAVOURABLE_MAX else "Competitive")
    tag, _ = confidence_for(relevant, consistent=True)
    return {"label": label, "score": score, "drivers": parts,
            "confidence": "Medium" if tag == "High" else tag}      # supply is unknown -> never High
