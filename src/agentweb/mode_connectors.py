"""Public, no-credential source branches used by AgentWeb's four modes.

The module deliberately uses the Python standard library so the default package
works without API keys or self-hosted services. Optional/self-hosted branches
are documented in ``selfhosting.md`` and are not part of the default runtime.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from html import unescape
from typing import Callable
from urllib.error import HTTPError
from urllib.parse import urlencode, quote, urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from .compaction import clip, relevant_excerpt, search_keywords
from .fetch import html_to_text
from .web_search import Cooldowns, SearchProviderError, optional_secret, refusal_delay, retry_delay


@dataclass(frozen=True)
class ConnectorResult:
    url: str
    title: str
    snippet: str
    published_at: str | None = None
    content_type: str | None = None

    def as_dict(self) -> dict[str, str]:
        result = {"url": self.url, "title": self.title, "snippet": self.snippet}
        if self.published_at:
            result["published_at"] = self.published_at
        if self.content_type:
            result["content_type"] = self.content_type
        return result


_COOLDOWNS = Cooldowns()


def _open(request: Request, timeout: float):
    """Open a public API request, leaving hosts alone that recently refused one."""
    host = urlparse(request.full_url).netloc
    waiting = _COOLDOWNS.remaining(host)
    if waiting > 0:
        raise SearchProviderError(f"{host} refused an earlier request; paused for {int(waiting)}s")
    try:
        return urlopen(request, timeout=timeout)
    except HTTPError as error:
        delay = retry_delay(error)
        if delay:
            _COOLDOWNS.start(host, delay)
        raise


def _json_get(url: str, timeout: float = 8.0, headers: dict[str, str] | None = None) -> object:
    request = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "AgentWeb/0.12 (+https://github.com/vincenzo-afk/AgentWeb)", **(headers or {})},
    )
    with _open(request, timeout) as response:
        return json.loads(response.read(3_000_000).decode("utf-8", errors="replace"))


def _xml_get(url: str, timeout: float = 8.0) -> ElementTree.Element:
    request = Request(url, headers={"Accept": "application/atom+xml,application/xml", "User-Agent": "AgentWeb/0.12"})
    with _open(request, timeout) as response:
        return ElementTree.fromstring(response.read(3_000_000))


def semantic_queries(task: str, count: int) -> list[str]:
    """Return distinct keyword variants of the task.

    Filler such as "key facts about" or "research" must not be added: search
    engines match it and return pages about the filler instead of the task.
    """
    task = task.strip()
    count = max(1, min(int(count), 6))
    keywords = search_keywords(task)
    # Angles go first so that patterns like "capital of <country>" still end the query.
    variants = [clip(task, 300), keywords, *(f"{angle} {keywords}" for angle in ("documentation", "overview", "analysis", "comparison", "examples", "news"))]
    return list(dict.fromkeys(variants))[:count]


class _Branch:
    name = "branch"
    keywords = False  # True when the source matches words instead of understanding a question

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        raise NotImplementedError


class DuckDuckGoInstantAnswerBranch(_Branch):
    name = "duckduckgo_instant_answer"

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://api.duckduckgo.com/?" + urlencode({"q": query, "format": "json", "no_html": 1, "skip_disambig": 0}))
        if not isinstance(payload, dict):
            return []
        results: list[dict[str, str]] = []
        abstract_url = payload.get("AbstractURL")
        abstract = payload.get("AbstractText")
        if isinstance(abstract_url, str) and abstract_url.startswith("http") and isinstance(abstract, str) and abstract.strip():
            results.append({"url": abstract_url, "title": str(payload.get("Heading") or query), "snippet": abstract})
        for item in payload.get("RelatedTopics", []) if isinstance(payload.get("RelatedTopics"), list) else []:
            if not isinstance(item, dict):
                continue
            url, text = item.get("FirstURL"), item.get("Text")
            if isinstance(url, str) and url.startswith("http") and isinstance(text, str):
                results.append({"url": url, "title": text.split(" - ", 1)[0][:160], "snippet": text})
            if len(results) >= limit:
                break
        return results[:limit]


def _public_web_search(query: str, limit: int, freshness: str | None = None, sites: tuple[str, ...] = ()) -> list[dict[str, str]]:
    from .search import web_chain

    return web_chain().search(query, limit, freshness, sites)


class GeneralWebSearchBranch(_Branch):
    """General public web discovery through ordered HTML search fallbacks."""

    name = "general_web_search"

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        lowered = query.lower()
        if re.search(r"\b(?:capital|population|currency|flag)\s+of\b", lowered) or re.search(r"\b(?:weather|temperature|forecast)\b", lowered):
            return []
        return _public_web_search(query, limit, freshness)


class OfficialDocumentationBranch(_Branch):
    """Search official documentation domains only when the task warrants it."""

    name = "official_documentation"
    _domain_hints = {
        "claude agent sdk": ["code.claude.com", "docs.claude.com", "platform.claude.com", "github.com/anthropics", "anthropic.com"],
        "claude": ["docs.claude.com", "platform.claude.com", "code.claude.com", "anthropic.com"],
        "anthropic": ["docs.claude.com", "platform.claude.com", "code.claude.com", "anthropic.com"],
        "openai": ["platform.openai.com", "developers.openai.com", "openai.github.io", "openai.com"],
        "openai agents": ["openai.github.io", "developers.openai.com", "platform.openai.com", "openai.com"],
        "google adk": ["adk.dev", "google.github.io", "ai.google.dev", "docs.cloud.google.com", "github.com/google", "developers.googleblog.com"],
        "agent development kit": ["adk.dev", "google.github.io", "ai.google.dev", "docs.cloud.google.com", "github.com/google"],
        "adk": ["adk.dev", "google.github.io", "ai.google.dev", "docs.cloud.google.com"],
        "langgraph": ["docs.langchain.com", "langchain-ai.github.io", "reference.langchain.com", "github.com/langchain-ai", "langchain.com"],
        "langchain": ["langchain-ai.github.io", "python.langchain.com", "docs.langchain.com", "reference.langchain.com"],
        "autogen": ["microsoft.github.io", "github.com/microsoft/autogen", "microsoft.com"],
        "microsoft autogen": ["microsoft.github.io", "github.com/microsoft/autogen", "microsoft.com"],
        "mcp": ["modelcontextprotocol.io", "github.com/modelcontextprotocol"],
        "model context protocol": ["modelcontextprotocol.io", "github.com/modelcontextprotocol"],
        "hugging face": ["huggingface.co"],
        "github": ["docs.github.com", "github.com"],
        "python": ["docs.python.org", "python.org"],
    }

    _seed_urls = {
        "claude agent sdk": [
            ("https://code.claude.com/docs/en/agent-sdk/overview", "Claude Agent SDK overview"),
            ("https://github.com/anthropics/claude-agent-sdk-python/releases", "Claude Agent SDK Python releases"),
            ("https://github.com/anthropics/claude-agent-sdk-python", "Claude Agent SDK Python repository"),
        ],
        "claude": [
            ("https://platform.claude.com/docs/en/api/messages", "Claude Messages API reference"),
            ("https://code.claude.com/docs/en/agent-sdk/overview", "Claude Agent SDK overview"),
            ("https://github.com/anthropics/claude-agent-sdk-python/releases", "Claude Agent SDK Python releases"),
        ],
        "anthropic": [
            ("https://platform.claude.com/docs/en/api/messages", "Claude Messages API reference"),
            ("https://platform.claude.com/docs/en/api/overview", "Claude API overview"),
        ],
        "openai": [
            ("https://platform.openai.com/docs/api-reference/responses", "OpenAI Responses API reference"),
            ("https://developers.openai.com/api/docs/guides/agents", "OpenAI Agents guide"),
            ("https://github.com/openai/openai-agents-python/releases", "OpenAI Agents SDK releases"),
            ("https://platform.openai.com/docs/overview", "OpenAI developer documentation"),
        ],
        "openai agents": [
            ("https://openai.github.io/openai-agents-python/", "OpenAI Agents SDK documentation"),
            ("https://developers.openai.com/api/docs/guides/agents", "OpenAI Agents guide"),
        ],
        "google adk": [
            ("https://adk.dev/", "Google Agent Development Kit documentation"),
            ("https://github.com/google/adk-python/releases", "Google ADK Python releases"),
            ("https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/adk", "Google ADK on Vertex AI Agent Engine"),
        ],
        "agent development kit": [
            ("https://adk.dev/", "Google Agent Development Kit documentation"),
            ("https://github.com/google/adk-python/releases", "Google ADK Python releases"),
        ],
        "adk": [
            ("https://adk.dev/", "Google Agent Development Kit documentation"),
        ],
        "langgraph": [
            ("https://docs.langchain.com/oss/python/langgraph/overview", "LangGraph overview"),
            ("https://docs.langchain.com/oss/python/releases/changelog", "LangChain and LangGraph changelog"),
            ("https://github.com/langchain-ai/langgraph/releases", "LangGraph releases"),
        ],
        "langchain": [
            ("https://docs.langchain.com/oss/python/langgraph/overview", "LangGraph overview"),
            ("https://docs.langchain.com/oss/python/releases/changelog", "LangChain and LangGraph changelog"),
            ("https://github.com/langchain-ai/langgraph/releases", "LangGraph releases"),
        ],
        "autogen": [
            ("https://microsoft.github.io/autogen/stable/", "Microsoft AutoGen documentation"),
            ("https://github.com/microsoft/autogen/releases", "Microsoft AutoGen releases"),
            ("https://learn.microsoft.com/en-us/agent-framework/overview/", "Microsoft Agent Framework overview"),
            ("https://github.com/microsoft/autogen", "Microsoft AutoGen repository"),
        ],
        "microsoft autogen": [
            ("https://microsoft.github.io/autogen/stable/", "Microsoft AutoGen documentation"),
            ("https://github.com/microsoft/autogen/releases", "Microsoft AutoGen releases"),
            ("https://learn.microsoft.com/en-us/agent-framework/migration-guide/from-autogen/", "AutoGen to Microsoft Agent Framework migration"),
        ],
        "mcp": [("https://modelcontextprotocol.io/docs/getting-started/intro", "Model Context Protocol documentation")],
        "model context protocol": [("https://modelcontextprotocol.io/docs/getting-started/intro", "Model Context Protocol documentation")],
        "hugging face": [("https://huggingface.co/docs", "Hugging Face documentation")],
        "github": [("https://docs.github.com/en", "GitHub documentation")],
        "python": [("https://docs.python.org/3/", "Python documentation")],
    }

    _seed_snippets = {
        "https://microsoft.github.io/autogen/stable/": (
            "Official AutoGen documentation describes AgentChat as a framework for conversational single- and multi-agent applications, "
            "Core as an event-driven framework for scalable multi-agent systems, and Extensions as including McpWorkbench for MCP servers."
        ),
        "https://modelcontextprotocol.io/docs/getting-started/intro": "Official Model Context Protocol documentation and specification introduction.",
        "https://github.com/microsoft/autogen/releases": "Official Microsoft AutoGen release history; exact current release must be verified from the live release page.",
        "https://learn.microsoft.com/en-us/agent-framework/migration-guide/from-autogen/": "Official Microsoft migration documentation for moving from AutoGen to Microsoft Agent Framework.",
    }

    @staticmethod
    def _host_matches(url: str, allowed: tuple[str, ...]) -> bool:
        hostname = (urlparse(url).hostname or "").lower().rstrip(".")
        return any(hostname == domain or hostname.endswith("." + domain) for domain in allowed)

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        lowered = query.lower()
        if not re.search(r"\b(?:official|documentation|docs|reference|api|sdk|how to|guide)\b", lowered):
            return []
        domains: list[str] = []
        seeds: list[dict[str, str]] = []
        seed_groups: list[list[dict[str, str]]] = []
        matched_hints = [(hint, candidates) for hint, candidates in self._domain_hints.items() if hint in lowered]
        matched_hints.sort(key=lambda item: len(item[0]), reverse=True)
        hint_groups = {
            "openai agents": "openai",
            "openai": "openai",
            "google adk": "google adk",
            "adk": "google adk",
            "microsoft autogen": "autogen",
            "autogen": "autogen",
            "anthropic": "claude",
            "claude": "claude",
        }
        processed_groups: set[str] = set()
        for hint, candidates in matched_hints:
            group = hint_groups.get(hint, hint)
            if group in processed_groups:
                continue
            processed_groups.add(group)
            domains.extend(candidates)
            seed_key = hint if hint in self._seed_urls else group
            current_group: list[dict[str, str]] = []
            for url, title in self._seed_urls.get(seed_key, []):
                current_group.append({"url": url, "title": title, "snippet": self._seed_snippets.get(url, "First-party documentation seed for this product.")})
            if current_group:
                seed_groups.append(current_group)
                seeds.extend(current_group)
        if len(seed_groups) > 1:
            seeds = [group[0] for group in seed_groups] + [item for group in seed_groups for item in group[1:]]
        if not domains:
            return []
        # Search engines scope by host; repository paths are filtered below.
        hosts = tuple(dict.fromkeys(domain.split("/", 1)[0] for domain in domains))[:5]
        try:
            results = _public_web_search(query, limit, freshness, hosts)
        except Exception:
            results = []
        allowed = tuple(domain.lower() for domain in domains)
        filtered = [item for item in results if self._host_matches(item.get("url", ""), allowed)]
        merged: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in seeds + filtered:
            url = item.get("url", "")
            if url and url not in seen:
                seen.add(url)
                merged.append(item)
            if len(merged) >= limit:
                break
        return merged


class RedditJSONBranch(_Branch):
    name = "reddit_json"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://www.reddit.com/search.json?" + urlencode({"q": query, "sort": "relevance", "limit": min(limit, 25), "raw_json": 1}))
        results: list[dict[str, str]] = []
        children = payload.get("data", {}).get("children", []) if isinstance(payload, dict) else []
        for child in children:
            data = child.get("data", {}) if isinstance(child, dict) else {}
            permalink = data.get("permalink")
            if not isinstance(permalink, str):
                continue
            url = "https://www.reddit.com" + permalink
            results.append({"url": url, "title": str(data.get("title") or "Reddit discussion"), "snippet": str(data.get("selftext") or data.get("title") or "")[:500], "published_at": str(data.get("created_utc") or "")})
        return results[:limit]


class WikidataBranch(_Branch):
    name = "wikidata"

    @staticmethod
    def _entity_query(query: str) -> str:
        match = re.search(r"\b(?:capital|population|currency|flag)\s+(?:of\s+)?([A-Za-z][A-Za-z .'-]{1,60})", query, re.I)
        return match.group(1).strip(" .?!") if match else query

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://www.wikidata.org/w/api.php?" + urlencode({"action": "wbsearchentities", "search": self._entity_query(query), "language": "en", "format": "json", "limit": min(limit, 10)}))
        results: list[dict[str, str]] = []
        for item in payload.get("search", []) if isinstance(payload, dict) else []:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            entity_id = str(item["id"])
            results.append({"url": f"https://www.wikidata.org/wiki/{entity_id}", "title": str(item.get("label") or entity_id), "snippet": str(item.get("description") or "Wikidata entity")})
        return results[:limit]


class QuickFactBranch(_Branch):
    name = "quick_fact_apis"

    @staticmethod
    def _current_value(entity_id: str, property_id: str) -> tuple[object, str]:
        """Return Wikidata's preferred, or else most recent, value and its year."""
        payload = _json_get("https://www.wikidata.org/w/api.php?" + urlencode({"action": "wbgetclaims", "entity": entity_id, "property": property_id, "format": "json"}))
        claims = (payload.get("claims") or {}).get(property_id) or [] if isinstance(payload, dict) else []

        def year(claim: dict) -> str:
            for qualifier in (claim.get("qualifiers") or {}).get("P585") or []:  # "point in time"
                time_value = ((qualifier.get("datavalue") or {}).get("value") or {}).get("time", "")
                return str(time_value)[1:5]
            return ""

        usable = [claim for claim in claims if claim.get("rank") != "deprecated" and "P582" not in (claim.get("qualifiers") or {})]  # P582: end date
        if not usable:
            return None, ""
        best = max(usable, key=lambda claim: (claim.get("rank") == "preferred", year(claim)))
        return ((best.get("mainsnak") or {}).get("datavalue") or {}).get("value"), year(best)

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        lowered = query.lower()
        if re.search(r"\b(weather|temperature|forecast)\b", lowered):
            city_match = re.search(r"\b(?:in|at|for)\s+([A-Za-z][A-Za-z .'-]{1,60})", query, re.I)
            if city_match:
                city = city_match.group(1).strip(" .?!")
                geo = _json_get("https://geocoding-api.open-meteo.com/v1/search?" + urlencode({"name": city, "count": 1, "language": "en", "format": "json"}))
                item = geo.get("results", [None])[0] if isinstance(geo, dict) and geo.get("results") else None
                if isinstance(item, dict):
                    weather = _json_get("https://api.open-meteo.com/v1/forecast?" + urlencode({"latitude": item.get("latitude"), "longitude": item.get("longitude"), "current": "temperature_2m,wind_speed_10m"}))
                    current = weather.get("current", {}) if isinstance(weather, dict) else {}
                    return [{"url": "https://open-meteo.com/", "title": f"Current weather in {city}", "snippet": json.dumps(current, sort_keys=True), "content_type": "application/json"}]
        country_match = re.search(r"\b(?:capital|population|currency|flag)\s+(?:of\s+)?([A-Za-z][A-Za-z .'-]{1,60})", query, re.I)
        if country_match:
            country = country_match.group(1).strip(" .?!")
            try:
                entity_search = WikidataBranch().search(country, limit=1)
                if entity_search:
                    entity_url = entity_search[0]["url"]
                    entity_id = entity_url.rsplit("/", 1)[-1]
                    kind = country_match.group(0).split()[0].lower()
                    property_id = {"capital": "P36", "population": "P1082", "currency": "P38", "flag": "P41"}[kind]
                    value, year = self._current_value(entity_id, property_id)
                    if isinstance(value, dict) and value.get("id"):
                        target_id = str(value["id"])
                        target = _json_get("https://www.wikidata.org/w/api.php?" + urlencode({"action": "wbgetentities", "ids": target_id, "props": "labels", "languages": "en", "format": "json"}))
                        value = target.get("entities", {}).get(target_id, {}).get("labels", {}).get("en", {}).get("value") if isinstance(target, dict) else None
                    elif isinstance(value, dict) and str(value.get("amount", "")).lstrip("+-").isdigit():
                        value = f"{int(value['amount']):,}"
                    if isinstance(value, str) and value:
                        return [{"url": entity_url, "title": country, "snippet": f"{country}'s {kind} is {value}{f' ({year})' if year else ''}.", "content_type": "application/json"}]
            except Exception:
                pass
            try:
                payload = _json_get("https://restcountries.com/v3.1/name/" + quote(country) + "?fields=name,capital,population,currencies,flags")
                item = payload[0] if isinstance(payload, list) and payload else None
                if isinstance(item, dict):
                    return [{"url": "https://restcountries.com/", "title": str(item.get("name", {}).get("common") or country), "snippet": json.dumps(item, sort_keys=True), "content_type": "application/json"}]
            except Exception:
                pass
        if "hacker news" in lowered or "top stories" in lowered:
            ids = _json_get("https://hacker-news.firebaseio.com/v0/topstories.json")
            results: list[dict[str, str]] = []
            for story_id in ids[:limit] if isinstance(ids, list) else []:
                item = _json_get(f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json")
                if isinstance(item, dict) and isinstance(item.get("url"), str):
                    results.append({"url": item["url"], "title": str(item.get("title") or "Hacker News story"), "snippet": f"Hacker News score: {item.get('score', 0)}"})
            return results
        if re.search(r"\b(?:book|books|isbn|author)\b", lowered):
            payload = _json_get("https://openlibrary.org/search.json?" + urlencode({"q": query, "limit": limit, "fields": "key,title,author_name,first_publish_year"}))
            results = []
            for item in payload.get("docs", []) if isinstance(payload, dict) else []:
                if isinstance(item, dict) and item.get("key"):
                    results.append({"url": "https://openlibrary.org" + str(item["key"]), "title": str(item.get("title") or "Book"), "snippet": ", ".join(str(x) for x in (item.get("author_name") or [])[:3]) + (f"; first published {item.get('first_publish_year')}" if item.get("first_publish_year") else "")})
            return results[:limit]
        return []


# Scripts that point to one large Wikipedia. Kana comes before the characters Japanese shares with Chinese.
_SCRIPT_LANGUAGES = (("[\u3040-\u30ff]", "ja"), ("[\uac00-\ud7af]", "ko"), ("[\u4e00-\u9fff]", "zh"), ("[\u0456\u0457\u0454\u0491]", "uk"), ("[\u0400-\u04ff]", "ru"), ("[\u0600-\u06ff]", "ar"), ("[\u0590-\u05ff]", "he"), ("[\u0370-\u03ff]{3}", "el"), ("[\u0900-\u097f]", "hi"), ("[\u0980-\u09ff]", "bn"), ("[\u0b80-\u0bff]", "ta"), ("[\u0c00-\u0c7f]", "te"), ("[\u0e00-\u0e7f]", "th"))


# Function words that English does not share ("die" and "was" would mislead).
_LANGUAGE_WORDS = {
    "de": frozenset("ist der das und nicht wer wie wo warum welche welcher ein eine einer von für wird sind wurde den dem zu mit auf".split()),
    "fr": frozenset("quelle quel quels est les la le des qui que où pourquoi comment une dans du de et sont pour avec qu".split()),
    "es": frozenset("cuál cual qué que es el la los las de del quién quien cómo como dónde donde cuándo por para una en y son".split()),
    "pt": frozenset("qual quais é o os do da dos das de quem como onde quando por para uma em são não foi que".split()),
    "it": frozenset("qual quale è il la lo gli del della dell di chi come dove quando perché una sono che nel".split()),
}


def _question_language(text: str) -> tuple[str, str]:
    """Return the question's language and the query for that language's Wikipedia."""
    for script, language in _SCRIPT_LANGUAGES:
        if re.search(script, text, re.I):
            return language, text
    words = re.findall(r"\w+", text.lower())
    counts = sorted(((len(known.intersection(words)), language) for language, known in _LANGUAGE_WORDS.items()), reverse=True)
    if counts[0][0] < 2 or counts[0][0] == counts[1][0]:
        return "en", text
    language = counts[0][1]
    kept = [word for word in re.findall(r"[\w-]+", text) if word.lower() not in _LANGUAGE_WORDS[language] and len(word) > 1]
    return language, " ".join(kept) or text


class WikipediaBranch(_Branch):
    name = "wikipedia_api"
    keywords = True

    def __init__(self, language: str | None = None) -> None:
        self.language = language  # None: the language the question is written in

    @staticmethod
    def _search_query(query: str) -> str:
        match = re.search(r"\b(?:capital|population|currency|flag)\s+(?:of\s+)?([A-Za-z][A-Za-z .'-]{1,60})", query, re.I)
        return f"{match.group(1).strip(' .?!')} capital" if match else query

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        language, words = (self.language, query) if self.language else _question_language(query)
        found = self._search_in(language, words, limit)
        return found if found or language == "en" else self._search_in("en", query, limit)

    def _search_in(self, language: str, query: str, limit: int) -> list[dict[str, str]]:
        site = f"https://{language}.wikipedia.org"
        payload = _json_get(site + "/w/api.php?" + urlencode({"action": "query", "list": "search", "srsearch": self._search_query(query) if language == "en" else query, "format": "json", "srlimit": min(limit, 10), "utf8": 1}))
        results = []
        for item in payload.get("query", {}).get("search", []) if isinstance(payload, dict) else []:
            if not isinstance(item, dict) or not item.get("pageid"):
                continue
            title = str(item.get("title") or "Wikipedia")
            results.append({"url": site + "/?curid=" + str(item["pageid"]), "title": title, "snippet": html_to_text(unescape(re.sub(r"</?span[^>]*>", "", str(item.get("snippet") or ""))))})
        return results[:limit]


class DBpediaBranch(_Branch):
    name = "dbpedia_sparql"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://lookup.dbpedia.org/api/search?" + urlencode({"query": query, "format": "JSON", "maxResults": min(limit, 10)}), headers={"Accept": "application/json"})
        results = []
        for item in payload.get("docs", []) if isinstance(payload, dict) else []:
            if isinstance(item, dict) and isinstance(item.get("resource"), str):
                results.append({"url": item["resource"], "title": str(item.get("label") or "DBpedia entity"), "snippet": str(item.get("comment") or "")[:500]})
        return results[:limit]


class OpenReviewBranch(_Branch):
    name = "openreview_net"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://api2.openreview.net/notes?" + urlencode({"content.title": query, "limit": min(limit, 10)}))
        results = []
        for item in payload.get("notes", []) if isinstance(payload, dict) else []:
            if isinstance(item, dict) and item.get("id"):
                content = item.get("content") or {}
                title = content.get("title", {}) if isinstance(content, dict) else {}
                title_value = title.get("value") if isinstance(title, dict) else title
                results.append({"url": f"https://openreview.net/forum?id={item['id']}", "title": str(title_value or "OpenReview paper"), "snippet": "OpenReview scholarly record"})
        return results[:limit]


class WaybackCDXBranch(_Branch):
    name = "wayback_cdx"

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        if not query.startswith(("http://", "https://")):
            return []
        payload = _json_get("https://web.archive.org/cdx/search/cdx?" + urlencode({"url": query, "output": "json", "filter": "statuscode:200", "fl": "timestamp,original,statuscode", "collapse": "digest", "limit": min(limit, 20)}))
        results = []
        for row in payload[1:] if isinstance(payload, list) and payload else []:
            if isinstance(row, list) and len(row) >= 2:
                timestamp, original = str(row[0]), str(row[1])
                results.append({"url": f"https://web.archive.org/web/{timestamp}/{original}", "title": f"Wayback snapshot {timestamp}", "snippet": f"Archived snapshot of {original}", "published_at": timestamp})
        return results[:limit]


class StackExchangeBranch(_Branch):
    """Stack Overflow questions, quoted with the best-voted answer."""

    name = "stack_exchange_network"
    keywords = True
    _api = "https://api.stackexchange.com/2.3/"

    def _items(self, path: str, **params: object) -> list[dict]:
        payload = _json_get(self._api + path + "?" + urlencode({"site": "stackoverflow", "order": "desc", **({"key": key} if (key := os.getenv("STACKEXCHANGE_API_KEY")) else {}), **params}))
        if not isinstance(payload, dict):
            return []
        if payload.get("backoff"):  # the API asks callers to wait this many seconds
            _COOLDOWNS.start("api.stackexchange.com", float(payload["backoff"]))
        return [item for item in payload.get("items") or [] if isinstance(item, dict)]

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        questions = [item for item in self._items("search/advanced", q=query, pagesize=min(limit, 20), sort="relevance") if isinstance(item.get("link"), str)][:limit]
        answers: dict[object, str] = {}
        answered = [str(item["question_id"]) for item in questions if item.get("answer_count") and item.get("question_id")][:4]
        if answered:
            try:
                for answer in self._items(f"questions/{';'.join(answered)}/answers", sort="votes", pagesize=20, filter="withbody"):
                    answers.setdefault(answer.get("question_id"), html_to_text(str(answer.get("body") or "")))
            except Exception:  # the questions are still useful without their answers
                pass
        results = []
        for item in questions:
            answer = answers.get(item.get("question_id"))
            if answers and not answer:
                continue  # an unanswered question is no evidence
            snippet = "Answer: " + relevant_excerpt(answer, query, 700)[0] if answer else "; ".join(str(tag) for tag in (item.get("tags") or [])[:8])
            results.append({"url": item["link"], "title": unescape(str(item.get("title") or "Stack Exchange question")), "snippet": snippet})
        return results


_STACK_SITES = {"stackoverflow.com": "stackoverflow", "superuser.com": "superuser", "serverfault.com": "serverfault", "askubuntu.com": "askubuntu", "mathoverflow.net": "mathoverflow.net"}


def stack_exchange_page(url: str) -> str | None:
    """Return a question and its best answers as HTML from the official API.

    The sites refuse programs on their pages and offer this API to them instead.
    """
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    site = _STACK_SITES.get(host) or (host.removesuffix(".stackexchange.com") if host.endswith(".stackexchange.com") else None)
    match = re.match(r"/(?:questions|q)/(\d+)(?:/|$)", parsed.path)
    if not site or not match:
        return None
    branch = StackExchangeBranch()
    questions = branch._items(f"questions/{match.group(1)}", site=site, filter="withbody")
    if not questions:
        return None
    question = questions[0]
    title = str(question.get("title") or "Stack Exchange question")  # the API returns titles as HTML
    answers = branch._items(f"questions/{match.group(1)}/answers", site=site, sort="votes", pagesize=5, filter="withbody") if question.get("answer_count") else []

    def author(item: dict) -> str:
        return str((item.get("owner") or {}).get("display_name") or "unknown")

    parts = [f"<html><head><title>{title}</title></head><body><main><h1>{title}</h1><p>Question by {author(question)}, score {int(question.get('score') or 0)}</p>{question.get('body') or ''}"]
    for answer in answers:
        accepted = ", accepted" if answer.get("is_accepted") else ""
        parts.append(f"<h2>Answer by {author(answer)}, score {int(answer.get('score') or 0)}{accepted}</h2>{answer.get('body') or ''}")
    return "".join(parts) + "</main></body></html>"


class AcademicBranch(_Branch):
    name = "academic_apis"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        results: list[dict[str, str]] = []
        try:
            payload = _json_get("https://api.openalex.org/works?" + urlencode({"search": query, "per-page": min(limit, 10), "select": "id,title,publication_year,primary_location"}))
            for item in payload.get("results", []) if isinstance(payload, dict) else []:
                location = item.get("primary_location") or {}
                source = location.get("source") or {}
                url = location.get("landing_page_url") or item.get("id")
                if isinstance(url, str) and url.startswith("http"):
                    results.append({"url": url, "title": str(item.get("title") or "Academic work"), "snippet": f"OpenAlex; year: {item.get('publication_year')}; venue: {source.get('display_name', '')}"})
        except Exception:
            pass
        try:
            payload = _json_get("https://api.semanticscholar.org/graph/v1/paper/search?" + urlencode({"query": query, "limit": min(limit, 10), "fields": "title,url,abstract,year"}))
            for item in payload.get("data", []) if isinstance(payload, dict) else []:
                url = item.get("url")
                if isinstance(url, str) and url.startswith("http"):
                    results.append({"url": url, "title": str(item.get("title") or "Semantic Scholar paper"), "snippet": f"{str(item.get('abstract') or '')[:300]} year: {item.get('year')}"})
        except Exception:
            pass
        return results[:limit]


class ArxivBranch(_Branch):
    name = "arxiv"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        return self._entries({"search_query": f"all:{query}", "start": 0, "max_results": min(limit, 10)})[:limit]

    @staticmethod
    def _entries(parameters: dict[str, object]) -> list[dict[str, str]]:
        root = _xml_get("http://export.arxiv.org/api/query?" + urlencode(parameters))
        results = []
        atom = "{http://www.w3.org/2005/Atom}"
        for entry in root.findall(atom + "entry"):
            link = entry.find(atom + "id")
            title = entry.find(atom + "title")
            summary = entry.find(atom + "summary")
            if link is not None and link.text:
                results.append({"url": link.text.strip(), "title": (title.text or "arXiv paper").strip() if title is not None else "arXiv paper", "snippet": (summary.text or "").strip()[:500] if summary is not None else ""})
        return results


class PubMedBranch(_Branch):
    name = "pubmed_eutilities"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        ids = _json_get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urlencode({"db": "pubmed", "term": query, "retmode": "json", "retmax": min(limit, 10)}))
        id_list = ids.get("esearchresult", {}).get("idlist", []) if isinstance(ids, dict) else []
        if not id_list:
            return []
        summary = _json_get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?" + urlencode({"db": "pubmed", "id": ",".join(id_list), "retmode": "json"}))
        results = []
        for pub_id in id_list:
            item = summary.get("result", {}).get(pub_id, {}) if isinstance(summary, dict) else {}
            results.append({"url": f"https://pubmed.ncbi.nlm.nih.gov/{pub_id}/", "title": str(item.get("title") or "PubMed article"), "snippet": str(item.get("sortpubdate") or "PubMed record")})
        return results[:limit]


