"""Tests for the Adzuna tool: backoff on 429/5xx, timeouts, cache, replay mode, error handling."""
import pytest
import requests

import src.tools.adzuna as adzuna
import src.tools.http as http
import src.tools.jobs as jobs


class Resp:
    def __init__(self, code, data=None, headers=None):
        self.status_code, self._d, self.headers = code, data, headers or {}
    def json(self):
        if self._d is None:
            raise ValueError("bad json")
        return self._d


RAW = {"count": 1234, "results": [{
    "id": 111, "title": "Data Analyst", "company": {"display_name": "Acme"}, "location": {"display_name": "Austin, TX"},
    "created": "2026-12-01T10:00:00Z", "redirect_url": "https://adzuna/x", "description": "SQL...",
    "salary_min": 50000, "salary_max": 70000, "salary_is_predicted": "0"},
    {"id": 112, "title": "Data Analyst", "salary_min": 40000, "salary_is_predicted": "1"}, {"title": "no id"}]}


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("ADZUNA_APP_ID", "id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "key")
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("JOBS_MODE", "live")
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    monkeypatch.setenv("JOBS_SOURCE", "adzuna")


def test_normalisation_and_predicted_flag(monkeypatch):
    monkeypatch.setattr(http.requests, "get", lambda *a, **k: Resp(200, RAW))
    r = adzuna.fetch_page("us", "data analyst", "Austin")
    assert r["count"] == 1234 and len(r["postings"]) == 2          # item without id dropped
    assert r["postings"][0]["salary_is_predicted"] is False
    assert r["postings"][1]["salary_is_predicted"] is True


def test_backoff_on_429_then_success(monkeypatch):
    seq = iter([Resp(429), Resp(503), Resp(200, RAW)])
    monkeypatch.setattr(http.requests, "get", lambda *a, **k: next(seq))
    assert adzuna.fetch_page("us", "x")["count"] == 1234


def test_gives_up_after_max_attempts_and_tool_returns_error_dict(monkeypatch):
    calls = []
    monkeypatch.setattr(http.requests, "get", lambda *a, **k: calls.append(1) or Resp(429))
    res = jobs.search_jobs.invoke({"country": "us", "title": "x"})
    assert "error" in res and len(calls) == http.config.HTTP_MAX_ATTEMPTS


def test_timeout_is_retried(monkeypatch):
    seq = [requests.Timeout(), Resp(200, RAW)]
    def get(*a, **k):
        v = seq.pop(0)
        if isinstance(v, Exception):
            raise v
        return v
    monkeypatch.setattr(http.requests, "get", get)
    assert adzuna.fetch_page("us", "x")["count"] == 1234


def test_unsupported_country_and_bad_credentials(monkeypatch):
    with pytest.raises(http.JobsAPIError, match="not supported"):
        adzuna.fetch_page("zz", "x")
    monkeypatch.setattr(http.requests, "get", lambda *a, **k: Resp(401))
    with pytest.raises(http.JobsAPIError, match="credentials|blocked"):
        adzuna.fetch_page("us", "x")


def test_cache_hit_avoids_network_and_replay_mode_works_offline(monkeypatch):
    monkeypatch.setattr(http.requests, "get", lambda *a, **k: Resp(200, RAW))
    assert adzuna.fetch_page("us", "x", page=1)["from_cache"] is False
    def boom(*a, **k): raise AssertionError("network used")
    monkeypatch.setattr(http.requests, "get", boom)
    assert adzuna.fetch_page("us", "x", page=1)["from_cache"] is True
    monkeypatch.setenv("JOBS_MODE", "replay")
    assert adzuna.fetch_page("us", "x", page=1)["from_cache"] is True
    with pytest.raises(http.JobsAPIError, match="Replay mode"):
        adzuna.fetch_page("us", "never cached")


def test_missing_keys_give_clear_error(monkeypatch):
    monkeypatch.delenv("ADZUNA_APP_ID")
    with pytest.raises(http.JobsAPIError, match="not set"):
        adzuna.fetch_page("us", "x")
