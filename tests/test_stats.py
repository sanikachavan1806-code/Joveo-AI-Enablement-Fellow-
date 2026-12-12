"""Unit tests for the pure-Python maths: dedupe, salary, skills, confidence, outlook, number checker."""
from src import config, stats
from src.models import BriefText
from src.nodes.brief import check_text, template_text


def P(i, title="Data Analyst", company="Acme", location="Austin", lo=None, hi=None, pred=False, **kw):
    return {"id": str(i), "title": title, "company": company, "location": location, "created": None,
            "url": f"http://x/{i}", "description": "", "salary_min": lo, "salary_max": hi,
            "salary_is_predicted": pred, **kw}


# ----------------------------------------------------------------- dedupe
def test_dedupe_by_id_then_by_company_title_location():
    posts = [P(1), P(1), P(2, company="ACME ", title="data analyst"), P(3, company="Other")]
    kept, removed = stats.dedupe(posts)
    assert [p["id"] for p in kept] == ["1", "3"]
    assert removed == {"by_id": 1, "by_key": 1}


# ----------------------------------------------------------------- salary
def test_predicted_salaries_are_excluded():
    posts = [P(i, lo=60000, hi=80000, pred=True) for i in range(10)]
    s = stats.salary_stats(posts, "USD")
    assert s["band"] is None and s["predicted_ignored"] == 10 and s["disclosed"] == 0


def test_salary_band_median_and_quartiles():
    posts = [P(i, lo=v, hi=v, pred=False) for i, v in enumerate([50000, 60000, 70000, 80000, 90000])]
    s = stats.salary_stats(posts, "USD")
    assert s["band"]["median"] == 70000 and s["band"]["p25"] == 60000 and s["band"]["p75"] == 80000
    assert s["used"] == 5 and s["disclosure_rate"] == 1.0


def test_fewer_than_five_salaries_gives_no_band_with_reason():
    posts = [P(i, lo=70000, hi=70000) for i in range(4)] + [P(9)]
    s = stats.salary_stats(posts, "USD")
    assert s["band"] is None and "only 4" in s["reason"] and s["disclosure_rate"] == 0.8


def test_hourly_values_are_converted_to_annual():
    posts = [P(i, lo=30, hi=30) for i in range(5)]
    s = stats.salary_stats(posts, "USD")
    assert s["hourly_converted"] == 5 and s["band"]["median"] == 30 * 2080