class ProjectGutenbergBranch(_Branch):
    name = "project_gutenberg"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://gutendex.com/books?" + urlencode({"search": query, "page": 1}))
        results = []
        for item in payload.get("results", []) if isinstance(payload, dict) else []:
            if isinstance(item, dict) and item.get("id"):
                authors = ", ".join(str(author.get("name")) for author in item.get("authors", [])[:2] if isinstance(author, dict))
                results.append({"url": f"https://www.gutenberg.org/ebooks/{item['id']}", "title": str(item.get("title") or "Project Gutenberg book"), "snippet": authors})
        return results[:limit]


class YouTubeBranch(_Branch):
    """Find videos through the YouTube Data API, or through web search without a key."""

    name = "youtube"
    _intent = re.compile(r"\b(?:videos?|youtube|tutorials?|lectures?|talks?|watch|transcripts?|webinars?|podcasts?|demos?|trailers?|channels?|how to)\b", re.I)

    def __init__(self, api_key: str | None = None, always: bool = False) -> None:
        self.api_key = api_key
        self.always = always

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        if not self.always and not self._intent.search(query):
            return []
        if self.api_key:
            try:
                return self._api(query, limit)
            except Exception:  # quota or key problem: web search still finds videos
                pass
        return _public_web_search(query, min(limit, 10), freshness, ("youtube.com",))

    def _api(self, query: str, limit: int) -> list[dict[str, str]]:
        payload = _json_get("https://www.googleapis.com/youtube/v3/search?" + urlencode({"part": "snippet", "type": "video", "q": query, "maxResults": min(limit, 25)}), headers={"X-Goog-Api-Key": str(self.api_key)})
        results = []
        for item in payload.get("items", []) if isinstance(payload, dict) else []:
            video_id = (item.get("id") or {}).get("videoId")
            snippet = item.get("snippet") or {}
            if video_id:
                results.append({"url": f"https://www.youtube.com/watch?v={video_id}", "title": unescape(str(snippet.get("title") or "YouTube video")), "snippet": f"{snippet.get('channelTitle', '')}: {unescape(str(snippet.get('description') or ''))}", "published_at": str(snippet.get("publishedAt") or "")})
        return results


