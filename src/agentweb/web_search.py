"""General web search through official APIs, with caching and polite back-off.

Search engines answer automated page requests with CAPTCHAs or HTTP 429. This
module therefore prefers interfaces that are meant for programs, asks each
question once, and stops calling a provider that refused until it may be asked
again. It never tries to disguise requests or solve challenges.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from .compaction import clip
from .version import __version__

USER_AGENT = f"AgentWeb/{__version__} (+https://github.com/vincenzo-afk/AgentWeb)"
_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
_REFUSED = {401, 402, 403, 429, 432, 433, 503}


class SearchProviderError(RuntimeError):
    """Raised when a search provider cannot return valid results."""

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def retry_delay(error: HTTPError) -> float | None:
    """Return how long a refusing server should be left alone, or None if it did not refuse."""
    if error.code not in _REFUSED:
        return None
    value = error.headers.get("Retry-After") if error.headers else None
    try:
        if not value and error.headers and error.headers.get("X-RateLimit-Remaining") == "0":
            value = str(float(error.headers.get("X-RateLimit-Reset") or 0) - time.time())
        return max(30.0, min(float(value), 3_600.0)) if value and float(value) > 0 else (300.0 if error.code in {429, 503} else 1_800.0)
    except ValueError:
        return 300.0


def refusal_delay(error: BaseException) -> float | None:
    """Like ``retry_delay``, also for provider errors raised from an HTTP error."""
    cause = error if isinstance(error, HTTPError) else error.__cause__
    return retry_delay(cause) if isinstance(cause, HTTPError) else None


class Cooldowns:
    """Remember which hosts or providers asked not to be called for a while."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._until: dict[str, float] = {}
        self._lock = threading.Lock()

    def remaining(self, name: str) -> float:
        with self._lock:
            return max(0.0, self._until.get(name, 0.0) - self._clock())

    def start(self, name: str, seconds: float) -> None:
        with self._lock:
            self._until[name] = max(self._until.get(name, 0.0), self._clock() + seconds)


def _request_json(name: str, url: str, *, headers: dict[str, str] | None = None, body: dict | None = None, timeout: float = 10.0) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = Request(url, data=data, headers={"Accept": "application/json", "User-Agent": USER_AGENT, **({"Content-Type": "application/json"} if data else {}), **(headers or {})})
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read(3_000_000).decode("utf-8", errors="replace"))
    except HTTPError as error:
        delay = retry_delay(error)
        reason = {401: "API key rejected", 403: "access refused", 429: "rate limited"}.get(error.code, f"HTTP {error.code}")
        error.close()
        raise SearchProviderError(f"{name}: {reason}", retry_after=delay) from None
    except Exception as error:  # never include the URL: it can carry an API key
        raise SearchProviderError(f"{name}: {type(error).__name__}") from None
    if not isinstance(payload, dict):
        raise SearchProviderError(f"{name}: invalid response")
    return payload


def _rows(items: object, limit: int, *, snippet: Callable[[dict], object], published: str) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not str(item.get("url") or "").startswith(("http://", "https://")):
            continue
        row = {"url": str(item["url"]), "title": clip(item.get("title") or item["url"], 200), "snippet": clip(snippet(item), 1_000)}
        if item.get(published):
            row["published_at"] = str(item[published])
        results.append(row)
        if len(results) >= limit:
            break
    return results


def _site_query(query: str, sites: tuple[str, ...]) -> str:
    return f"{query} ({' OR '.join('site:' + site for site in sites)})" if sites else query


class TavilyProvider:
    """Tavily Search; without a key it uses the vendor's documented keyless mode."""

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key
        self.name = "tavily" if api_key else "tavily_keyless"

    def search(self, query: str, limit: int, freshness: str | None = None, sites: tuple[str, ...] = ()) -> list[dict[str, str]]:
        body: dict[str, object] = {"query": clip(query, 380), "max_results": min(limit, 20)}
        if freshness in _DAYS:
            body["time_range"] = freshness
        if sites:
            body["include_domains"] = list(sites)
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {"X-Tavily-Access-Mode": "keyless"}
        payload = _request_json(self.name, "https://api.tavily.com/search", headers=headers, body=body, timeout=20.0)
        return _rows(payload.get("results"), limit, snippet=lambda item: item.get("content"), published="published_date")


