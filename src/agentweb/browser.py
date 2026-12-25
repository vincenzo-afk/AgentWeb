"""Optional rendered browser execution with per-session isolation and bounded actions."""

from __future__ import annotations

import os
import shutil
import threading
import time
from contextlib import contextmanager
import uuid
from dataclasses import asdict, dataclass, field
from urllib.parse import urlparse

from .browser_pool import BrowserProcessPool
from .errors import AgentWebError, BrowserActionError, BrowserTimeoutError, BrowserUnavailableError, InvalidRequestError
from .fetch import validate_url
from .models import _omit_none
from .parser import parse
from .redaction import redact_text, redact_url
from .trust_engine import TrustEngine, public_addresses


ACTION_TYPES = ("click", "type", "wait_for", "scroll", "fill_credential", "extract")


class BrowserPolicyError(BrowserActionError):
    """The page led to an address that must not be read, so no other browser may try."""


@dataclass
class BrowserSession:
    session_id: str
    url: str
    status: str
    actions: list[dict] = field(default_factory=list)
    extracted: list[dict] = field(default_factory=list)
    title: str = ""
    text: str = ""
    html: str = ""
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict:
        return _omit_none(asdict(self))


class BrowserEngine:
    """Run a fresh, isolated browser context for each request."""

    def __init__(
        self,
        trust_engine: TrustEngine | None = None,
        *,
        executable_path: str | None = None,
        action_timeout: float = 30.0,
        session_timeout: float = 90.0,
        allow_cross_origin: bool = False,
        max_workers: int | None = None,
        process_workers: int | None = None,
    ) -> None:
        self.trust_engine = trust_engine or TrustEngine()
        self.executable_path = executable_path or os.getenv("AGENTWEB_CHROMIUM_PATH")
        self.action_timeout = action_timeout
        self.session_timeout = session_timeout
        self.allow_cross_origin = allow_cross_origin
        configured_workers = os.getenv("AGENTWEB_BROWSER_WORKERS", "2")
        try:
            workers = int(configured_workers) if max_workers is None else int(max_workers)
        except (TypeError, ValueError):
            workers = 2
        self.max_workers = max(1, min(workers, 16))
        configured_process_workers = os.getenv("AGENTWEB_BROWSER_PROCESS_WORKERS", "1") if process_workers is None else process_workers
        try:
            self.process_workers = max(0, min(int(configured_process_workers), 8))
        except (TypeError, ValueError):
            self.process_workers = 1
        self._process_pool = BrowserProcessPool(self.process_workers) if self.process_workers else None
        self._worker_slots = threading.BoundedSemaphore(self.max_workers)

    @contextmanager
    def _worker_slot(self):
        if not self._worker_slots.acquire(timeout=max(0.1, self.session_timeout)):
            raise BrowserUnavailableError("browser worker pool is at capacity")
        try:
            yield
        finally:
            self._worker_slots.release()

    def _browser_path(self) -> str | None:
        if self.executable_path:
            return self.executable_path if os.path.exists(self.executable_path) else None
        for candidate in ("chromium", "google-chrome", "chromium-browser"):
            path = shutil.which(candidate)
            if path:
                return path
        return None

    def _open_with_obscura(self, executable: str, url: str) -> BrowserSession:
        """Read a page without interaction; Obscura itself refuses private addresses."""
        from .obscura import render_page

        with self._worker_slot():
            page = render_page(executable, url, min(self.action_timeout, 15.0))
        decision = self.trust_engine.should_fetch(page["url"])
        if not decision.allowed:
            raise BrowserPolicyError(decision.reason or "final URL rejected by trust engine")
        html = page["html"][:2_000_000]  # public content, read without any credential
        return BrowserSession(
            session_id="sess_" + uuid.uuid4().hex[:16],
            url=redact_url(page["url"]),
            status="complete",
            title=str(page.get("title") or ""),
            text=parse(html.encode("utf-8"), "text/html").text[:500_000],
            html=html,
        )

    def open(self, url: str, actions: list[dict] | None = None, credential: dict[str, str] | None = None, storage_state: dict | None = None) -> BrowserSession:
        validate_url(url)
        for index, action in enumerate(actions if isinstance(actions, list) else []):
            kind = action.get("type") if isinstance(action, dict) else None
            if kind and kind not in ACTION_TYPES:  # found out now instead of after starting a browser
                raise InvalidRequestError(f"action {index}: unsupported type {str(kind)[:40]!r}; use one of: {', '.join(ACTION_TYPES)}")
            if kind in {"click", "type", "wait_for", "fill_credential"} and not action.get("selector"):
                raise InvalidRequestError(f"action {index}: {kind} requires selector")
        decision = self.trust_engine.should_fetch(url)
        if not decision.allowed:
            raise BrowserPolicyError(decision.reason or "URL rejected by trust engine")
        parsed = urlparse(url)
        try:
            public_addresses(parsed.hostname or "", parsed.port or (443 if parsed.scheme == "https" else 80))
        except PermissionError as error:
            raise BrowserPolicyError(str(error)) from error
        except OSError as error:
            raise BrowserActionError(f"host could not be resolved: {error}") from error
        from .obscura import find_obscura

        # Pages that are only read need no Chromium, whose start and shutdown take seconds.
        if not actions and not credential and storage_state is None and (obscura := find_obscura()):
            try:
                return self._open_with_obscura(obscura, url)
            except (BrowserPolicyError, BrowserTimeoutError):  # a second browser would only double the wait
                raise
            except AgentWebError as error:
                try:
                    return self._open_with_chromium(url, actions, credential, storage_state)
                except BrowserUnavailableError:
                    raise error from None
        return self._open_with_chromium(url, actions, credential, storage_state)

    def _open_with_chromium(self, url: str, actions: list[dict] | None, credential: dict[str, str] | None, storage_state: dict | None) -> BrowserSession:
        if self._process_pool is None:
            return self._open_in_process(url, actions, credential, storage_state)
        decision = self.trust_engine.should_fetch(url)
        if not decision.allowed:
            raise BrowserActionError(decision.reason or "URL rejected by trust engine")
        requested_actions = actions or []
        if not isinstance(requested_actions, list):
            raise InvalidRequestError("actions must be a JSON array")
        if storage_state is not None and not isinstance(storage_state, dict):
            raise InvalidRequestError("storage_state must be a JSON object")
        if len(requested_actions) > 20:
            raise InvalidRequestError("browser action count cannot exceed 20")
        if any(isinstance(action, dict) and "credentials" in action for action in requested_actions):
            raise InvalidRequestError("credentials are not accepted in browser actions")
        payload = {
            "url": url,
            "actions": requested_actions,
            "credential": credential,
            "storage_state": storage_state,
            "executable_path": self.executable_path,
            "action_timeout": self.action_timeout,
            "session_timeout": self.session_timeout,
            "allow_cross_origin": self.allow_cross_origin,
            "blocked_domains": sorted(self.trust_engine.blocked_domains),
        }
        with self._worker_slot():
            return self._process_pool.run(payload, self.session_timeout + self.action_timeout)

    def _open_in_process(self, url: str, actions: list[dict] | None = None, credential: dict[str, str] | None = None, storage_state: dict | None = None) -> BrowserSession:
        """Render a URL and run documented actions, returning partial results on action failure."""
        validate_url(url)
        requested_url = url
        safe_url = redact_url(url)
        decision = self.trust_engine.should_fetch(requested_url)
        if not decision.allowed:
            raise BrowserActionError(decision.reason or "URL rejected by trust engine")
        try:
            from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise BrowserUnavailableError("browser extra is not installed; install agentweb[browser], or run python -m agentweb.obscura install to read pages without interaction") from error
        if actions is not None and not isinstance(actions, list):
            raise InvalidRequestError("actions must be a JSON array")
        requested_actions = actions or []
        if storage_state is not None and not isinstance(storage_state, dict):
            raise InvalidRequestError("storage_state must be a JSON object")
        if len(requested_actions) > 20:
            raise InvalidRequestError("browser action count cannot exceed 20")
        if any(isinstance(action, dict) and "credentials" in action for action in requested_actions):
            raise InvalidRequestError("credentials are not accepted in browser actions")
        started = time.monotonic()
        session = BrowserSession(session_id="sess_" + uuid.uuid4().hex[:16], url=safe_url, status="complete")
        origin = f"{urlparse(requested_url).scheme}://{urlparse(requested_url).netloc}"

        def allow_request(request) -> bool:
            if self.allow_cross_origin:
                return True
            parsed = urlparse(request.url)
            if parsed.scheme not in {"http", "https"}:
                return True
            return f"{parsed.scheme}://{parsed.netloc}" == origin

        with self._worker_slot(), sync_playwright() as playwright:
            browser_path = self._browser_path()
            if not browser_path and not self.executable_path and os.path.exists(playwright.chromium.executable_path):
                browser_path = playwright.chromium.executable_path  # installed by "playwright install chromium"
            if not browser_path:
                raise BrowserUnavailableError("no Chromium-compatible browser executable is available; run: python -m agentweb.obscura install, or playwright install chromium for interactive pages")
            browser = None
            context = None
            try:
                browser = playwright.chromium.launch(
                    headless=True,
                    executable_path=browser_path,
                    timeout=int(self.session_timeout * 1000),
                    args=[
                        "--disable-dev-shm-usage",
                        "--disable-extensions",
                        "--disable-sync",
                        "--no-first-run",
                        "--no-default-browser-check",
                    ],
                )
                context_options = {
                    "service_workers": "block",
                    "java_script_enabled": True,
                    "ignore_https_errors": False,
                    "viewport": {"width": 1280, "height": 900},
                }
                if storage_state is not None:
                    context_options["storage_state"] = storage_state
                context = browser.new_context(**context_options)
                context.route("**/*", lambda route: route.continue_() if allow_request(route.request) else route.abort())
                page = context.new_page()
                page.set_default_timeout(int(self.action_timeout * 1000))
                page.goto(requested_url, wait_until="domcontentloaded", timeout=int(self.action_timeout * 1000))
                session.url = redact_url(page.url)
                for index, action in enumerate(requested_actions):
                    if time.monotonic() - started > self.session_timeout:
                        raise BrowserTimeoutError("browser session exceeded the 90-second timeout")
                    if not isinstance(action, dict) or not action.get("type"):
                        session.warnings.append(f"action {index} ignored: action type is required")
                        continue
                    action_type = str(action["type"])
                    last_error: Exception | None = None
                    for attempt in range(2):
                        try:
                            self._run_action(page, action, credential)
                            session.actions.append({"index": index, "type": action_type, "status": "complete"})
                            last_error = None
                            break
                        except PlaywrightTimeoutError as error:
                            last_error = error
                        except Exception as error:  # selectors and browser errors are partial failures
                            last_error = error
                    if last_error is not None:
                        session.status = "partial"
                        session.error = self._scrub(redact_text(f"action {index} ({action_type}) failed after retry: {last_error}"), credential)
                        session.warnings.append(session.error)
                        break
                session.title = self._scrub(page.title(), credential)
                full_text = page.locator("body").inner_text(timeout=int(self.action_timeout * 1000))
                full_html = page.content()
                session.text = self._scrub(full_text, credential)[:500_000]
                session.html = self._scrub(full_html, credential)[:2_000_000]
                if len(full_text) > len(session.text) or len(full_html) > len(session.html):
                    session.warnings.append("browser output was truncated at the configured size limit")
                session.extracted = self._scrub(list(self._extracted_for_page(page)), credential)
            except PlaywrightTimeoutError as error:
                session.status = "partial"
                session.error = self._scrub(redact_text(f"browser timeout: {error}"), credential)
                session.warnings.append(session.error)
            except BrowserTimeoutError:
                raise
            except Exception as error:
                raise BrowserActionError(self._scrub(redact_text(str(error)), credential)) from error
            finally:
                if context is not None:
                    context.close()
                if browser is not None:
                    browser.close()
        return session

    def close(self) -> None:
        if self._process_pool is not None:
            self._process_pool.close()
            self._process_pool = None

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    @staticmethod
    def _scrub(value, credential):
        if isinstance(value, dict):
            return {key: BrowserEngine._scrub(item, credential) for key, item in value.items()}
        if isinstance(value, list):
            return [BrowserEngine._scrub(item, credential) for item in value]
        if not isinstance(value, str):
            return value
        result = redact_text(value, None)
        for material in ((credential or {}).get("username"), (credential or {}).get("secret")):
            if material:
                result = result.replace(material, "[REDACTED_CREDENTIAL]")
        return result

    def _run_action(self, page, action: dict, credential: dict[str, str] | None = None) -> None:
        action_type = str(action["type"])
        selector = action.get("selector")
        if action_type == "click":
            if not selector:
                raise BrowserActionError("click requires selector")
            page.locator(selector).click(timeout=int(self.action_timeout * 1000))
        elif action_type == "type":
            if not selector:
                raise BrowserActionError("type requires selector")
            page.locator(selector).fill(str(action.get("text", "")), timeout=int(self.action_timeout * 1000))
        elif action_type == "wait_for":
            if not selector:
                raise BrowserActionError("wait_for requires selector")
            page.locator(selector).wait_for(state=str(action.get("state", "visible")), timeout=int(self.action_timeout * 1000))
        elif action_type == "scroll":
            if selector:
                page.locator(selector).scroll_into_view_if_needed(timeout=int(self.action_timeout * 1000))
            else:
                amount = int(action.get("amount", 700))
                page.mouse.wheel(0, amount)
        elif action_type == "fill_credential":
            if not selector:
                raise BrowserActionError("fill_credential requires selector")
            if not credential:
                raise BrowserActionError("fill_credential requires credential_id")
            field = action.get("field")
            if field not in {"username", "secret"}:
                raise BrowserActionError("fill_credential field must be username or secret")
            page.locator(selector).fill(credential[field], timeout=int(self.action_timeout * 1000))
        elif action_type == "extract":
            target = page.locator(selector or "body")
            extracted = {"selector": selector or "body", "text": target.inner_text(timeout=int(self.action_timeout * 1000))}
            attribute = action.get("attribute")
            if attribute:
                extracted["attribute"] = attribute
                extracted["value"] = target.get_attribute(str(attribute), timeout=int(self.action_timeout * 1000))
            self._extracted_for_page(page).append(extracted)
        else:
            raise BrowserActionError(f"unsupported browser action: {action_type}")

    @staticmethod
    def _extracted_for_page(page) -> list[dict]:
        values = getattr(page, "_agentweb_extracted", None)
        if values is None:
            values = []
            setattr(page, "_agentweb_extracted", values)
        return values