class RedditWebBranch(RedditJSONBranch):
    """Use Reddit's JSON search, or web search when Reddit refuses anonymous access."""

    _intent = re.compile(r"\b(?:reddit|opinions?|reviews?|experiences?|recommend\w*|best|worst|versus|vs|worth|forums?|discuss\w*|complain\w*|problems?|issues?|people)\b", re.I)

    def __init__(self, always: bool = False) -> None:
        self.always = always

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        try:
            return super().search(query, limit, freshness)
        except Exception:
            if not self.always and not self._intent.search(query):
                raise
            return _public_web_search(query, min(limit, 10), freshness, ("reddit.com",))


class HackerNewsBranch(_Branch):
    name = "hacker_news"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        params: dict[str, object] = {"query": query, "tags": "story", "hitsPerPage": min(limit, 10)}
        if freshness in {"day", "week", "month", "year"}:
            params["numericFilters"] = f"created_at_i>{int(time.time()) - {'day': 1, 'week': 7, 'month': 30, 'year': 365}[freshness] * 86_400}"
        payload = _json_get("https://hn.algolia.com/api/v1/search?" + urlencode(params))
        results = []
        for item in payload.get("hits", []) if isinstance(payload, dict) else []:
            url = item.get("url") or f"https://news.ycombinator.com/item?id={item.get('objectID')}"
            results.append({"url": str(url), "title": str(item.get("title") or "Hacker News story"), "snippet": f"{item.get('title') or ''} (Hacker News: {item.get('points') or 0} points, {item.get('num_comments') or 0} comments)", "published_at": str(item.get("created_at") or "")})
        return results[:limit]


