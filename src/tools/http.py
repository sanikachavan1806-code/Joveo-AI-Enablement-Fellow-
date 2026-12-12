"""Shared HTTP + disk-cache helpers for every jobs source: timeout, exponential backoff, replay mode."""
import hashlib
import json
import os
import time
from typing import Optional

import requests

from src import config

USER_AGENT = "talent-market-scout/0.1 (assessment prototype)"


class JobsAPIError(RuntimeError):
    """A recoverable problem with the jobs API (bad country, auth, rate limit, timeout...)."""


def cache_path(params: dict) -> str:
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:24]
    return os.path.join(config.cache_dir(), f"{key}.json")


def read_cache(path: str, allow_stale: bool) -> Optional[dict]:
    try:
        if not allow_stale and time.time() - os.path.getmtime(path) > config.CACHE_TTL_SECONDS:
            return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_cache(path: str, data: dict) -> None:
    os.makedirs(config.cache_dir(), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def get_json(url: str, params: dict, source: str, headers: Optional[dict] = None) -> dict:
    """GET with timeout and exponential backoff on 429, 5xx and network errors."""
    last = "unknown error"
    for attempt in range(config.HTTP_MAX_ATTEMPTS):
        try:
            resp = requests.get(url, params=params, headers={"User-Agent": USER_AGENT, **(headers or {})},
                                timeout=config.HTTP_TIMEOUT)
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
                raise JobsAPIError(f"{source} rejected the credentials or blocked the request (HTTP {resp.status_code})")
            elif resp.status_code in (400, 404):
                raise JobsAPIError(f"{source} returned HTTP {resp.status_code} (unsupported country or bad request)")
            else:
                raise JobsAPIError(f"{source} returned HTTP {resp.status_code}")
        if attempt < config.HTTP_MAX_ATTEMPTS - 1:
            time.sleep(min(2 ** attempt, 8))                    # 1s, 2s, 4s
    raise JobsAPIError(f"{source} unavailable after {config.HTTP_MAX_ATTEMPTS} attempts ({last})")