class BraveApiProvider:
    name = "brave_api"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def search(self, query: str, limit: int, freshness: str | None = None, sites: tuple[str, ...] = ()) -> list[dict[str, str]]:
        params = {"q": _site_query(clip(query, 300), sites), "count": min(limit, 20)}
        if freshness in _DAYS:
            params["freshness"] = {"day": "pd", "week": "pw", "month": "pm", "year": "py"}[freshness]
        payload = _request_json(self.name, "https://api.search.brave.com/res/v1/web/search?" + urlencode(params), headers={"X-Subscription-Token": self.api_key})
        web = payload.get("web")
        return _rows(web.get("results") if isinstance(web, dict) else [], limit, snippet=lambda item: item.get("description"), published="page_age")


class ExaProvider:
    name = "exa"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def search(self, query: str, limit: int, freshness: str | None = None, sites: tuple[str, ...] = ()) -> list[dict[str, str]]:
        body: dict[str, object] = {"query": clip(query, 1_000), "numResults": min(limit, 20), "contents": {"highlights": True}}
        if sites:
            body["includeDomains"] = list(sites)
        if freshness in _DAYS:
            body["startPublishedDate"] = (datetime.now(timezone.utc) - timedelta(days=_DAYS[freshness])).strftime("%Y-%m-%dT%H:%M:%SZ")
        payload = _request_json(self.name, "https://api.exa.ai/search", headers={"x-api-key": self.api_key}, body=body, timeout=20.0)
        return _rows(payload.get("results"), limit, snippet=lambda item: " … ".join(str(part) for part in item.get("highlights") or []), published="publishedDate")


class TinyFishProvider:
    name = "tinyfish"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def search(self, query: str, limit: int, freshness: str | None = None, sites: tuple[str, ...] = ()) -> list[dict[str, str]]:
        params: dict[str, object] = {"query": clip(query, 400)}
        if sites:
            params["include_domains"] = ",".join(sites)
        if freshness in _DAYS:
            params["recency_minutes"] = _DAYS[freshness] * 1_440
        payload = _request_json(self.name, "https://api.search.tinyfish.ai?" + urlencode(params), headers={"X-API-Key": self.api_key}, timeout=15.0)
        return _rows(payload.get("results"), limit, snippet=lambda item: item.get("snippet"), published="date")


class SearxngProvider:
    """A SearXNG instance run by the operator, with ``json`` enabled in ``search.formats``."""

    name = "searxng"

    def __init__(self, base_url: str) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise SearchProviderError("AGENTWEB_SEARXNG_URL must be an HTTP(S) URL")
        self.base_url = base_url.rstrip("/")

    def search(self, query: str, limit: int, freshness: str | None = None, sites: tuple[str, ...] = ()) -> list[dict[str, str]]:
        params = {"q": _site_query(clip(query, 400), sites), "format": "json"}
        if freshness in {"day", "month", "year"}:
            params["time_range"] = freshness
        payload = _request_json(self.name, f"{self.base_url}/search?" + urlencode(params), timeout=15.0)
        return _rows(payload.get("results"), limit, snippet=lambda item: item.get("content"), published="publishedDate")


def _on_site(url: str, sites: tuple[str, ...]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == site or host.endswith("." + site) for site in sites)