class NewsBranch(_Branch):
    """Worldwide news articles indexed by the GDELT project."""

    name = "gdelt_news"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        span = {"day": "1d", "week": "1w", "month": "1m", "year": "3m"}.get(freshness or "", "1m")
        words = " ".join(word for word in re.findall(r"\w+", query) if len(word) > 2)
        if not words:
            return []
        payload = _json_get("https://api.gdeltproject.org/api/v2/doc/doc?" + urlencode({"query": words, "mode": "artlist", "format": "json", "maxrecords": min(limit, 25), "timespan": span, "sort": "hybridrel"}))
        results = []
        for item in payload.get("articles", []) if isinstance(payload, dict) else []:
            if isinstance(item, dict) and str(item.get("url", "")).startswith("http"):
                seen = str(item.get("seendate") or "")
                results.append({"url": item["url"], "title": str(item.get("title") or "News article"), "snippet": f"{item.get('title') or ''} ({item.get('domain', '')})", "published_at": f"{seen[:4]}-{seen[4:6]}-{seen[6:8]}" if seen[:8].isdigit() else ""})
        return results[:limit]


class CrossrefBranch(_Branch):
    name = "crossref"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://api.crossref.org/works?" + urlencode({"query": query, "rows": min(limit, 10), "select": "title,URL,abstract,container-title,issued"}))
        return self._works((payload.get("message") or {}).get("items", []) if isinstance(payload, dict) else [])[:limit]

    @staticmethod
    def _works(items: list[dict]) -> list[dict[str, str]]:
        results = []
        for item in items:
            title = " ".join(item.get("title") or [])
            if title and item.get("URL"):
                year = (((item.get("issued") or {}).get("date-parts") or [[None]])[0] or [None])[0]
                results.append({"url": str(item["URL"]), "title": html_to_text(title), "snippet": f"{html_to_text(str(item.get('abstract') or ''))[:400]} ({' '.join(item.get('container-title') or [])}, {year})"})
        return results


