"""Tiny CoinGecko client: GET with polite pacing and retry on 429 / 5xx."""
import time

import requests

from ingest.config import API_BASE, SECONDS_BETWEEN_CALLS

_last_call = 0.0


def get(path: str, params: dict | None = None, retries: int = 5) -> dict | list:
    global _last_call
    url = f"{API_BASE}{path}"
    for attempt in range(retries):
        wait = SECONDS_BETWEEN_CALLS - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.time()
        resp = requests.get(
            url,
            params=params,
            headers={"accept": "application/json", "user-agent": "daily-pipeline/1.0"},
            timeout=30,
        )
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 429 or resp.status_code >= 500:
            backoff = 30 * (attempt + 1)
            print(f"  {resp.status_code} on {path}, retrying in {backoff}s")
            time.sleep(backoff)
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Giving up on {url} after {retries} attempts")
