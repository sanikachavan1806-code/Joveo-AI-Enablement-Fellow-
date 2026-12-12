"""Himalayas source: normalisation, unique ids, date window, pagination flag, cache/replay."""
import time

import pytest

import src.tools.himalayas as hm
import src.tools.http as http


def raw(i, days=1, company="acme", salary=(100000, 120000)):
    return {"guid": f"https://himalayas.app/companies/{company}/jobs/data-analyst", "title": "Data Analyst",
            "companyName": company.title(), "pubDate": int(time.time() - days * 86400),
            "applicationLink": f"https://himalayas.app/companies/{company}/jobs/data-analyst?utm_source=api",
            "locationRestrictions": ["India"], "minSalary": salary[0], "maxSalary": salary[1], "currency": "INR",
            "salaryPeriod": "annual", "description": "<p>Use <b>SQL</b> &amp; Python</p>", "parentCategories": ["Data Science"]}


class Resp:
    status_code = 200
    headers = {}
    def __init__(self, jobs, total=394): self._d = {"jobs": jobs, "totalCount": total}
    def json(self): return self._d


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path)); monkeypatch.setenv("JOBS_SOURCE", "himalayas")
    monkeypatch.setenv("JOBS_MODE", "live"); monkeypatch.delenv("HIMALAYAS_API_KEY", raising=False)
    monkeypatch.setattr(http.time, "sleep", lambda s: None)


def test_ids_are_unique_across_companies_with_same_slug():
    a, b = hm.normalize_posting(raw(1, company="acme")), hm.normalize_posting(raw(2, company="globex"))
    assert a["id"] != b["id"] and a["id"] == "acme/jobs/data-analyst"


def test_normalised_fields_and_html_stripped(monkeypatch):
    monkeypatch.setattr(http.requests, "get", lambda *a, **k: Resp([raw(1)]))
    r = hm.fetch_page("in", "data analyst", "Bangalore", 30, 1)
    p = r["postings"][0]
    assert r["count"] == 394 and p["description"] == "Use SQL & Python" and p["salary_currency"] == "INR"
    assert p["salary_period"] == "annual" and p["salary_is_predicted"] is False and p["location"] == "India"


def test_date_window_filters_old_postings_and_has_more_flag(monkeypatch):
    jobs = [raw(i, days=2, company=f"c{i}") for i in range(20)]
    monkeypatch.setattr(http.requests, "get", lambda *a, **k: Resp(jobs))
    assert hm.fetch_page("in", "x", "B", 30, 1)["has_more"] is True
    old = [raw(i, days=50, company=f"c{i}") for i in range(20)]
    monkeypatch.setattr(http.requests, "get", lambda *a, **k: Resp(old))
    r = hm.fetch_page("in", "x2", "B", 30, 1)
    assert r["postings"] == [] and r["has_more"] is False


def test_location_means_country_only_unless_whole_country(monkeypatch):
    seen = []
    monkeypatch.setattr(http.requests, "get", lambda url, params=None, **k: seen.append(params) or Resp([]))
    hm.fetch_page("in", "a", "Bangalore", 30, 1); hm.fetch_page("in", "a", "", 30, 1)
    assert seen[0]["exclude_worldwide"] == "true" and "exclude_worldwide" not in seen[1]
    assert seen[0]["country"] == "IN"


def test_bad_country_cache_and_replay(monkeypatch):
    with pytest.raises(http.JobsAPIError, match="valid ISO"):
        hm.fetch_page("zzz", "x")
    calls = []
    monkeypatch.setattr(http.requests, "get", lambda *a, **k: calls.append(1) or Resp([raw(1)]))
    assert hm.fetch_page("in", "q", "B", 30, 1)["from_cache"] is False
    assert hm.fetch_page("in", "q", "B", 30, 1)["from_cache"] is True and len(calls) == 1
    monkeypatch.setenv("JOBS_MODE", "replay")
    assert hm.fetch_page("in", "q", "B", 30, 1)["from_cache"] is True
    with pytest.raises(http.JobsAPIError, match="Replay"):
        hm.fetch_page("in", "never", "B", 30, 1)