def test_implausible_and_outliers_removed():
    vals = [60000] * 4 + [62000] * 4 + [64000] * 4
    posts = [P(i, lo=v, hi=v) for i, v in enumerate(vals)] + [P(98, lo=9_000_000, hi=9_000_000), P(99, lo=5_000_000_00 // 100 * 40)]
    s = stats.salary_stats(posts, "USD")
    assert s["implausible_removed"] >= 1 and s["band"]["median"] in range(60000, 65000)


def test_inr_amounts_are_not_mistaken_for_hourly():
    posts = [P(i, lo=900000, hi=1100000) for i in range(6)]
    s = stats.salary_stats(posts, "INR")
    assert s["hourly_converted"] == 0 and s["band"]["median"] == 1_000_000


def test_missing_salary_flag_is_not_trusted():
    p = P(1, lo=70000, hi=70000)
    p["salary_is_predicted"] = None
    assert stats.disclosed_salary(p) is None


# ----------------------------------------------------------------- skills
def test_alias_normalisation():
    assert stats.normalize_skill("Postgres") == stats.normalize_skill("PostgreSQL") == "PostgreSQL"
    assert stats.normalize_skill("power bi") == "Power BI"
    assert stats.normalize_skill("Rust") == "Rust"


def test_skills_counted_once_per_posting_and_variants_merged():
    posts = {"1": {"id": "1", "title": "x", "description": "We use Postgres and PostgreSQL and python"},
             "2": {"id": "2", "title": "x", "description": "PostgreSQL daily"}}
    batches = [{"method": "llm", "skills": {"1": ["Postgres", "PostgreSQL", "Python"], "2": ["postgresql"]}}]
    r = stats.merge_skills(batches, posts)
    counts = dict(r["ranked"])
    assert counts == {"PostgreSQL": 2, "Python": 1}


def test_hallucinated_skills_not_in_text_are_dropped():
    posts = {"1": {"id": "1", "title": "Analyst", "description": "SQL and Excel required"}}
    r = stats.merge_skills([{"method": "llm", "skills": {"1": ["SQL", "Kubernetes"]}}], posts)
    assert dict(r["ranked"]) == {"SQL": 1}


def test_keyword_fallback_avoids_ambiguous_letters():
    assert "R" not in stats.keyword_skills("We are looking for a hard worker")
    assert "Python" in stats.keyword_skills("Strong python skills")


# ------------------------------------------------------------- confidence
def test_confidence_thresholds():
    assert stats.confidence_for(45)[0] == "High"
    assert stats.confidence_for(30)[0] == "High"
    assert stats.confidence_for(29)[0] == "Medium"
    assert stats.confidence_for(10)[0] == "Medium"
    assert stats.confidence_for(9)[0] == "Low"
    assert stats.confidence_for(100, consistent=False)[0] == "Medium"


def test_snippet_based_never_above_medium():
    assert stats.confidence_for(500, snippet_based=True)[0] == "Medium"


def test_confidence_is_deterministic():
    assert stats.confidence_for(25) == stats.confidence_for(25)


def test_outlook_labels():
    assert stats.hiring_outlook(10, 4, 0.1)["label"] == "Favourable"
    assert stats.hiring_outlook(60, 5, 0.1)["label"] == "Competitive"
    assert stats.hiring_outlook(200, 40, 0.8)["label"] == "Hard to fill"
    assert stats.hiring_outlook(200, 40, 0.8)["confidence"] != "High"      # supply unknown


def test_demand_stats_top_employers():
    posts = [P(1, company="A"), P(2, company="A", title="b"), P(3, company="B")]
    d = stats.demand_stats(posts)
    assert d["distinct_employers"] == 2 and d["top_employers"][0] == {"name": "A", "postings": 2}


# ------------------------------------------------------------- number checker
def _facts():
    posts = [P(i, lo=50000 + i * 1000, hi=50000 + i * 1000, title=f"Data Analyst {i}", company=f"C{i % 3}") for i in range(12)]
    d, s = stats.demand_stats(posts), stats.salary_stats(posts, "USD")
    return {"role": "Data Analyst", "location": "Austin", "title_variants": ["Data Analyst"],
            "postings": {"relevant": 12, "fetched": 12, "after_dedupe": 12, "api_total_matches": 12},
            "demand": {"relevant": 12, "distinct_employers": d["distinct_employers"], "top_employers": d["top_employers"],
                       "median_age_days": None},
            "salary": {"currency": "USD", "band": s["band"], "postings_used": s["used"], "disclosure_rate_pct": 100,
                       "no_band_reason": ""},
            "skills": {"top": [{"skill": "SQL", "postings": 9, "share_pct": 75}]},
            "outlook": {"label": "Favourable", "drivers": ["12 relevant postings (< 50, +0)"]}}


def _text(summary):
    return BriefText(summary=summary, insights=[{"key": k, "text": "ok"} for k in ("demand", "compensation", "skills", "outlook")],
                     recommended_title="Data Analyst", outlook_reason="because", job_ad_opening="Join us")


def test_checker_blocks_invented_numbers_and_accepts_real_ones():
    f = _facts()
    assert check_text(_text("We analysed 12 postings."), f) == []
    assert check_text(_text("We analysed 47 postings."), f) != []
    assert check_text(_text("Median pay is USD 999,999."), f) != []


def test_template_text_always_passes_checker():
    f = _facts()
    assert check_text(template_text(f), f) == []


# ------------------------------------------------- source-provided currency / period
def test_period_is_used_and_other_currencies_are_excluded_not_converted():
    inr = [P(i, lo=900000, hi=900000, salary_currency="INR", salary_period="annual") for i in range(5)]
    usd = [P(10 + i, lo=50, hi=50, salary_currency="USD", salary_period="hourly") for i in range(3)]
    s = stats.salary_stats(inr + usd, "INR")
    assert s["used"] == 5 and s["other_currency_excluded"] == 3 and s["band"]["median"] == 900000


def test_monthly_period_converted_to_annual():
    posts = [P(i, lo=5000, hi=5000, salary_currency="USD", salary_period="monthly") for i in range(5)]
    s = stats.salary_stats(posts, "USD")
    assert s["band"]["median"] == 60000 and s["hourly_converted"] == 5


def test_no_band_reason_mentions_excluded_currencies():
    posts = [P(i, lo=50, hi=50, salary_currency="USD", salary_period="hourly") for i in range(6)]
    s = stats.salary_stats(posts, "INR")
    assert s["band"] is None and "excluded" in s["reason"]