class PaperByIdBranch(_Branch):
    """The paper that a DOI or arXiv number in the question names."""

    name = "paper_by_id"
    _DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>]+")
    _ARXIV = re.compile(r"\barxiv(?:\.org/(?:abs|pdf)/|[:\s]\s*)(\d{4}\.\d{4,5})", re.I)

    @classmethod
    def matches(cls, query: str) -> bool:
        return bool(cls._DOI.search(query) or cls._ARXIV.search(query))

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        if arxiv := self._ARXIV.search(query):
            return ArxivBranch._entries({"id_list": arxiv.group(1)})[:1]
        doi = self._DOI.search(query)
        if not doi:
            return []
        name = doi.group(0).rstrip(".,;:?!'")
        if name.endswith(")") and name.count(")") > name.count("("):
            name = name[:-1]
        payload = _json_get("https://api.crossref.org/works/" + quote(name))
        return CrossrefBranch._works([payload.get("message") or {}] if isinstance(payload, dict) else [])


class EuropePMCBranch(_Branch):
    name = "europe_pmc"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urlencode({"query": query, "format": "json", "resultType": "core", "pageSize": min(limit, 10)}))
        results = []
        for item in (payload.get("resultList") or {}).get("result", []) if isinstance(payload, dict) else []:
            if item.get("id") and item.get("source"):
                results.append({"url": f"https://europepmc.org/article/{item['source']}/{item['id']}", "title": html_to_text(str(item.get("title") or "Article")), "snippet": html_to_text(str(item.get("abstractText") or ""))[:500], "published_at": str(item.get("firstPublicationDate") or "")})
        return results[:limit]


