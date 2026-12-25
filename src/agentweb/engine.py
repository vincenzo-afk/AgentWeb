"""Phase 0/1 orchestration for grounded research and page monitoring."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from copy import deepcopy
from dataclasses import replace
import uuid
from typing import Any
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from .adaptive import ResearchPolicy, evidence_state, follow_up_queries, should_continue
from .alerting import DeliveryResult, send_webhook
from .auth import KeyStore
from .browser import BrowserEngine
from .browser_sessions import BrowserSessionStore
from .crawler import Crawler
from .credentials import BrowserCredentialStore
from .connectors import ConnectorRegistry
from .compaction import matched_terms, missing_words, query_terms, relevance, relevant_excerpt, respelled
from .fetch import FetchResult, extract_metadata, fetch_url, find_urls, github_raw_url, html_to_text, refresh_target, validate_url
from .graph import GraphStore
from .learning import LearningStore
from .memory import MemoryStore
from .maintenance import purge_retention
from .metrics import MetricStore, MetricsRegistry, PostgresMetricStore
from .model_router import ModelRouter
from .models import Monitor, SolveResponse, Source, utc_now
from .normalizer import normalize
from .synthesis import synthesize
from .parser import ParsedDocument, extract_caption_text, media_text, parse
from .planner import Plan, PlanStore, Planner
from .plugins import PluginRegistry, plugin_registry
from .skills import registered_skills
from .quality import factual_gate, host_matches, official_target_hosts
from .ranking import rank
from .router import Router
from .redaction import redact_text, redact_url
from .rdbms import PostgresDistributedQueue
from .scheduler import Scheduler
from .search import SearchProvider, build_search_provider, search
from .secrets import SecretProvider, build_provider
from .trace import Span, TraceStore
from .trust_engine import TrustEngine
from .version import __version__
from .workflows import WorkflowStore

_MISSING_FIELD = object()


class AgentWebEngine:
    def __init__(
        self,
        memory: MemoryStore | None = None,
        secret_provider: SecretProvider | None = None,
        search_provider: SearchProvider | None = None,
        queue_coordinator: object | None = None,
    ) -> None:
        self.memory = memory or MemoryStore()
        self.graph = GraphStore(self.memory.path)
        self.workflows = WorkflowStore(self.memory.path, self._run_workflow, self._enqueue_workflow_run)
        self.learning = LearningStore(self.memory.path)
        self.queue_coordinator = queue_coordinator
        metric_backend = (
            PostgresMetricStore(queue_coordinator)
            if isinstance(queue_coordinator, PostgresDistributedQueue)
            else MetricStore(self.memory.path)
        )
        self.metrics = MetricsRegistry(metric_backend)
        self.secret_provider = secret_provider or build_provider()
        self.credentials = BrowserCredentialStore(self.memory.path, self.secret_provider)
        self.session_states = BrowserSessionStore(self.memory.path, self.secret_provider)
        self.search_provider = search_provider or build_search_provider(self.secret_provider)
        self.model_router = ModelRouter()
        self.plugins = PluginRegistry(plugin_registry().list())  # what register_plugin() collected at startup
        self.planner = Planner(registered_skills(), plugins=self.plugins)
        self.connectors = ConnectorRegistry()
        self.router = Router(self.connectors, self.plugins)
        self.plans = PlanStore()
        self.traces = TraceStore(self.memory.path)
        self.audit_store = KeyStore(self.memory.path)
        self.trust_engine = TrustEngine(
            blocked_domains={domain.strip() for domain in os.getenv("AGENTWEB_BLOCKED_DOMAINS", "").split(",") if domain.strip()}
        )
        self.crawler = Crawler(self.trust_engine, memory=self.memory, coordinator=queue_coordinator)
        self.browser = BrowserEngine(self.trust_engine)
        self.scheduler = Scheduler(self.memory, self.check_monitor, webhook_sender=self._deliver_webhook, retention_runner=self.run_retention, workflow_runner=self.workflows.execute_queued_run, coordinator=queue_coordinator)

    @staticmethod
    def _trust_score(url: str, title: str = "") -> float:
        host = urlparse(url).netloc.lower().split(":", 1)[0]
        score = 0.55
        if host.endswith(".gov") or host.endswith(".edu"):
            score += 0.30
        elif host.endswith(".org"):
            score += 0.10
        if title:
            score += 0.05
        if url.startswith("https://"):
            score += 0.05
        return round(min(score, 0.99), 2)

    @staticmethod
    def _source_id(url: str) -> str:
        return "src_" + uuid.uuid5(uuid.NAMESPACE_URL, url).hex[:12]

    @staticmethod
    def _plan_summary(plan, tool_calls: list) -> dict[str, object]:
        return {
            "id": plan.id,
            "intent": plan.intent,
            "estimated_mode": plan.estimated_mode,
            "skill": plan.skill,
            "steps": [{"type": step.type} for step in plan.steps],
            "routed_tools": [call.tool for call in tool_calls],
        }

    @staticmethod
    def _structured_projection(parsed: object, text: str) -> dict[str, object]:
        return {
            "title": getattr(parsed, "title", ""),
            "text": text,
            "links": list(getattr(parsed, "links", []) or []),
            "tables": [table[:40] for table in (getattr(parsed, "tables", []) or [])[:5]],
            "entities": list((getattr(parsed, "entities", []) or [])[:30]),
            "data": getattr(parsed, "data", None),
        }

    @staticmethod
    def _span(component: str, operation: str, started: float, status: str, input_summary: str, output_summary: str) -> Span:
        return Span(
            component=component,
            operation=operation,
            start_time=started,
            end_time=time.time(),
            status=status,
            input_summary=redact_text(input_summary),
            output_summary=redact_text(output_summary),
        )

    @staticmethod
    def _reuse_window(task: str) -> int:
        lowered = task.lower()
        if any(term in lowered for term in ("price", "cost", "stock", "availability", "available", "sale")):
            return 3_600
        if any(term in lowered for term in ("latest", "today", "current", "breaking")):
            return 900
        if any(term in lowered for term in ("history", "historical", "background")):
            return 7 * 86_400
        return 86_400

    @staticmethod
    def _snippet(text: str, task: str | None, title: str = "") -> tuple[str, bool]:
        """Quote the passage that answers the task instead of the page's navigation."""
        return relevant_excerpt(text, task, 700, title) if task else (text[:240], False)

    @staticmethod
    def _document_text(parsed: ParsedDocument, body: str) -> str:
        return parsed.text or ("" if parsed.binary else html_to_text(body))

    @staticmethod
    def _unique_sources(sources: list[Source]) -> list[Source]:
        """Merge the same page reached through redirects, fragments, or tracking parameters."""
        unique: dict[str, Source] = {}
        for source in sources:
            parsed = urlparse(source.url)
            query = "&".join(part for part in parsed.query.split("&") if part and not part.startswith(("utm_", "gclid=", "fbclid=")))
            key = f"{parsed.scheme}://{parsed.netloc.lower()}{parsed.path.rstrip('/')}?{query}" if parsed.scheme in {"http", "https"} else source.url
            current = unique.get(key)
            if current is None or (source.extraction_confidence or 0.0) > (current.extraction_confidence or 0.0):
                unique[key] = source
        return list(unique.values())

    @staticmethod
    def _on_topic(task: str, sources: list[Source], pinned: set[str]) -> list[Source]:
        """Drop search noise; keep everything when no source shares a term with the task."""
        terms = query_terms(task)
        if not terms:
            return sources
        needed = 1 if len(terms) <= 2 else min(3, max(2, round(len(terms) * 0.34)))
        scores = [
            needed if source.id in pinned else matched_terms(terms, f"{source.title} {source.snippet} {source.url}")
            for source in sources
        ]
        for threshold in (needed, 1):
            kept = [source for source, score in zip(sources, scores) if score >= threshold]
            if kept:
                return kept
        return sources

    @staticmethod
    def _fetch_most(fetch, candidates: list[Source], workers: int, patience_seconds: float = 2.5, limit_seconds: float = 6.0) -> list[tuple[Source, Source | None]]:
        """Fetch pages together; once most have finished, a slow one keeps its search snippet."""
        from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

        pool = ThreadPoolExecutor(max_workers=workers)
        futures = [pool.submit(fetch, candidate) for candidate in candidates]
        started = time.monotonic()
        pending = set(futures)
        while pending:
            waited = time.monotonic() - started
            # Every page has a snippet to fall back on, so refusals count as finished too.
            if waited >= limit_seconds or (waited >= patience_seconds and len(pending) * 2 < len(futures)):
                break
            _, pending = wait(pending, timeout=max(0.05, (patience_seconds if waited < patience_seconds else limit_seconds) - waited), return_when=FIRST_COMPLETED)
        pool.shutdown(wait=False, cancel_futures=True)
        return [(candidate, None) if future in pending else future.result() for candidate, future in zip(candidates, futures, strict=True)]

    def _source_from_snapshot(self, snapshot: dict[str, str], task: str | None = None) -> Source | None:
        content = snapshot.get("content", "")
        surface = self.trust_engine.should_surface(content)
        if not surface.allowed:
            return None
        return Source(
            id=self._source_id(snapshot["target"]),
            url=snapshot["target"],
            title="",
            snippet=self._snippet(content, task)[0],
            trust_score=self._trust_score(snapshot["target"]),
            content_type="text/plain",
            extraction_confidence=0.70,
        )

    @staticmethod
    def _youtube_media(parsed_media: dict | None) -> dict[str, object] | None:
        if not isinstance(parsed_media, dict):
            return None
        media = deepcopy(parsed_media)
        tracks = media.get("caption_tracks") if isinstance(media.get("caption_tracks"), list) else []
        if tracks:
            media["caption_tracks"] = tracks[:10]
        return media or None

    @staticmethod
    def _youtube_oembed(url: str) -> dict[str, object] | None:
        host = urlparse(url).netloc.lower().split(":", 1)[0]
        if host not in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"}:
            return None
        endpoints = [
            "https://www.youtube.com/oembed?" + urlencode({"url": url, "format": "json"}),
            "https://noembed.com/embed?" + urlencode({"url": url}),
        ]
        for endpoint in endpoints:
            try:
                request = Request(endpoint, headers={"Accept": "application/json", "User-Agent": f"AgentWeb/{__version__}"})
                with urlopen(request, timeout=8.0) as response:
                    payload = json.loads(response.read(200_000).decode("utf-8", errors="replace"))
                if isinstance(payload, dict) and (payload.get("title") or payload.get("html")):
                    media = {"video_url": url, "metadata_source": "youtube_oembed"}
                    for key in ("title", "author_name", "author_url", "thumbnail_url", "provider_name", "provider_url", "width", "height", "type"):
                        if payload.get(key) is not None:
                            media[key] = payload[key]
                    return media
            except Exception:
                continue
        return None

    def _enrich_media(self, parsed_media: dict | None, url: str | None = None) -> dict[str, object] | None:
        media = self._youtube_media(parsed_media)
        if not media and url:
            media = self._youtube_oembed(url)
        if not media:
            return None
        tracks = media.get("caption_tracks") if isinstance(media.get("caption_tracks"), list) else []
        if tracks and not media.get("transcript"):
            for track in tracks[:3]:
                caption_url = track.get("base_url") if isinstance(track, dict) else None
                if not isinstance(caption_url, str) or not caption_url.startswith(("http://", "https://")):
                    continue
                try:
                    caption_result = fetch_url(caption_url, timeout=8.0, trust_engine=self.trust_engine, max_attempts=2)
                    transcript = extract_caption_text(caption_result.body) if caption_result.body else ""
                    if transcript:
                        media["transcript"] = transcript
                        media["transcript_language"] = track.get("language_code") if isinstance(track, dict) else None
                        break
                    if not caption_result.error:
                        break  # an empty reply means captions are withheld; other tracks behave the same
                except Exception:
                    continue
        return media

    @staticmethod
    def _evidence_segments(text: str) -> dict[str, str]:
        sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]
        facet_terms = {
            "version_release": ("version", "release", "changelog", "latest", "released", "v0.", "v1."),
            "architecture": ("architecture", "agent loop", "graph", "workflow", "runtime", "event-driven", "orchestration"),
            "tools": ("tool", "function calling", "function tool", "built-in tools", "tool wrapper", "extensions"),
            "mcp": ("model context protocol", "mcp", "mcpworkbench", "mcp server", "mcp client"),
            "state": ("memory", "context management", "session", "state", "checkpoint", "resume", "persistence"),
            "multi_agent": ("multi-agent", "multi agent", "subagent", "subagents", "handoff", "agentchat", "agents as tools"),
            "deployment": ("deploy", "deployment", "cloud", "vertex", "sandbox", "container", "docker", "platform", "managed"),
            "limitations": ("limitation", "requires", "only", "experimental", "deprecated", "not supported", "terms"),
            "licensing": ("license", "licence", "mit", "apache", "bsd", "commercial terms", "terms of service"),
        }
        segments: dict[str, str] = {}
        lowered_sentences = [(sentence, sentence.lower()) for sentence in sentences]
        for facet, terms in facet_terms.items():
            matches = [sentence for sentence, lowered in lowered_sentences if any(term in lowered for term in terms)]
            if matches:
                segments[facet] = " ".join(matches[:3])[:1_500]
        return segments

    def _source_from_url(self, url: str, org_id: str = "development", extraction_hints: dict | None = None, task: str | None = None, fallback: Source | None = None) -> Source | None:
        decision = self.trust_engine.should_fetch(url)
        if not decision.allowed:
            return None
        result = self._fetch_page(url) if fallback is None else fetch_url(url, trust_engine=self.trust_engine)
        if result.error and not result.body and not result.raw:
            media = self._enrich_media(None, url)
            if not media:
                return None
            title = str(media.get("title") or media.get("author_name") or "YouTube video")
            snippet = str(media.get("title") or "Public YouTube metadata retrieved through oEmbed")
            return Source(id=self._source_id(url), url=url, title=title, snippet=snippet, trust_score=self._trust_score(url, title), content_type="application/json", extraction_confidence=0.55, structured_data={"media": media})
        parsed = parse(result.content, result.content_type)
        media = self._enrich_media(parsed.media, url)
        title = parsed.title
        if not title:
            title, _ = extract_metadata(result.body)
        text = self._document_text(parsed, result.body)
        if media and media.get("videoId"):
            text = media_text(media)
        if media and media.get("transcript"):
            text = (text + "\n\nTranscript:\n" + str(media["transcript"])).strip()
        if fallback is None and not media and self._needs_rendering(text, result.body):  # a page the caller asked for
            rendered, _ = self._rendered(result.url)
            if rendered is not None and len(rendered.text) > len(text):
                parsed, text, title = rendered, rendered.text, rendered.title or title
        surface = self.trust_engine.should_surface(text)
        if not surface.allowed:
            return None
        self.memory.snapshot(url, text, utc_now(), org_id)
        structured_data = {
            "tables": [table[:40] for table in parsed.tables[:5]],
            "entities": parsed.entities[:30],
        }
        evidence_segments = self._evidence_segments(text)
        if evidence_segments:
            structured_data["evidence_segments"] = evidence_segments
        if media:
            structured_data["media"] = media
        if extraction_hints:
            connector_fields: dict[str, object] = {}
            for field, expected_type in list(extraction_hints.items())[:20]:
                if not isinstance(field, str) or not isinstance(expected_type, str):
                    continue
                candidate = title if field.lower() == "title" else text[:200]
                normalized = normalize(candidate, expected_type)
                connector_fields[field] = normalized.value if normalized.normalized else candidate
            if connector_fields:
                structured_data["connector_fields"] = connector_fields
        if not any(structured_data.values()):
            structured_data = None
        snippet, matched = self._snippet(text, task, title)
        if fallback is not None:
            title = title or fallback.title
            snippet = snippet if matched else fallback.snippet or snippet
        return Source(
            id=self._source_id(result.url),
            url=result.url,
            title=title,
            snippet=snippet,
            trust_score=self._trust_score(result.url, title),
            published_at=fallback.published_at if fallback is not None else None,
            content_type=result.content_type,
            extraction_confidence=round(0.85 if text else 0.20, 2),
            structured_data=structured_data,
        )

    def _open_browser_session(
        self,
        url: str,
        actions: list[dict] | None = None,
        org_id: str = "development",
        credential_id: str | None = None,
        session_state_id: str | None = None,
    ):
        credential = None
        if credential_id:
            credential = self.credentials.resolve(org_id, credential_id)
            if credential is None:
                raise ValueError("browser credential not found")
        storage_state = None
        if session_state_id:
            storage_state = self.session_states.resolve(org_id, session_state_id, url)
            if storage_state is None:
                raise ValueError("browser session state not found")
        return self.browser.open(url, actions, credential, storage_state)

    @classmethod
    def _source_from_browser_session(cls, requested_url: str, session) -> Source | None:
        text = (getattr(session, "text", "") or "").strip()
        title = (getattr(session, "title", "") or "").strip()
        if not text and not title:
            return None
        extracted = list(getattr(session, "extracted", []) or [])[:20]
        structured_data = {"browser_extracted": extracted} if extracted else None
        return Source(
            id=cls._source_id(requested_url),
            url=requested_url,
            title=title,
            snippet=text[:240],
            trust_score=cls._trust_score(requested_url, title),
            content_type="text/html",
            extraction_confidence=round(0.90 if text else 0.60, 2),
            structured_data=structured_data,
        )

    def browser_open(self, url: str, actions: list[dict] | None = None, org_id: str = "development", credential_id: str | None = None, session_state_id: str | None = None):
        """Render a page through the isolated browser adapter and persist a trace."""
        started = time.time()
        execution_id = "exec_" + uuid.uuid4().hex[:16]
        try:
            session = self._open_browser_session(url, actions, org_id, credential_id, session_state_id)
            self.traces.save(
                execution_id,
                [self._span("browser", "open", started, session.status, redact_url(url), f"{len(session.actions)} action(s)")],
                                    status=session.status,
                    org_id=org_id,
                )

            return session
        except Exception as error:
            self.traces.save(
                execution_id,
                [self._span("browser", "open", started, "failed", redact_url(url), redact_text(str(error)))],
                                    status="failed",
                    org_id=org_id,
                )

            raise

    def _archived_copy(self, url: str):
        """Return the Internet Archive's copy of a public page that no longer loads."""
        host = (urlparse(url).hostname or "").lower()
        if os.getenv("AGENTWEB_ARCHIVE_FALLBACK", "1") == "0" or "." not in host or host.endswith((".invalid", ".test", ".example", ".local", ".internal", ".localhost")) or re.fullmatch(r"[\d.]+", host):
            return None
        if re.search(r"(?i)(token|key|sig|auth|pass|secret|session|credential|code)[^=&]*=", urlparse(url).query):
            return None  # never pass a private link on to another service
        lookup = fetch_url("https://archive.org/wayback/available?" + urlencode({"url": url}), timeout=8.0, trust_engine=self.trust_engine, max_attempts=1)
        try:
            closest = json.loads(lookup.body)["archived_snapshots"]["closest"]
            timestamp = str(closest["timestamp"])
        except (ValueError, KeyError, TypeError):
            return None
        if not closest.get("available") or not timestamp.isdigit():
            return None
        copy = fetch_url(f"https://web.archive.org/web/{timestamp}id_/{url}", timeout=15.0, trust_engine=self.trust_engine, max_attempts=1)
        return None if copy.error else copy

    def _fetch_page(self, url: str) -> FetchResult:
        """Fetch a page the caller asked for, through the site's own API where it has one."""
        if raw_url := github_raw_url(url):  # without the menus around the file
            raw = fetch_url(raw_url, trust_engine=self.trust_engine)
            if not raw.error:
                return replace(raw, url=url)
        result = fetch_url(url, trust_engine=self.trust_engine)
        if result.error and not result.blocked and result.status in {401, 403, 429}:
            from .mode_connectors import stack_exchange_page

            try:
                page = stack_exchange_page(url)
            except Exception:  # the site's refusal is the error worth reporting
                page = None
            if page:
                return FetchResult(url=url, status=200, content_type="text/html", body=page)
        if not result.error and "refresh" in result.body[:20_000].lower() and len(html_to_text(result.body[:20_000])) < 300:
            target = refresh_target(result.body, result.url)
            if target and self.trust_engine.should_fetch(target).allowed:
                followed = fetch_url(target, trust_engine=self.trust_engine)
                if not followed.error:
                    return followed
        return result

    def _web_problem(self) -> str | None:
        """Explain why general web search does not work, or return None when it does."""
        status = getattr(self.search_provider, "web_status", None)
        return status() if callable(status) else None

    @staticmethod
    def _needs_rendering(text: str, body: str) -> bool:
        """The HTML contains scripts but almost no text."""
        return len(text) < 200 and len(body) > 1_500 and "<script" in body.lower()

    _REDDIT_HINT = 'Reddit refuses automated page reads; use agentweb_search with sites ["reddit.com"] to quote its threads'

    @staticmethod
    def _is_reddit(url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return host == "reddit.com" or host.endswith(".reddit.com")

    def _rendered(self, url: str) -> tuple[ParsedDocument | None, str]:
        try:
            session = self.browser.open(url, [], None, None)
        except Exception as error:
            return None, f"page needs JavaScript and could not be rendered: {redact_text(str(error))[:160]}"
        page = parse(str(getattr(session, "html", "") or "").encode("utf-8"), "text/html")
        page.text = page.text or str(getattr(session, "text", "") or "")
        page.title = page.title or str(getattr(session, "title", "") or "")
        return page, "page was rendered in a browser because it needs JavaScript"

    def extract(self, url: str, requested_schema: dict | None = None, org_id: str = "development") -> dict:
        validate_url(url)
        decision = self.trust_engine.should_fetch(url)
        if not decision.allowed:
            raise RuntimeError(decision.reason or "URL rejected by trust engine")
        result = self._fetch_page(url)
        notices: list[str] = []
        if result.error and not result.blocked and result.status in {0, 404, 410, 500, 502, 503, 504}:
            archived = self._archived_copy(url)
            if archived is not None:
                notices.append(f"live page unavailable ({result.error}); this is an Internet Archive copy: {archived.url}")
                result = archived
        if result.error:
            media = self._enrich_media(None, url)
            if media:
                title = str(media.get("title") or media.get("author_name") or "YouTube video")
                return {"url": url, "status": result.status or 429, "title": title, "description": str(media.get("title") or ""), "text": str(media.get("title") or "Public YouTube video metadata retrieved through oEmbed."), "links": [url], "tables": [], "entities": [str(media.get("author_name"))] if media.get("author_name") else [], "media": media, "source": "youtube_oembed", "confidence": 0.55, "confidence_reasons": ["direct page rate-limited; public oEmbed metadata used"]}
            hint = " The site refuses automated access; use another source." if result.status in {401, 403, 429, 451} else ""
            if hint and self._is_reddit(url):
                hint = f" {self._REDDIT_HINT}"
            raise RuntimeError(f"could not fetch URL: {redact_text(result.error)}{hint}")
        parsed = parse(result.content, result.content_type)
        media = self._enrich_media(parsed.media, url)
        title = parsed.title
        description = extract_metadata(result.body)[1]
        text = self._document_text(parsed, result.body)
        if media and media.get("videoId"):
            text = media_text(media)
        if media and media.get("transcript"):
            text = (text + "\n\nTranscript:\n" + str(media["transcript"])).strip()
        if self._is_reddit(result.url) and len(text) < 200:  # a browser gets no more, after a long wait
            notices.append(self._REDDIT_HINT)
        elif not media and self._needs_rendering(text, result.body):
            rendered, notice = self._rendered(result.url)
            notices.append(notice)
            if rendered is not None and len(rendered.text) > len(text):
                parsed, text, title = rendered, rendered.text, rendered.title or title
        if media and media.get("caption_tracks") and not media.get("transcript"):
            notices.append("captions exist, but the video site does not provide them to automated clients")
        if not text and not parsed.parse_warnings and not notices:
            notices.append("the page has no readable text")
        elif notices and not parsed.binary and len(text) < 200 and "rendered in a browser" in notices[-1]:
            notices.append("the page shows almost no text to visitors who are not signed in or are automated; use another source")
        parsed.parse_warnings.extend(notices)
        base_confidence = 0.85 if text else 0.20
        confidence_reasons = ["main text extracted" if text else "main text is empty"]
        if parsed.parse_warnings:
            base_confidence = max(0.20, base_confidence - 0.20 * len(parsed.parse_warnings))
            confidence_reasons.append(f"{len(parsed.parse_warnings)} parse warning(s)")
        field_confidence = {
            "title": 0.95 if title else 0.20,
            "description": 0.85 if description else 0.20,
            "text": round(base_confidence, 2),
            "links": 0.85 if parsed.links else 0.20,
        }
        source_spans = []
        if title:
            source_spans.append({"field": "title", "source": "title", "span": [0, len(title)], "value": title})
        if text:
            source_spans.append({"field": "text", "source": "text", "span": [0, min(len(text), 200)], "value": text[:200]})
        data = {
            "url": result.url,
            "status": result.status,
            "title": title,
            "description": description,
            "text": text,
            "links": parsed.links,
            "tables": parsed.tables,
            "entities": parsed.entities,
            "source_spans": source_spans,
            "parse_warnings": parsed.parse_warnings,
            "field_confidence": field_confidence,
            # Documents and plain text have no description or links to find, so only their text counts.
            "confidence": field_confidence["text"] if result.raw or "html" not in parsed.content_type else round(sum(field_confidence.values()) / len(field_confidence), 2),
            "confidence_reasons": confidence_reasons,
            "trust_score": self._trust_score(result.url, title),
        }
        if media:
            data["media"] = media
        if requested_schema:
            structured: dict[str, dict] = {}
            for field, expected_type in requested_schema.items():
                candidate = title if field.lower() == "title" else text[:200]
                normalized_field = normalize(candidate, str(expected_type))
                structured[field] = {
                    **normalized_field.__dict__,
                    "source_span": {"source": "title" if field.lower() == "title" else "text", "span": [0, len(candidate)], "value": candidate},
                }
            data["data"] = structured
            data["field_confidence"].update({field: value["confidence"] for field, value in structured.items()})
            data["confidence"] = round(sum(data["field_confidence"].values()) / len(data["field_confidence"]), 2)
        data["graph_ingestion"] = self.graph.ingest_document(
            result.url, title, parsed.entities, self._source_id(result.url), org_id, self._trust_score(result.url, title)
        )
        return data

    def create_plan(
        self,
        task: str,
        mode: str | None = None,
        org_id: str = "development",
        skill: str | None = None,
        inputs: dict | None = None,
    ) -> dict:
        normalized_task = task.strip() if isinstance(task, str) else task
        plan = self.planner.plan(normalized_task, mode, skill, inputs, org_id=org_id)
        tool_calls = self.router.route(plan, org_id=org_id)
        record = self.plans.put(org_id, plan, normalized_task, inputs or {})
        return {
            "plan_id": plan.id,
            "plan": self._plan_summary(plan, tool_calls),
            "created_at": record.created_at,
            "expires_at": record.expires_at,
            "reusable": True,
        }

    def execute_plan(self, plan_id: str, org_id: str = "development", output_format: str | None = None, include_all_evidence: bool = True) -> dict:
        if not isinstance(plan_id, str) or not plan_id.strip():
            raise ValueError("plan_id must be a non-empty string")
        record = self.plans.get(org_id, plan_id.strip())
        if record is None:
            raise ValueError("plan not found or expired")
        response = self.solve(
            record.task,
            mode=record.plan.estimated_mode,
            org_id=org_id,
            output_format=output_format,
            skill=record.plan.skill,
            inputs=deepcopy(record.inputs),
            planned_plan=record.plan,
            include_all_evidence=include_all_evidence,
        ).to_dict()
        response["plan_id"] = record.plan.id
        return response

    @staticmethod
    def _graph_query_inputs(inputs: dict | None) -> dict[str, object] | None:
        if not isinstance(inputs, dict) or inputs.get("graph_query") is None:
            return None
        query = inputs["graph_query"]
        if not isinstance(query, dict):
            raise ValueError("inputs.graph_query must be an object")
        allowed = {"entity_type", "related_to", "relation", "depth", "limit"}
        unknown = set(query) - allowed
        if unknown:
            raise ValueError(f"unsupported graph_query field: {sorted(unknown)[0]}")
        result: dict[str, object] = {}
        for field in ("entity_type", "related_to", "relation"):
            value = query.get(field)
            if value is not None:
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > 200:
                    raise ValueError(f"graph_query.{field} must contain between 1 and 200 characters")
                result[field] = value.strip()
        for field, minimum, maximum in (("depth", 1, 3), ("limit", 1, 100)):
            if field in query:
                value = query[field]
                if isinstance(value, bool):
                    raise ValueError(f"graph_query.{field} must be an integer")
                try:
                    value = int(value)
                except (TypeError, ValueError) as error:
                    raise ValueError(f"graph_query.{field} must be an integer") from error
                if value < minimum or value > maximum:
                    raise ValueError(f"graph_query.{field} must be between {minimum} and {maximum}")
                result[field] = value
        return result

    @staticmethod
    def _graph_sources(graph_result) -> list[Source]:
        sources: list[Source] = []
        for node in graph_result.nodes:
            sources.append(
                Source(
                    id="graph_" + node.id,
                    url="graph://" + node.id,
                    title=node.name,
                    snippet=f"{node.type}: {node.name}; attributes={json.dumps(node.attributes, sort_keys=True)}",
                    trust_score=node.confidence,
                    cited=True,
                    content_type="application/vnd.agentweb.graph-node",
                    structured_data={"type": node.type, "source_ids": node.source_ids, **node.attributes},
                )
            )
        for edge in graph_result.edges:
            sources.append(
                Source(
                    id="graph_" + edge.id,
                    url="graph://" + edge.id,
                    title=edge.relation,
                    snippet=f"{edge.from_id} {edge.relation} {edge.to_id}; observations={edge.observations}",
                    trust_score=edge.confidence,
                    cited=True,
                    content_type="application/vnd.agentweb.graph-relation",
                    structured_data={"from": edge.from_id, "to": edge.to_id, "relation": edge.relation, "source_ids": edge.source_ids},
                )
            )
        return sources

    def solve(
        self,
        task: str,
        mode: str | None = None,
        org_id: str = "development",
        output_format: str | None = None,
        skill: str | None = None,
        inputs: dict | None = None,
        planned_plan: Plan | None = None,
        max_rounds: int | None = None,
        max_concurrency: int | None = None,
        evidence_target: int | None = None,
        include_all_evidence: bool = True,
    ) -> SolveResponse:
        run: dict[str, Any] = {}
        try:
            return self._solve(run, task, mode, org_id, output_format, skill, inputs, planned_plan, max_rounds, max_concurrency, evidence_target, include_all_evidence)
        except Exception as error:
            if run:  # a run that started leaves a trace, also when it fails
                error.execution_id = run["execution_id"]  # type: ignore[attr-defined]
                run["spans"].append(self._span("engine", "solve", run["started"], "failed", "task received", f"{type(error).__name__}: {error}"[:500]))
                self.traces.save(run["execution_id"], run["spans"], "failed", org_id)
            raise

    def _solve(
        self,
        run: dict[str, Any],
        task: str,
        mode: str | None,
        org_id: str,
        output_format: str | None,
        skill: str | None,
        inputs: dict | None,
        planned_plan: Plan | None,
        max_rounds: int | None,
        max_concurrency: int | None,
        evidence_target: int | None,
        include_all_evidence: bool,
    ) -> SolveResponse:
        task = task.strip() if isinstance(task, str) else task
        plan = planned_plan or self.planner.plan(task, mode, skill, inputs, org_id=org_id)
        mode = plan.estimated_mode
        tool_calls = self.router.route(plan, org_id=org_id)
        synthesis_calls = [call for call in tool_calls if call.tool == "synthesize"]
        synthesis_format = output_format or (synthesis_calls[0].params.get("output_format") if synthesis_calls else None) or "text"

        execution_id = self.traces.start()
        spans: list[Span] = []
        started = time.time()
        run.update(execution_id=execution_id, spans=spans, started=started)
        retrieval_calls = [
            (call.tool, call.params.get("url"), call.params)
            for call in tool_calls
            if call.tool in {"extract", "browser"} and isinstance(call.params.get("url"), str) and call.params.get("url")
        ]
        requested_urls = list(dict.fromkeys(url for _, url, _ in retrieval_calls))
        spans.append(
            self._span(
                "planner",
                "plan",
                started,
                "complete",
                "task received",
                f"intent={plan.intent}; skill={plan.skill or 'none'}; steps={len(plan.steps)}",
            )
        )
        source_candidates: list[Source] = []
        ranking_biases: dict[str, dict] = {}
        actions: list[dict[str, object]] = [{"tool": "router", "operation": "route", "status": "complete", "call_count": len(tool_calls)}]
        policy = ResearchPolicy.for_mode(mode, max_rounds=max_rounds, max_concurrency=max_concurrency)
        if evidence_target is not None:
            policy = ResearchPolicy(mode=policy.mode, max_rounds=policy.max_rounds, max_queries=policy.max_queries, max_candidates=policy.max_candidates, target_sources=max(1, min(int(evidence_target), 12)), min_evidence_score=policy.min_evidence_score, max_seconds=policy.max_seconds, max_concurrency=policy.max_concurrency)
        research_trace: dict[str, object] = {"mode": mode, "policy": {"max_rounds": policy.max_rounds, "max_queries": policy.max_queries, "max_candidates": policy.max_candidates, "target_sources": policy.target_sources, "min_evidence_score": policy.min_evidence_score, "max_seconds": policy.max_seconds, "max_concurrency": policy.max_concurrency}, "waves": [], "model_router": self.model_router.status(), "stop_reason": "not_started"}
        graph_context = self._graph_query_inputs(inputs)
        if graph_context is not None:
            graph_result = self.graph.query(org_id=org_id, **graph_context)
            graph_sources = self._graph_sources(graph_result)
            source_candidates.extend(graph_sources)
            actions.append({"tool": "graph", "operation": "query", "status": "complete", "node_count": len(graph_result.nodes), "edge_count": len(graph_result.edges), "depth": int(graph_context.get("depth", 1))})
        reuse_hits = 0
        max_retrievals = 8 if mode == "dive" else 5
        retrieval_batch = retrieval_calls[:max_retrievals]

        def retrieve_one(item):
            tool, url, params = item
            fetch_started = time.time()
            if tool == "browser":
                interaction_inputs = params.get("inputs") if isinstance(params.get("inputs"), dict) else {}
                browser_actions = params.get("actions", interaction_inputs.get("actions", []))
                credential_id = params.get("credential_id", interaction_inputs.get("credential_id"))
                session_state_id = params.get("session_state_id", interaction_inputs.get("session_state_id"))
                try:
                    session = self._open_browser_session(url, browser_actions, org_id, credential_id, session_state_id)
                    source = self._source_from_browser_session(url, session)
                    session_status = getattr(session, "status", "complete")
                    span = self._span("browser", "escalated_open", fetch_started, session_status, redact_url(url), f"{len(getattr(session, 'actions', []) or [])} action(s)")
                    action = {"tool": "browser", "operation": "escalated_open", "status": session_status, "action_count": len(getattr(session, "actions", []) or []), "source_id": source.id if source else None}
                    return source, span, action, False, params
                except Exception as error:
                    if credential_id or session_state_id:
                        raise
                    return None, self._span("browser", "escalated_open", fetch_started, "failed", redact_url(url), redact_text(str(error))), {"tool": "browser", "operation": "escalated_open", "status": "failed"}, False, params
            cached = self.memory.reusable_snapshot(url, org_id, self._reuse_window(task))
            source = self._source_from_snapshot(cached, task) if cached else self._source_from_url(url, org_id, params.get("extraction_hints"), task)
            span = self._span("extractor", "reuse_snapshot" if cached else "fetch_and_parse", fetch_started, "reused" if cached and source else "complete" if source else "degraded", url, "fresh snapshot reused" if cached and source else "source accepted" if source else "source unavailable or blocked")
            action = {"tool": "memory" if cached else "extractor", "operation": "reuse_snapshot" if cached else "fetch_and_parse", "status": "reused" if cached and source else "complete" if source else "degraded", "source_id": source.id if source else None}
            return source, span, action, bool(cached), params

        if retrieval_batch:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(8, len(retrieval_batch))) as pool:
                retrieval_results = list(pool.map(retrieve_one, retrieval_batch))
            for source, span, action, reused, params in retrieval_results:
                reuse_hits += int(reused)
                spans.append(span)
                actions.append(action)
                if source:
                    source_candidates.append(source)
                    if isinstance(params.get("ranking_bias"), dict):
                        ranking_biases[source.id] = params["ranking_bias"]

        subject = task  # the task with typing errors corrected, once search results show them
        pinned_ids = {source.id for source in source_candidates}  # requested explicitly, not found by search
        search_call = next((call for call in tool_calls if call.tool == "search"), None)
        lowered_task = task.lower()
        explicit_research_intent = any(term in lowered_task for term in ("research", "compare", "comparison", "sources", "evidence", "verify", "latest", "current", "trend", "investigate"))
        media_url_task = any(urlparse(url).netloc.lower().split(":", 1)[0] in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be", "vimeo.com", "www.vimeo.com"} for url in requested_urls)
        should_search = search_call is not None and ((not requested_urls and graph_context is None) or explicit_research_intent or media_url_task)
        if should_search:
            search_limit = int(search_call.params.get("limit", 10 if mode in {"focus", "dive", "monitor"} else 4))
            search_freshness = search_call.params.get("freshness")
            initial_query_count = int(search_call.params.get("query_count") or 1)
            seen_urls = {source.url for source in source_candidates}
            tried_queries = 0
            search_wave_started = time.time()
            from concurrent.futures import ThreadPoolExecutor
            from .framework_comparison import comparison_queries, is_framework_comparison
            comparison_task = is_framework_comparison(task)
            for round_number in range(1, policy.max_rounds + 1):
                if round_number == 1:
                    if comparison_task:
                        wave_queries = comparison_queries(task)[:policy.max_queries]
                        wave_query_count = len(wave_queries)
                        with ThreadPoolExecutor(max_workers=min(policy.max_concurrency, len(wave_queries) or 1)) as pool:
                            raw_groups = list(pool.map(lambda query: search(query, limit=search_limit, freshness=search_freshness, provider=self.search_provider, mode=mode, query_count=1), wave_queries))
                    else:
                        wave_queries = [task]
                        wave_query_count = initial_query_count
                        raw_groups = [search(task, limit=search_limit, freshness=search_freshness, provider=self.search_provider, mode=mode, query_count=initial_query_count)]
                else:
                    state_before = evidence_state(subject, self._on_topic(subject, source_candidates, pinned_ids))
                    wave_queries = follow_up_queries(subject, state_before, round_number)
                    model_needed = self.model_router.enabled and (len(state_before.get("missing_families", [])) >= 2 or float(state_before.get("score", 0.0)) < 0.45 or round_number >= 3)
                    if model_needed:
                        model_queries, decision = self.model_router.suggest_queries(task, list(research_trace.get("queries", [])), list(state_before.get("missing_families", [])), max_queries=4)
                        wave_queries = list(dict.fromkeys(wave_queries + model_queries))[:4]
                        research_trace["model_router"] = {**self.model_router.status(), "last_decision": decision.reason}
                    elif self.model_router.enabled:
                        research_trace["model_router"] = {**self.model_router.status(), "last_decision": "skipped:evidence_gap_small"}
                    wave_query_count = len(wave_queries)
                    with ThreadPoolExecutor(max_workers=min(policy.max_concurrency, len(wave_queries) or 1)) as pool:
                        raw_groups = list(pool.map(lambda query: search(query, limit=search_limit, freshness=search_freshness, provider=self.search_provider, mode=mode, query_count=1), wave_queries))
                if round_number == 1:
                    subject = respelled(task, [f"{item.get('title', '')} {item.get('snippet', '')}" for results in raw_groups for item in results if isinstance(item, dict)])
                tried_queries += wave_query_count
                wave_sources: list[Source] = []
                for results in raw_groups:
                    for item in results:
                        if not isinstance(item, dict) or not isinstance(item.get("url"), str) or item["url"] in seen_urls:
                            continue
                        seen_urls.add(item["url"])
                        wave_sources.append(Source(id=self._source_id(item["url"]), url=item["url"], title=item.get("title", ""), snippet=item.get("snippet", ""), trust_score=self._trust_score(item["url"], item.get("title", "")), published_at=item.get("published_at"), content_type=item.get("content_type")))
                order = dict(zip((item.id for item in wave_sources), relevance(subject, [(item.title, f"{item.snippet} {item.url}") for item in wave_sources]), strict=True))
                wave_sources.sort(key=lambda item: -order[item.id])
                if comparison_task and mode != "flash":
                    from .framework_comparison import prioritize_fetch_candidates
                    fetch_candidates = prioritize_fetch_candidates(wave_sources, limit=min(15, len(wave_sources)))
                    fetch_limit = len(fetch_candidates)
                else:
                    fetch_limit = 0 if mode == "flash" else min(8 if mode == "dive" else 5, len(wave_sources))
                    fetch_candidates = [item for item in wave_sources if urlparse(item.url).hostname != "www.wikidata.org"][:fetch_limit]  # its API result says more than its page
                structured_candidates = [candidate for candidate in fetch_candidates if candidate.content_type == "application/json"]
                fetchable_candidates = [candidate for candidate in fetch_candidates if candidate.content_type != "application/json"]
                source_candidates.extend(structured_candidates)

                def fetch_candidate(candidate: Source) -> tuple[Source, Source | None]:
                    try:
                        return candidate, self._source_from_url(candidate.url, org_id, None, subject, candidate)
                    except Exception:  # one bad search result must not fail the whole answer
                        return candidate, None

                if fetchable_candidates:
                    fetched_items = self._fetch_most(fetch_candidate, fetchable_candidates, min(policy.max_concurrency, len(fetchable_candidates)))
                    for candidate, fetched in fetched_items:
                        source_candidates.append(fetched or candidate)
                        operation_status = "complete" if fetched else "degraded"
                        source_id = fetched.id if fetched else candidate.id
                        spans.append(self._span("extractor", "search_result_fetch", time.time(), operation_status, candidate.url, "search result fetched for grounding" if fetched else "search result retained without fetched body"))
                        actions.append({"tool": "extractor", "operation": "search_result_fetch", "status": operation_status, "source_id": source_id, "wave": round_number})
                fetched_ids = {candidate.id for candidate in fetch_candidates}
                source_candidates.extend([candidate for candidate in wave_sources if candidate.id not in fetched_ids])
                state = evidence_state(subject, self._on_topic(subject, source_candidates, pinned_ids))
                research_trace.setdefault("queries", [])
                research_trace["queries"] = list(dict.fromkeys([*research_trace["queries"], *wave_queries]))[:policy.max_queries]
                wave_metadata = getattr(self.search_provider, "last_metadata", None)
                wave_record = {"round": round_number, "queries": wave_queries, "query_count": wave_query_count, "candidate_count": len(wave_sources), "fetched_count": len(fetch_candidates), "evidence": state, "provider_metadata": wave_metadata if isinstance(wave_metadata, dict) else None}
                research_trace["waves"].append(wave_record)
                actions.append({"tool": "search", "operation": "adaptive_search_wave", "status": "complete", "wave": round_number, "query_count": wave_query_count, "candidate_count": len(wave_sources), "concurrency": min(policy.max_concurrency, max(1, wave_query_count))})
                continue_search, stop_reason = should_continue(policy, state, round_number=round_number, elapsed_seconds=time.time() - search_wave_started, tried_queries=tried_queries)
                if continue_search and round_number >= 2 and self._web_problem():
                    continue_search, stop_reason = False, "general_web_search_unavailable"  # more wording cannot replace an engine
                if not continue_search:
                    research_trace["stop_reason"] = stop_reason
                    break
            else:
                research_trace["stop_reason"] = "max_rounds_reached"
        elif source_candidates:
            research_trace["stop_reason"] = "direct_sources_available"
        else:
            research_trace["stop_reason"] = "no_search_step"

        source_candidates = self._on_topic(subject, self._unique_sources(source_candidates), pinned_ids)
        ranked = rank(source_candidates, subject, ranking_biases, plugins=self.plugins, org_id=org_id, pinned=pinned_ids)
        spans.append(self._span("ranking", "rank_sources", time.time(), "complete", f"{len(source_candidates)} candidates", f"{len(ranked)} ranked"))
        limit = 2 if mode == "flash" else 6 if mode == "focus" else 10 if mode == "dive" else 6
        # One site must not fill the answer; what it offers beyond that stays in the evidence.
        site_counts: dict[str, int] = {}
        for item in ranked:
            host = urlparse(item.source.url).netloc.lower()
            if item.include and item.source.id not in pinned_ids and host in {"stackoverflow.com", "github.com", "news.ycombinator.com", "www.reddit.com", "www.wikidata.org"}:
                site_counts[host] = site_counts.get(host, 0) + 1
                item.include = site_counts[host] <= (1 if host == "www.wikidata.org" else 2)
        eligible = [item for item in ranked if item.include]
        target_hosts = official_target_hosts(task)
        if target_hosts:
            targeted = [item for item in eligible if host_matches(item.source.url, target_hosts)]
            remainder = [item for item in eligible if item not in targeted]
            selected = (targeted + remainder)[:limit] if targeted else eligible[:limit]
        else:
            selected = eligible[:limit]
        actions.append(
            {
                "tool": "ranking",
                "operation": "rank_sources",
                "status": "complete",
                "candidate_count": len(source_candidates),
                "included_count": len(selected),
                "selected_source_ids": [item.source.id for item in selected],
            }
        )
        final_state = evidence_state(subject, [item.source for item in ranked])
        gate = factual_gate(subject, [item.source for item in selected])
        research_trace["factual_gate"] = {"required": gate.required, "supported": gate.supported, "reason": gate.reason}
        if gate.required and not gate.supported:
            selected = []
            final_state.setdefault("missing_families", []).append("factual_claim_support")
            research_trace["stop_reason"] = "factual_evidence_gate_failed"
            actions.append({"tool": "quality", "operation": "factual_evidence_gate", "status": "failed", "reason": gate.reason})
        research_trace["final_evidence"] = final_state
        research_trace["candidate_count"] = len(source_candidates)
        research_trace["ranked_count"] = len(ranked)
        research_trace["selected_count"] = len(selected)
        if research_trace.get("stop_reason") == "not_started":
            research_trace["stop_reason"] = "ranking_complete"
        synthesis_inputs = ranked if include_all_evidence and not (gate.required and not gate.supported) else selected
        synthesis_result = synthesize(synthesis_inputs, task, synthesis_format)
        spans.append(
            self._span(
                "synthesis",
                "synthesize",
                time.time(),
                "complete",
                task,
                f"{len(synthesis_result.citations)} citation(s); evidence={synthesis_result.evidence_score:.2f}",
            )
        )
        actions.append(
            {
                "tool": "synthesis",
                "operation": "synthesize",
                "status": "complete",
                "citation_count": len(synthesis_result.citations),
                "evidence_score": synthesis_result.evidence_score,
            }
        )
        self.traces.save(execution_id, spans, org_id=org_id)
        self.learning.record_outcome(
            strategy=plan.skill or plan.intent,
            mode=mode,
            success=not synthesis_result.insufficient_evidence and synthesis_result.evidence_score >= 0.50,
            evidence_score=synthesis_result.evidence_score,
            org_id=org_id,
            execution_id=execution_id,
            latency_ms=int(max(0.0, time.time() - started) * 1000),
        )
        self.memory.record_usage(org_id, mode)
        self.metrics.gauge("memory_reuse_rate", reuse_hits / max(1, len(requested_urls)), {"org_id": org_id})
        self.metrics.observe("cost_per_run", {"flash": 0.01, "focus": 0.05, "dive": 0.20, "monitor": 0.05}[mode], {"mode": mode, "org_id": org_id})
        comparison_gaps = synthesis_result.structured_output.get("evidence_gaps", []) if isinstance(synthesis_result.structured_output, dict) else []
        response_gaps = list(dict.fromkeys([str(item) for item in [*final_state.get("missing_families", []), *comparison_gaps]]))
        unmentioned: list[str] = []
        if should_search and selected and not comparison_gaps:
            unmentioned = missing_words(subject, " ".join(f"{item.source.title} {item.source.snippet} {item.source.url} {json.dumps(item.source.structured_data or {}, ensure_ascii=False, default=str)}" for item in selected))
            if unmentioned:
                response_gaps.append("not mentioned by any selected source: " + ", ".join(unmentioned[:6]))
        if subject != task:
            response_gaps.append(f"the question was read as: {subject}")
        insufficient, answer = synthesis_result.insufficient_evidence, synthesis_result.answer
        if should_search and (status := self._web_problem()):
            response_gaps.append(status)
            if not insufficient and not pinned_ids and not comparison_gaps and synthesis_format == "text":
                # The remaining sources are often about something similar; say so instead of implying an answer.
                insufficient = bool(unmentioned) or not final_state.get("direct_host_count")
                answer += "\n\nGeneral web search was unavailable. " + ("These sources probably do not answer the task." if insufficient else "Check that these sources are about exactly what was asked.")
        return SolveResponse(
            execution_id=execution_id,
            mode=mode,
            answer=answer,
            sources=synthesis_result.sources,
            citations=synthesis_result.citations,
            insufficient_evidence=insufficient,
            output_format=synthesis_result.output_format,
            evidence_score=synthesis_result.evidence_score,
            conflicts=synthesis_result.conflicts or [],
            structured_output=synthesis_result.structured_output or {},
            plan=self._plan_summary(plan, tool_calls),
            selection_logic={
                "source_strategy": "graph_context_then_direct_url_reuse_then_fetch" if graph_context is not None and requested_urls else "graph_context_then_provider_search" if graph_context is not None else "direct_url_reuse_then_fetch" if requested_urls else "provider_search",
                "memory_reuse_window_seconds": self._reuse_window(task),
                "ranker": "trust_relevance_corroboration_recency_content_type_extraction_confidence",
                "source_limit": limit,
                "include_all_evidence": bool(include_all_evidence),
                "adaptive_rounds": len(research_trace.get("waves", [])),
            },
            actions=actions,
            research_trace=research_trace,
            evidence_gaps=response_gaps,
            stop_reason=str(research_trace.get("stop_reason") or "ranking_complete"),
            next_research_actions=follow_up_queries(task, final_state, len(research_trace.get("waves", [])) + 1) if final_state.get("missing_families") else [],
        )

    def _run_workflow(self, task: str, mode: str, org_id: str) -> SolveResponse:
        return self.solve(task, mode=mode, org_id=org_id)

    def run_retention(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("retention payload must be an object")
        target_org = payload.get("org_id")
        if target_org is not None:
            target_org = str(target_org).strip() or None
        options = {
            "snapshot_retention_days": int(payload.get("snapshot_retention_days", 90)),
            "crawl_retention_days": int(payload.get("crawl_retention_days", 90)),
            "trace_retention_days": int(payload.get("trace_retention_days", 30)),
            "metric_retention_days": int(payload.get("metric_retention_days", 30)),
            "audit_retention_days": int(payload.get("audit_retention_days", 730)),
        }
        if any(value < 0 for value in options.values()):
            raise ValueError("retention days cannot be negative")
        return purge_retention(self.memory, self.traces, **options, org_id=target_org, metrics=self.metrics, audit_store=self.audit_store)

    def schedule_retention(
        self,
        target_org: str | None = None,
        *,
        snapshot_retention_days: int = 90,
        crawl_retention_days: int = 90,
        trace_retention_days: int = 30,
        metric_retention_days: int = 30,
        audit_retention_days: int = 730,
        run_at: float | None = None,
    ) -> str:
        options = {
            "snapshot_retention_days": int(snapshot_retention_days),
            "crawl_retention_days": int(crawl_retention_days),
            "trace_retention_days": int(trace_retention_days),
            "metric_retention_days": int(metric_retention_days),
            "audit_retention_days": int(audit_retention_days),
        }
        if any(value < 0 for value in options.values()):
            raise ValueError("retention days cannot be negative")
        payload = {"org_id": target_org, **options}
        job_id = self.memory.enqueue_retention_job(target_org, **options, run_at=run_at)
        if self.queue_coordinator is not None:
            self.queue_coordinator.enqueue_retention_job(job_id, target_org or "system", payload, run_at=run_at)
        return job_id

    def create_monitor(self, task: str, frequency: str = "hourly", webhook_url: str | None = None, org_id: str = "development", change_policy: dict | None = None) -> Monitor:
        task = task.strip()
        if not task or len(task) > 2000:
            raise ValueError("task must contain between 1 and 2000 characters")
        if frequency not in {"minutely", "hourly", "daily"}:
            raise ValueError("frequency must be one of: minutely, hourly, daily")
        target_url = next(iter(find_urls(task)), None)
        normalized_policy = self._validate_change_policy(change_policy)
        if webhook_url:
            validate_url(webhook_url)
            webhook_decision = self.trust_engine.should_fetch(webhook_url)
            if not webhook_decision.allowed:
                raise ValueError(webhook_decision.reason or "webhook URL rejected by trust engine")
        monitor = Monitor(
            id="mon_" + uuid.uuid4().hex[:16],
            task=task,
            frequency=frequency,
            target_url=target_url,
            webhook_url=webhook_url,
            change_policy=normalized_policy,
            org_id=org_id,
        )
        local_job_id = self.memory.create_monitor(monitor)
        if self.queue_coordinator is not None:
            try:
                self.queue_coordinator.sync_monitor(monitor)
                self.queue_coordinator.enqueue_monitor_job(local_job_id, org_id, monitor.id, frequency)
            except Exception:
                self.memory.delete_monitor(monitor.id, org_id)
                raise
        self.traces.save(monitor.id, [self._span("monitor", "create", time.time(), "complete", task, monitor.id)], org_id=org_id)
        return monitor

    def _enqueue_workflow_run(self, org_id: str, run_id: str, workflow_id: str, values: dict) -> str:
        job_id = self.memory.enqueue_workflow_run(org_id, run_id, workflow_id, values)
        if self.queue_coordinator is not None:
            try:
                self.queue_coordinator.enqueue_workflow_run(job_id, org_id, run_id, workflow_id, values)
            except Exception:
                self.memory.cancel_job(job_id, org_id)
                raise
        return job_id

    def _deliver_webhook(self, delivery: dict) -> object:
        destination = delivery["url"]
        decision = self.trust_engine.should_fetch(destination)
        if not decision.allowed:
            return DeliveryResult(False, 0, error=decision.reason or "webhook URL rejected by trust engine")
        secret = self.secret_provider.get("WEBHOOK_SIGNING_KEY", required=False) or self.secret_provider.get("AGENTWEB_WEBHOOK_SIGNING_KEY", required=False) or ""
        return send_webhook(destination, delivery["payload"], secret, max_attempts=1, trust_engine=self.trust_engine)

    @staticmethod
    def _validate_change_policy(policy: dict | None) -> dict | None:
        if policy is None:
            return None
        if not isinstance(policy, dict):
            raise ValueError("change_policy must be an object")
        allowed = {
            "kind", "absolute_delta", "relative_delta_percent", "required_state", "ignore_whitespace",
            "field_path", "expected_type",
        }
        unknown = set(policy) - allowed
        if unknown:
            raise ValueError(f"unsupported change_policy field: {sorted(unknown)[0]}")
        normalized = dict(policy)
        kind = normalized.get("kind")
        if kind is not None and kind not in {"full_content", "price", "availability", "structured_field"}:
            raise ValueError("change_policy.kind must be full_content, price, availability, or structured_field")
        for name in ("absolute_delta", "relative_delta_percent"):
            if name in normalized:
                value = normalized[name]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                    raise ValueError(f"change_policy.{name} must be a non-negative number")
                normalized[name] = float(value)
        if normalized.get("relative_delta_percent", 0) > 10000:
            raise ValueError("change_policy.relative_delta_percent is too large")
        if "required_state" in normalized:
            state = str(normalized["required_state"]).strip().lower()
            if state not in {"in stock", "out of stock", "available", "unavailable", "sold out"}:
                raise ValueError("change_policy.required_state is not supported")
            normalized["required_state"] = state
        if "ignore_whitespace" in normalized and not isinstance(normalized["ignore_whitespace"], bool):
            raise ValueError("change_policy.ignore_whitespace must be boolean")
        if kind == "structured_field":
            field_path = normalized.get("field_path")
            if not isinstance(field_path, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*(?:\.(?:[A-Za-z_][A-Za-z0-9_-]*|[0-9]+))*(?:\.[0-9]+)?", field_path.strip()):
                raise ValueError("change_policy.field_path must be a dotted object/list path")
            normalized["field_path"] = field_path.strip()
            expected_type = str(normalized.get("expected_type", "string")).strip().lower()
            if expected_type not in {"string", "entity", "price", "date"}:
                raise ValueError("change_policy.expected_type must be string, entity, price, or date")
            normalized["expected_type"] = expected_type
            if "required_state" in normalized:
                raise ValueError("change_policy.required_state is not supported for structured_field")
            if expected_type != "price" and ("absolute_delta" in normalized or "relative_delta_percent" in normalized):
                raise ValueError("structured_field numeric thresholds require expected_type price")
        elif "field_path" in normalized or "expected_type" in normalized:
            raise ValueError("field_path and expected_type require kind structured_field")
        return normalized or None

    @staticmethod
    def _field_value(data: object | None, field_path: str) -> object:
        current = data
        for segment in field_path.split("."):
            if isinstance(current, dict) and segment in current:
                current = current[segment]
            elif isinstance(current, list) and segment.isdigit() and int(segment) < len(current):
                current = current[int(segment)]
            else:
                return _MISSING_FIELD
        return current

    @staticmethod
    def _structured_value(raw: object, expected_type: str, ignore_whitespace: bool) -> object:
        if raw is _MISSING_FIELD:
            return raw
        if expected_type in {"price", "date", "entity"}:
            normalized = normalize(raw, expected_type)
            value = normalized.value if normalized.normalized else raw
            return value.casefold() if expected_type == "entity" and isinstance(value, str) else value
        value = str(raw)
        return re.sub(r"\s+", " ", value).strip() if ignore_whitespace else value

    @staticmethod
    def _meaningful_change(
        task: str,
        previous: str | None,
        current: str,
        policy: dict | None = None,
        previous_structured: object | None = None,
        current_structured: object | None = None,
    ) -> tuple[bool, str]:
        if previous is None:
            return False, "initial_snapshot"
        policy = policy or {}
        lowered = task.lower()
        kind = policy.get("kind")
        if kind is None:
            kind = "price" if any(term in lowered for term in ("price", "cost", "sale")) else "availability" if any(term in lowered for term in ("availability", "available", "stock", "sold out")) else "full_content"
        if kind == "structured_field":
            path = str(policy["field_path"])
            expected_type = str(policy.get("expected_type", "string"))
            before = AgentWebEngine._structured_value(AgentWebEngine._field_value(previous_structured, path), expected_type, bool(policy.get("ignore_whitespace")))
            after = AgentWebEngine._structured_value(AgentWebEngine._field_value(current_structured, path), expected_type, bool(policy.get("ignore_whitespace")))
            if before is _MISSING_FIELD or after is _MISSING_FIELD:
                return before != after, "structured_field"
            if expected_type == "price" and isinstance(before, (int, float)) and isinstance(after, (int, float)):
                delta = abs(float(after) - float(before))
                absolute = policy.get("absolute_delta")
                relative = policy.get("relative_delta_percent")
                if absolute is not None or relative is not None:
                    absolute_hit = absolute is not None and delta > 0 and delta >= float(absolute)
                    relative_hit = relative is not None and delta > 0 and (abs(float(before)) == 0 or delta / abs(float(before)) * 100 >= float(relative))
                    return absolute_hit or relative_hit, "structured_field_threshold"
            return before != after, "structured_field"
        if kind == "price":
            pattern = r"(?:₹|\$|€|£)\s?\d[\d,]*(?:\.\d+)?"
            parse_price = lambda value: [float(item.replace(",", "").replace("₹", "").replace("$", "").replace("€", "").replace("£", "").strip()) for item in re.findall(pattern, value)]
            before, after = parse_price(previous), parse_price(current)
            if before or after:
                if len(before) != len(after):
                    return True, "price"
                differences = [abs(left - right) for left, right in zip(before, after)]
                absolute = policy.get("absolute_delta")
                relative = policy.get("relative_delta_percent")
                if absolute is not None and any(delta > 0 and delta >= absolute for delta in differences):
                    return True, "price"
                if relative is not None and any(delta > 0 and ((abs(left) == 0) or (abs(left) > 0 and delta / abs(left) * 100 >= relative)) for left, delta in zip(before, differences)):
                    return True, "price"
                if absolute is None and relative is None:
                    return before != after, "price"
                return False, "price_threshold"
        if kind == "availability":
            pattern = r"\b(?:in stock|out of stock|available|unavailable|sold out)\b"
            before = {item.lower() for item in re.findall(pattern, previous, re.IGNORECASE)}
            after = {item.lower() for item in re.findall(pattern, current, re.IGNORECASE)}
            required = policy.get("required_state")
            if required:
                return required in after and required not in before, "availability_target"
            if before or after:
                return before != after, "availability"
        if policy.get("ignore_whitespace"):
            normalize_text = lambda value: re.sub(r"\s+", " ", value).strip()
            return normalize_text(previous) != normalize_text(current), "full_content"
        return previous != current, "full_content"

    def check_monitor(self, monitor: Monitor) -> Monitor:
        if monitor.status != "active":
            return monitor
        now = utc_now()
        first_check = monitor.last_checked_at is None
        monitor.last_checked_at = now
        if not monitor.target_url:
            monitor.last_event = "check_failed"
            monitor.last_error = "monitor task does not include a direct URL"
            self.workflows.trigger_for_monitor(monitor.id, monitor.org_id, "monitor.check_failed", {"event": monitor.last_event, "monitor_id": monitor.id, "target": "", "error": monitor.last_error, "timestamp": now})
            self.memory.update_monitor(monitor)
            self.traces.save(monitor.id, [self._span("monitor", "check", time.time(), monitor.last_event, monitor.task, monitor.last_error)], org_id=monitor.org_id)
            self.memory.record_usage(monitor.org_id, "monitor_checks")
            return monitor
        decision = self.trust_engine.should_fetch(monitor.target_url)
        if not decision.allowed:
            monitor.last_event = "check_failed"
            monitor.last_error = decision.reason
            self.workflows.trigger_for_monitor(monitor.id, monitor.org_id, "monitor.check_failed", {"event": monitor.last_event, "monitor_id": monitor.id, "target": monitor.target_url, "error": monitor.last_error, "timestamp": now})
            self.memory.update_monitor(monitor)
            self.traces.save(monitor.id, [self._span("monitor", "check", time.time(), monitor.last_event, monitor.target_url, monitor.last_error)], org_id=monitor.org_id)
            self.memory.record_usage(monitor.org_id, "monitor_checks")
            return monitor
        result = fetch_url(monitor.target_url, trust_engine=self.trust_engine)
        if result.error:
            monitor.last_event = "check_failed"
            monitor.last_error = redact_text(result.error)
            self.workflows.trigger_for_monitor(monitor.id, monitor.org_id, "monitor.check_failed", {"event": monitor.last_event, "monitor_id": monitor.id, "target": monitor.target_url, "error": monitor.last_error, "timestamp": now})
            self.memory.update_monitor(monitor)
            self.traces.save(monitor.id, [self._span("monitor", "check", time.time(), monitor.last_event, monitor.target_url, monitor.last_error)], org_id=monitor.org_id)
            self.memory.record_usage(monitor.org_id, "monitor_checks")
            return monitor
        monitor.last_error = None
        parsed = parse(result.content, result.content_type)
        content = self._document_text(parsed, result.body)
        if parsed.binary:  # keep change detection without storing unreadable bytes
            content = "binary content sha256:" + hashlib.sha256(result.content).hexdigest()
        structured_data = self._structured_projection(parsed, content)
        self.graph.ingest_document(
            result.url, parsed.title, parsed.entities, self._source_id(result.url), monitor.org_id, self._trust_score(result.url, parsed.title)
        )
        previous = self.memory.monitor_baseline(monitor, first_check)
        snapshot_changed = self.memory.save_snapshot(
            key=monitor.target_url,
            url=monitor.target_url,
            content=content,
            captured_at=now,
            org_id=monitor.org_id,
            structured_data=structured_data,
        )
        self.memory.set_monitor_baseline(monitor, content)
        changed, change_policy_name = self._meaningful_change(
            monitor.task,
            previous["content"] if previous else None,
            content,
            monitor.change_policy,
            previous.get("structured_data") if previous else None,
            structured_data,
        )
        monitor.last_event = "change_detected" if changed else "no_change"
        if changed:
            monitor.last_change_at = now
            latest = self.memory.get_latest(monitor.target_url, monitor.org_id)
            self.workflows.trigger_for_monitor(
                monitor.id,
                monitor.org_id,
                "monitor.change_detected",
                {
                    "event": "monitor.change_detected",
                    "monitor_id": monitor.id,
                    "target": monitor.target_url,
                    "from_hash": previous["content_hash"] if previous else "",
                    "to_hash": latest["content_hash"] if latest else "",
                    "timestamp": now,
                },
            )
            if monitor.webhook_url:
                secret = self.secret_provider.get("WEBHOOK_SIGNING_KEY", required=False) or self.secret_provider.get("AGENTWEB_WEBHOOK_SIGNING_KEY", required=False) or ""
                if not secret:
                    monitor.last_error = "webhook signing secret is not configured"
                    monitor.last_delivery_status = "blocked"
                    monitor.last_delivery_error = monitor.last_error
                else:
                    payload = {
                        "event": "monitor.change_detected",
                        "monitor_id": monitor.id,
                        "timestamp": now,
                        "diff": {
                            "target": monitor.target_url,
                            "from_hash": previous["content_hash"] if previous else None,
                            "to_hash": self.memory.get_latest(monitor.target_url, monitor.org_id)["content_hash"],
                        },
                    }
                    delivery_job_id = "job_" + uuid.uuid4().hex[:16]
                    monitor.last_delivery_id = self.memory.enqueue_webhook_delivery(
                        monitor.org_id, monitor.id, monitor.webhook_url, payload, job_id=delivery_job_id
                    )
                    if self.queue_coordinator is not None:
                        try:
                            self.queue_coordinator.enqueue_webhook_delivery(
                                delivery_job_id, monitor.org_id, monitor.id, monitor.webhook_url, payload
                            )
                        except Exception as error:
                            self.memory.cancel_job(delivery_job_id, monitor.org_id)
                            monitor.last_delivery_status = "blocked"
                            monitor.last_delivery_error = "distributed queue unavailable"
                            monitor.last_error = redact_text(str(error))
                        else:
                            monitor.last_delivery_status = "pending"
                            monitor.last_delivery_attempts = 0
                            monitor.last_delivery_error = None
                    else:
                        monitor.last_delivery_status = "pending"
                        monitor.last_delivery_attempts = 0
                        monitor.last_delivery_error = None
        else:
            latest = self.memory.get_latest(monitor.target_url, monitor.org_id)
            self.workflows.trigger_for_monitor(
                monitor.id,
                monitor.org_id,
                "monitor.no_change",
                {
                    "event": "monitor.no_change",
                    "monitor_id": monitor.id,
                    "target": monitor.target_url,
                    "from_hash": previous["content_hash"] if previous else "",
                    "to_hash": latest["content_hash"] if latest else "",
                    "timestamp": now,
                },
            )
        self.memory.update_monitor(monitor)
        self.traces.save(monitor.id, [self._span("monitor", "check", time.time(), monitor.last_event, monitor.target_url, f"{monitor.last_event}; policy={change_policy_name}; snapshot_changed={snapshot_changed}")], org_id=monitor.org_id)
        self.memory.record_usage(monitor.org_id, "monitor_checks")
        return monitor
