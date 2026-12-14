"""Shared HTTP client with retries and a response cache for the third-party APIs."""

from __future__ import annotations

import hashlib
import json
import logging

import requests
from django.conf import settings
from django.core.cache import cache
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)


class UpstreamError(Exception):
    """A third-party API failed or returned something unusable."""

    def __init__(self, message: str, payload: dict | None = None):
        super().__init__(message)
        self.payload = payload or {}


class RateLimited(UpstreamError):
    """The provider answered 429."""


def _session() -> requests.Session:
    s = requests.Session()
    # Short retries only: a rate-limited provider should give the user a clear error, not a long hang.
    retry = Retry(total=2, backoff_factor=0.5, status_forcelist=(500, 502, 503, 504), allowed_methods=("GET",),
                  respect_retry_after_header=False)
    s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
    s.mount("http://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
    s.headers["User-Agent"] = settings.HTTP_USER_AGENT
    return s


_SESSION = _session()


def get_json(url: str, params: dict | None = None, ttl: int = 1800):
    """GET a JSON document, served from cache when the same request was made recently."""
    key = "http:" + hashlib.sha1(json.dumps([url, params], sort_keys=True).encode()).hexdigest()
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        resp = _SESSION.get(url, params=params, timeout=settings.HTTP_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        log.warning("upstream request failed: %s %s", url, exc)
        raise UpstreamError(f"Could not reach {url.split('/')[2]}") from exc
    if resp.status_code == 429:
        log.warning("upstream %s rate limited: %s", url, resp.text[:200])
        raise RateLimited(f"{url.split('/')[2]} rate limit reached, please wait a minute and retry")
    if resp.status_code >= 400:
        log.warning("upstream %s returned %s: %s", url, resp.status_code, resp.text[:300])
        try:
            payload = resp.json()
        except ValueError:
            payload = {}
        raise UpstreamError(f"{url.split('/')[2]} returned HTTP {resp.status_code}", payload)
    data = resp.json()
    if ttl:
        cache.set(key, data, ttl)
    return data