class InternetArchiveBranch(_Branch):
    """Books, films, audio, and software held by the Internet Archive."""

    name = "internet_archive"
    keywords = True

    def __init__(self, media_type: str | None = None) -> None:
        self.media_type = media_type

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        # Full-text matches are mostly transcripts that mention the words, so
        # titles are searched and the most used items come first.
        words = "title:(" + " AND ".join(re.findall(r"\w+", query)) + ")" + (f" AND mediatype:{self.media_type}" if self.media_type else "")
        payload = _json_get("https://archive.org/advancedsearch.php?" + urlencode([("q", words), ("rows", min(limit, 10)), ("output", "json"), ("sort[]", "downloads desc"), *(("fl[]", name) for name in ("identifier", "title", "description", "mediatype", "date"))]))
        results = []
        for item in (payload.get("response") or {}).get("docs", []) if isinstance(payload, dict) else []:
            description = item.get("description") or ""
            description = " ".join(description) if isinstance(description, list) else str(description)
            results.append({"url": f"https://archive.org/details/{item.get('identifier')}", "title": str(item.get("title") or item.get("identifier")), "snippet": f"{item.get('mediatype', 'item')}: {html_to_text(description)[:400]}", "published_at": str(item.get("date") or "")[:10]})
        return results[:limit]


class SharedVideoBranch(HackerNewsBranch):
    """YouTube videos that people shared on Hacker News; needs no key."""

    name = "shared_videos"

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        hosts = {"youtube.com", "www.youtube.com", "youtu.be", "m.youtube.com"}
        return [item for item in super().search(f"youtube.com {query}", 10, freshness) if urlparse(item["url"]).hostname in hosts][:limit]


class PeerTubeBranch(_Branch):
    """Videos on the federated PeerTube network, through its public index."""

    name = "peertube"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://sepiasearch.org/api/v1/search/videos?" + urlencode({"search": query, "count": min(limit, 10), "nsfw": "false"}))
        results = []
        for item in payload.get("data", []) if isinstance(payload, dict) else []:
            if str(item.get("url", "")).startswith("https://"):
                channel = (item.get("channel") or {}).get("displayName") or ""
                results.append({"url": item["url"], "title": str(item.get("name") or "Video"), "snippet": f"{channel}: {item.get('description') or ''}"[:500], "published_at": str(item.get("publishedAt") or "")})
        return results[:limit]


