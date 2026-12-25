"""Deterministic source ranking for the Phase 0/1 evidence pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from urllib.parse import urlparse

from .compaction import query_terms, relevance
from .models import Source
from .plugins import PluginRegistry
from .quality import host_matches, is_official_intent, official_target_hosts


@dataclass
class RankedSource:
    source: Source
    score: float
    include: bool = True


_OFFICIAL_DOCUMENTATION_HOSTS = {
    "platform.claude.com", "docs.claude.com", "anthropic.com",
    "platform.openai.com", "developers.openai.com", "openai.github.io", "openai.com",
    "google.github.io", "ai.google.dev", "adk.dev",
    "langchain-ai.github.io", "python.langchain.com", "docs.langchain.com", "langchain.com",
    "microsoft.github.io", "modelcontextprotocol.io", "docs.github.com", "docs.python.org",
}


# Sources this much less relevant than the best one are noise next to it.
_RELEVANCE_CUTOFF = 0.45


def _recency(source: Source) -> float:
    if not source.published_at:
        return 0.5
    try:
        published = datetime.fromisoformat(source.published_at.replace("Z", "+00:00"))
        age_days = max(0.0, (datetime.now(timezone.utc) - published).total_seconds() / 86_400)
    except (TypeError, ValueError):
        return 0.35
    if age_days <= 1:
        return 1.0
    if age_days <= 7:
        return 0.85
    if age_days <= 30:
        return 0.70
    if age_days <= 365:
        return 0.50
    return 0.25


def _content_type_fit(source: Source) -> float:
    if not source.content_type:
        return 0.5
    normalized = source.content_type.lower()
    return 1.0 if normalized in {"text/html", "application/xhtml+xml", "text/plain", "application/pdf"} else 0.4


def rank(
    sources: list[Source],
    task_context: str,
    source_biases: dict[str, dict] | None = None,
    plugins: PluginRegistry | None = None,
    org_id: str = "development",
    pinned: set[str] | frozenset[str] = frozenset(),
) -> list[RankedSource]:
    """Rank sources deterministically and retain low-scoring evidence for inspection."""
    hosts = [(urlparse(source.url).hostname or "").removeprefix("www.") for source in sources]
    asked = query_terms(task_context)
    # What a source says beyond the words of the question.
    statements = [query_terms(f"{source.title} {source.snippet}") - asked for source in sources]

    documents = [(source.title, f"{source.snippet} {source.url}") for source in sources]
    relevances = relevance(task_context, documents) if query_terms(task_context) else [0.5] * len(sources)
    best = max(relevances, default=0.0)
    ranked: list[RankedSource] = []
    for source, relevant, host, statement in zip(sources, relevances, hosts, statements, strict=True):
        # Only other sites that share several details support a source; more pages of one site do not.
        supporters = {other for other, words in zip(hosts, statements, strict=True) if other != host and len(statement & words) >= 3}
        corroboration = min(1.0, len(supporters) * 0.05)
        extraction_confidence = source.extraction_confidence if source.extraction_confidence is not None else 0.5
        score = (
            0.35 * source.trust_score
            + 0.35 * relevant
            + 0.10 * corroboration
            + 0.10 * _recency(source)
            + 0.05 * _content_type_fit(source)
            + 0.05 * max(0.0, min(1.0, extraction_confidence))
        )
        documentation_query = is_official_intent(task_context)
        hostname = urlparse(source.url).hostname.lower().rstrip(".") if urlparse(source.url).hostname else ""
        if documentation_query and (hostname in _OFFICIAL_DOCUMENTATION_HOSTS or any(hostname.endswith("." + host) for host in _OFFICIAL_DOCUMENTATION_HOSTS)):
            score += 0.15
        target_hosts = official_target_hosts(task_context)
        if target_hosts:
            if host_matches(source.url, target_hosts):
                score += 0.28
            else:
                score -= 0.08
        factual_query = bool(re.search(r"\b(?:capital|population|currency|flag)\b|\bwho is\b|\bwhat is\b", task_context.lower()))
        if factual_query:
            factual_text = f"{source.title} {source.snippet}"
            answer_bearing = bool(re.search(r"\b(?:capital|population|currency|flag)\b.{0,120}\b(?:is|was|are|equals|stands at)\b", factual_text, re.IGNORECASE))
            if answer_bearing:
                score += 0.18
            if source.content_type == "application/json":
                score += 0.15
            if urlparse(source.url).netloc.lower().endswith(("wikipedia.org", "wikidata.org", "restcountries.com")):
                score += 0.05
            if urlparse(source.url).netloc.lower() in {"github.com", "www.github.com"}:
                score -= 0.12
        bias = (source_biases or {}).get(source.id, {})
        haystack = f"{source.title} {source.snippet} {source.url}".lower()
        boosts = bias.get("boost", []) if isinstance(bias, dict) else []
        penalties = bias.get("penalize", []) if isinstance(bias, dict) else []
        score += min(0.15, 0.05 * sum(str(term).lower() in haystack for term in boosts))
        score -= min(0.15, 0.05 * sum(str(term).lower() in haystack for term in penalties))
        score = plugins.ranker_scores(org_id, source, task_context, score) if plugins is not None else score
        score = round(min(1.0, max(0.0, score)), 4)
        ranked.append(RankedSource(source=source, score=score, include=score >= 0.25 and (source.id in pinned or relevant >= best * _RELEVANCE_CUTOFF)))
    ranked.sort(key=lambda item: item.score, reverse=True)
    return ranked