class WebSearchChain:
    """Ask providers in order; identical questions share one request and one answer."""

    def __init__(self, providers: list, *, ttl_seconds: float = 600.0, cooldowns: Cooldowns | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        self.providers = providers
        self.ttl_seconds = ttl_seconds
        self.cooldowns = cooldowns or Cooldowns(clock)
        self._clock = clock
        self._cache: OrderedDict[tuple, tuple[float, list[dict[str, str]]]] = OrderedDict()
        self._lock = threading.Lock()
        self._provider_locks = {provider.name: threading.Lock() for provider in providers}
        self._problems: dict[str, str] = {}

    def _cached(self, key: tuple) -> list[dict[str, str]] | None:
        with self._lock:
            entry = self._cache.get(key)
            return [dict(item) for item in entry[1]] if entry and entry[0] > self._clock() else None

    def search(self, query: str, limit: int = 10, freshness: str | None = None, sites: tuple[str, ...] | list[str] = ()) -> list[dict[str, str]]:
        query = query.strip()
        if not query:
            raise ValueError("query must not be empty")
        limit = max(1, min(int(limit), 20))
        sites = tuple(sites)
        key = (query.casefold(), limit, freshness, sites)
        for provider in self.providers:
            # One call at a time per provider: when it refuses, callers waiting
            # behind the lock see the cool-down instead of repeating the request.
            with self._provider_locks[provider.name]:
                cached = self._cached(key)
                if cached is not None:
                    return cached
                if self.cooldowns.remaining(provider.name) > 0:
                    continue
                try:
                    results = [item for item in provider.search(query, limit, freshness, sites) if not sites or _on_site(item["url"], sites)]
                except SearchProviderError as error:
                    if error.retry_after:
                        self.cooldowns.start(provider.name, error.retry_after)
                    self._problems[provider.name] = clip(error, 120)
                    continue
                except Exception as error:  # one faulty provider must not stop the others
                    self._problems[provider.name] = f"{provider.name}: {type(error).__name__}"
                    continue
                self._problems.pop(provider.name, None)
            if results:
                with self._lock:
                    self._cache[key] = (self._clock() + self.ttl_seconds, [dict(item) for item in results])
                    while len(self._cache) > 256:
                        self._cache.popitem(last=False)
                return results
        return []

    def describe(self) -> str:
        """Describe web search for operators, also before the first search was made."""
        if self.providers and all(provider.name == "tavily_keyless" for provider in self.providers) and not self._problems:
            return KEYLESS_NOTE
        return self.status() or "available"

    def status(self) -> str | None:
        """Explain why general web search is degraded, or return None when an API works."""
        problems = dict(self._problems)
        if any(provider.name not in problems for provider in self.providers):
            return None
        return "general web search is limited (" + ("; ".join(problems.values()) or "no provider is configured") + "). Set TAVILY_API_KEY, BRAVE_SEARCH_API_KEY, EXA_API_KEY, TINYFISH_API_KEY, or AGENTWEB_SEARXNG_URL."


KEYLESS_NOTE = "limited: no search key is set, and the shared free search often refuses requests. Set TAVILY_API_KEY, BRAVE_SEARCH_API_KEY, EXA_API_KEY, TINYFISH_API_KEY, or AGENTWEB_SEARXNG_URL."


def optional_secret(provider: object, name: str) -> str | None:
    try:
        return provider.get(name, required=False)  # type: ignore[attr-defined]
    except Exception:  # an unavailable optional key only disables that provider
        return None


def build_web_chain(secret_provider: object, first: list | None = None) -> WebSearchChain:
    """Order: operator endpoints, keyed APIs, then the keyless API.

    Search result pages are not scraped: their robots.txt disallows it, and they
    answer programs with challenges or with unrelated results.
    """
    providers: list = list(first or [])
    if os.getenv("AGENTWEB_SEARXNG_URL"):
        providers.append(SearxngProvider(os.environ["AGENTWEB_SEARXNG_URL"]))
    for name, factory in (("BRAVE_SEARCH_API_KEY", BraveApiProvider), ("TAVILY_API_KEY", TavilyProvider), ("EXA_API_KEY", ExaProvider), ("TINYFISH_API_KEY", TinyFishProvider)):
        api_key = optional_secret(secret_provider, name)
        if api_key:
            providers.append(factory(api_key))
    if os.getenv("AGENTWEB_KEYLESS_SEARCH", "1") != "0" and not any(provider.name == "tavily" for provider in providers):
        providers.append(TavilyProvider())
    return WebSearchChain(providers)