class NpmBranch(_Branch):
    name = "npm_registry"
    keywords = True

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        payload = _json_get("https://registry.npmjs.org/-/v1/search?" + urlencode({"text": query, "size": min(limit, 10)}))
        packages = [item.get("package") or {} for item in payload.get("objects", [])] if isinstance(payload, dict) else []
        return [{"url": f"https://www.npmjs.com/package/{item['name']}", "title": str(item["name"]), "snippet": f"{item.get('description') or ''} (version {item.get('version')})", "published_at": str(item.get("date") or "")} for item in packages if item.get("name")][:limit]


class WebBranch(_Branch):
    name = "general_web_search"

    def __init__(self, sites: tuple[str, ...] = (), suffix: str = "") -> None:
        self.sites = sites
        self.suffix = suffix
        self.scope = (sites, suffix)

    def search(self, query: str, limit: int = 5, freshness: str | None = None) -> list[dict[str, str]]:
        results = _public_web_search(f"{query} {self.suffix}".strip(), limit, freshness, self.sites)
        if self.suffix == "filetype:pdf":  # some search APIs ignore the operator
            results = sorted(results, key=lambda item: not re.search(r"\.pdf$|/pdf/", urlparse(item["url"]).path, re.I))
        return results


_SITE_FILTER = re.compile(r"(?<![^\s(])site:(?:https?://)?(?:\*\.|www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)[^\s)]*", re.I)
_PDF_ONLY = re.compile(r"(?<!\S)filetype:pdf(?!\S)", re.I)
_SITE_SOURCES = {"web", "documents", "news", "discussion"}
_TECHNICAL = re.compile(r"\b\w*(?:Error|Exception)\b|\bE[A-Z]{4,}\b|\w::\w|\w\(\)|__\w+__|\b(?:traceback|segfault|stack ?trace|undefined)\b")


def _site_branches(sites: tuple[str, ...], github: _Branch | None) -> list[tuple[str, _Branch]]:
    """Official search APIs of the sites that have one, for when web search does not answer."""
    found: list[tuple[str, _Branch]] = []
    for site in sites:
        if site == "wikipedia.org" or site.endswith(".wikipedia.org"):
            language = site.removesuffix("wikipedia.org").rstrip(".")
            found.append((site, WikipediaBranch(language if language.isalpha() else None)))
        elif site == "stackoverflow.com":
            found.append((site, StackExchangeBranch()))
        elif site == "arxiv.org":
            found.append((site, ArxivBranch()))
        elif site == "github.com" and github is not None:
            found.append((site, github))
    return found


SEARCH_SOURCES = ("web", "video", "news", "papers", "code", "discussion", "documents", "books", "archive")


def _on_site(url: str, site: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == site or host.endswith("." + site)


class BranchSearchProvider:
    """Run mode-specific branches concurrently and merge duplicate URLs."""
    supports_mode_search = True

    def __init__(self, primary, branches: dict[str, list[_Branch]] | None = None, timeout: float = 8.0) -> None:
        self.primary = primary
        self.branches = branches or {}
        self.timeout = timeout
        self.patience_seconds = 2.5
        self.last_metadata: dict[str, object] = {}
        self.sources: dict[str, list[_Branch]] = {}
        self._recent: dict[tuple, tuple[float, list[dict[str, str]]]] = {}

    def web_status(self) -> str | None:
        status = getattr(self.primary, "status", None)
        return status() if callable(status) else None

    def describe_web(self) -> str:
        describe = getattr(self.primary, "describe", None)
        return describe() if callable(describe) else self.web_status() or "available"

    def search_source(self, source: str, query: str, limit: int = 8, freshness: str | None = None, sites: tuple[str, ...] = ()) -> dict[str, object]:
        """Search one kind of source, taking results from its branches in turn."""
        from concurrent.futures import ThreadPoolExecutor

        if source not in SEARCH_SOURCES:
            raise ValueError("source must be one of: " + ", ".join(SEARCH_SOURCES))
        if freshness == "any":
            freshness = None
        if freshness not in {None, "day", "week", "month", "year"}:
            raise ValueError("freshness must be day, week, month, year, or any")
        if source == "web" and _PDF_ONLY.search(query):
            source, query = "documents", " ".join(_PDF_ONLY.sub(" ", query).split()) or query
        if source in _SITE_SOURCES and (named := _SITE_FILTER.findall(query)):
            # Search APIs take sites as a parameter; most ignore this operator.
            remaining = " ".join(re.sub(r"\(\s*(?:OR\s*)*\)|\bOR\s*$|^\s*OR\b", " ", _SITE_FILTER.sub(" ", query)).split())
            sites = tuple(dict.fromkeys([*sites, *(name.lower() for name in named)]))[:5]
            query = remaining or query
        if sites and source not in _SITE_SOURCES:
            raise ValueError("sites can only be combined with source " + ", ".join(sorted(_SITE_SOURCES)))
        branches = self.sources.get(source) or [WebBranch()]
        if sites:
            branches = [WebBranch(sites, {"documents": "filetype:pdf", "news": "news"}.get(source, ""))]
        elif source in {"web", "papers"} and PaperByIdBranch.matches(query):
            branches = [PaperByIdBranch(), *branches]
        failures: dict[str, str] = {}

        def run(branch: _Branch) -> list[dict[str, str]]:
            try:
                return self._run_branch(branch, query, limit, freshness)
            except Exception as error:
                failures[branch.name] = str(error) if isinstance(error, SearchProviderError) else type(error).__name__
                return []

        with ThreadPoolExecutor(max_workers=len(branches)) as pool:
            groups = list(pool.map(run, branches))
        if source == "web" and not sites and not any(groups):
            # Without a general engine, these still answer many questions.
            technical = [StackExchangeBranch()] if _TECHNICAL.search(query) else []
            groups = [run(branch) for branch in (*technical, WikipediaBranch(), HackerNewsBranch())]
        elif source in {"web", "discussion"} and sites and not any(groups):
            github = next((branch for branch in self.sources.get("code", []) if branch.name == "github_api"), None)
            groups = [[item for item in run(branch) if _on_site(item["url"], site)] for site, branch in _site_branches(sites, github)]
        results: list[dict[str, str]] = []
        seen: set[str] = set()
        for position in range(limit):
            for group in groups:
                if position < len(group) and group[position]["url"] not in seen and len(results) < limit:
                    seen.add(group[position]["url"])
                    results.append(group[position])
        if any(isinstance(branch, (WebBranch, YouTubeBranch, RedditWebBranch)) for branch in branches) and (status := self.web_status()):
            failures["web"] = status
        return {"results": results, "failures": failures}

    def _run_branch(self, branch: _Branch, query: str, limit: int, freshness: str | None) -> list[dict[str, str]]:
        """Run one branch, reusing its answer to the same question for ten minutes."""
        text = search_keywords(query) if getattr(branch, "keywords", False) else query
        # An address may be reused by the next short-lived branch, so a branch limited to sites names them.
        key = (branch.name, getattr(branch, "scope", None) or id(branch), text, limit, freshness)
        cached = self._recent.get(key)
        if cached and cached[0] > time.monotonic():
            return [dict(item) for item in cached[1]]
        waiting = _COOLDOWNS.remaining("branch:" + branch.name)
        if waiting > 0:
            raise SearchProviderError(f"{branch.name} refused an earlier request; paused for {int(waiting)}s")
        try:
            results = branch.search(text, limit, freshness) or []
        except SearchProviderError as error:
            if delay := refusal_delay(error):
                _COOLDOWNS.start("branch:" + branch.name, delay)
            raise
        if results:
            if len(self._recent) > 256:
                self._recent.clear()
            self._recent[key] = (time.monotonic() + 600.0, [dict(item) for item in results if isinstance(item, dict)])
        return results

    def search(self, query: str, limit: int = 10, freshness: str | None = None) -> list[dict[str, str]]:
        return self.search_many([query], mode="focus", limit=limit, freshness=freshness)

    def search_many(self, queries: list[str], mode: str, limit: int = 10, freshness: str | None = None) -> list[dict[str, str]]:
        from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

        selected = list(self.branches.get(mode, self.branches.get("focus", [])))
        jobs: list[tuple[str, Callable[[], list[dict[str, str]]]]] = []
        for query in queries:
            jobs.append(("primary", lambda query=query: self.primary.search(query, limit, freshness)))
        # Wording variants only help general search; asking every specialised API
        # each variant multiplied the traffic and led to rate limiting.
        for branch in selected if queries else []:
            jobs.append((branch.name, lambda branch=branch: self._run_branch(branch, queries[0], limit, freshness)))
        merged: dict[str, dict[str, str]] = {}
        branch_counts: dict[str, int] = {}
        failures: dict[str, str] = {}
        priority = {"quick_fact_apis": 0, "official_documentation": 1, "primary": 2, "wikipedia_api": 3, "wikidata": 4, "dbpedia_sparql": 5, "academic_apis": 6, "arxiv": 7, "pubmed_eutilities": 8, "openreview_net": 9, "stack_exchange_network": 10, "project_gutenberg": 11, "wayback_cdx": 12, "general_web_search": 13, "github_api": 14, "reddit_json": 15, "duckduckgo_instant_answer": 16}
        pool = ThreadPoolExecutor(max_workers=min(16, max(1, len(jobs))))
        futures = {pool.submit(job): name for name, job in jobs}
        started = time.monotonic()
        pending = set(futures)
        while pending:
            # One slow source must not hold up an answer the others already support.
            waited = time.monotonic() - started
            # General web results usually answer the question; without them the other sources matter more.
            web_results = max(branch_counts.get("primary", 0), branch_counts.get("general_web_search", 0))
            answered = web_results >= 5
            patience = self.patience_seconds * (0.5 if answered else 1.0)
            enough = (answered or len(merged) >= limit) and waited >= patience
            finished, pending = wait(pending, timeout=0 if enough else max(0.05, patience - waited) if waited < patience else 0.25, return_when=FIRST_COMPLETED)
            if enough and not finished:
                failures.update({futures[future]: "too slow" for future in pending})
                break
            for future in finished:
                name = futures[future]
                try:
                    items = future.result() or []
                    branch_counts[name] = branch_counts.get(name, 0) + len(items)
                    for item in items:
                        if not isinstance(item, dict) or not isinstance(item.get("url"), str):
                            continue
                        url = item["url"]
                        candidate = {"url": url, "title": str(item.get("title", "")), "snippet": str(item.get("snippet", "")), "_branch": name}
                        for key in ("published_at", "content_type"):
                            if item.get(key):
                                candidate[key] = str(item[key])
                        if url not in merged:
                            merged[url] = candidate
                        else:
                            current = merged[url]
                            if priority.get(name, 50) < priority.get(str(current.get("_branch", "")), 50):
                                current["_branch"] = name
                                current["title"] = candidate["title"] or current.get("title", "")
                                for key in ("published_at", "content_type"):
                                    if candidate.get(key):
                                        current[key] = candidate[key]
                            if len(candidate.get("snippet", "")) > len(current.get("snippet", "")):
                                current["snippet"] = candidate["snippet"]
                            for key in ("published_at", "content_type"):
                                if candidate.get(key) and not current.get(key):
                                    current[key] = candidate[key]
                except Exception as error:
                    failures[name] = type(error).__name__
        pool.shutdown(wait=False, cancel_futures=True)
        ordered = sorted(merged.values(), key=lambda item: (priority.get(str(item.get("_branch", "")), 50), -len(str(item.get("snippet", ""))), str(item.get("url", ""))))
        for item in ordered:
            item.pop("_branch", None)
        self.last_metadata = {"queries": queries, "branches": sorted({name for name, _ in jobs}), "branch_counts": branch_counts, "failures": failures, "deduped_count": len(merged), "selected_branch_order": [str(item.get("url")) for item in ordered[: max(1, min(int(limit) * max(1, len(queries)), 100))]]}
        return ordered[: max(1, min(int(limit) * max(1, len(queries)), 100))]


def build_mode_search_provider(primary, secret_provider=None) -> BranchSearchProvider:
    """Build the default public branch graph around the existing primary provider."""
    from .search import GitHubRepositorySearchProvider

    github = GitHubRepositorySearchProvider()
    youtube_key = optional_secret(secret_provider, "YOUTUBE_API_KEY") if secret_provider is not None else None
    youtube, reddit, hacker_news = YouTubeBranch(youtube_key), RedditWebBranch(), HackerNewsBranch()
    base = [OfficialDocumentationBranch(), github, DuckDuckGoInstantAnswerBranch(), WikidataBranch(), QuickFactBranch(), youtube]
    academic = [AcademicBranch(), ArxivBranch(), PubMedBranch(), CrossrefBranch(), EuropePMCBranch()]
    books = [ProjectGutenbergBranch(), InternetArchiveBranch("texts")]
    focus = base + [WikipediaBranch(), reddit, StackExchangeBranch()]
    provider = BranchSearchProvider(primary, {
        "flash": base + [reddit],
        "focus": focus,
        "dive": focus + [hacker_news, *academic, OpenReviewBranch(), DBpediaBranch(), ProjectGutenbergBranch()],
        "monitor": focus + [WaybackCDXBranch()],
    })
    provider.sources = {
        "web": [WebBranch()],
        "video": [YouTubeBranch(youtube_key, always=True), SharedVideoBranch(), PeerTubeBranch(), InternetArchiveBranch("movies")],
        "news": [NewsBranch(), WebBranch(suffix="news"), hacker_news],
        "papers": academic,
        "code": [github, StackExchangeBranch(), NpmBranch()],
        "discussion": [RedditWebBranch(always=True), hacker_news, StackExchangeBranch()],
        "documents": [WebBranch(suffix="filetype:pdf"), ArxivBranch()],
        "books": books,
        "archive": [InternetArchiveBranch(), WaybackCDXBranch()],
    }
    return provider
