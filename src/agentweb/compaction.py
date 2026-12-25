"""Token-budget helpers shared by the MCP tools and the HTTP API.

Agents pay for every character a tool returns, so responses are measured on
their serialized size and long text is returned as query-relevant passages or
as resumable windows instead of whole pages.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from difflib import get_close_matches
from functools import lru_cache
from typing import Any

MIN_RESPONSE_CHARS = 500
MAX_RESPONSE_CHARS = 40_000

_CHUNK_CHARS = 300
_STOPWORDS = frozenset(
    "a an and are as at be been by can could did do does for from had has have how i if in into is it its me my of on or "
    "our should tell than that the their them then there these they this those to us was we were what when where which "
    "who whom whose why will with would you your about after before find give show please page research compare explain summarize mean means use uses used using vs versus between".split()
)


def serialized_size(value: object) -> int:
    return len(dumps(value))


def dumps(value: object) -> str:
    """Serialize without the indentation that would otherwise be billed as tokens."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def bounded_int(value: object, *, field: str, default: int, minimum: int, maximum: int) -> int:
    """Validate an optional integer; values above the maximum are clamped, not rejected."""
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an integer")
    if value < minimum:
        raise ValueError(f"{field} must be at least {minimum}")
    return min(value, maximum)


def clip(value: object, maximum: int) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= maximum else text[: max(0, maximum - 1)].rstrip() + "…"


@lru_cache(maxsize=100_000)
def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) - len(suffix) >= 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _words(lowered: str) -> list[str]:
    """Split into words, keeping the names of languages that consist of symbols."""
    return re.findall(r"(?<!\w)(?:c\+\+|[cfj]#)(?!\w)|\w+", re.sub(r"\b([cf])[ -]?sharp\b", r"\1#", lowered))


def _tokens(text: str) -> set[str]:
    lowered = text.lower()
    # "3.13" is one word, and 3.13.2 also belongs to it.
    versions = {part for found in re.findall(r"\b\d+(?:\.\d+)+\b", lowered) for part in (found, ".".join(found.split(".")[:2]))}
    return {_stem(word) for word in _words(lowered)} | versions


def query_terms(query: str) -> set[str]:
    without_urls = re.sub(r"https?://\S+", " ", query)
    lowered = without_urls.lower()
    words = re.findall(r"\d+(?:\.\d+)+", lowered) + _words(re.sub(r"\d+(?:\.\d+)+", " ", lowered))
    return {_stem(word) for word in words if word not in _STOPWORDS and (len(word) > 1 or word.isdigit())}


def search_keywords(task: str, maximum: int = 12) -> str:
    """Reduce a question to the words a search engine should match."""
    words = [word.strip(".,;:!?\"'()[]{}") for word in re.sub(r"https?://\S+", " ", task).split()]
    kept = [word for word in words if word and word.lower() not in _STOPWORDS]
    return " ".join(list(dict.fromkeys(kept))[:maximum]) or clip(task.strip(), 300)


def missing_words(task: str, text: str) -> list[str]:
    """Return the task's distinctive words that never occur in ``text``."""
    present = _tokens(text.replace("_", " "))
    words = re.findall(r"\w+", search_keywords(task))
    return [word for word in dict.fromkeys(words) if len(word) > 3 and _stem(word.lower()) not in present]


def respelled(query: str, documents: list[str]) -> str:
    """Correct words of ``query`` that no search result contains but many spell slightly differently.

    Search engines correct typing errors themselves; without this, their good
    results would look unrelated to the question.
    """
    counts: Counter[str] = Counter()
    for document in documents:
        counts.update(set(re.findall(r"[^\W\d_]{4,}", document.lower())))
    frequent = [word for word, count in counts.items() if count >= max(3, len(documents) // 4)]
    result = query
    corrected = False
    for word in dict.fromkeys(re.findall(r"(?<![\w./:@-])[^\W\d_]{4,}(?![\w/@-])", re.sub(r"https?://\S+", " ", query))):
        lowered = word.lower()
        if lowered in _STOPWORDS or lowered in counts or _stem(lowered) in {_stem(known) for known in counts}:
            continue
        # The first letter is rarely wrong, and a different one usually means another word.
        close = get_close_matches(lowered, [known for known in frequent if known[0] == lowered[0]], n=1, cutoff=0.8)
        if close:
            result = re.sub(rf"\b{re.escape(word)}\b", close[0], result)
            corrected = True
    if corrected:  # the short words of such a question are often mistyped too
        result = re.sub(r"(?i)\b(?:teh|hte|wat|waht|whta|si|fo|adn|nad|taht)\b ?", "", result)
    return result


def matched_terms(terms: set[str], text: str) -> int:
    return len(terms & _tokens(text.replace("_", " ")))


def _chunks(text: str) -> list[str]:
    chunks: list[str] = []
    for sentence in re.split(r"(?<=[.!?。！？])\s+|\n+", text):
        sentence = sentence.strip()
        while len(sentence) > _CHUNK_CHARS:
            cut = sentence.rfind(" ", _CHUNK_CHARS // 2, _CHUNK_CHARS)
            cut = cut if cut > 0 else _CHUNK_CHARS
            chunks.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if sentence:
            chunks.append(sentence)
    return chunks


_MARKER = re.compile(r"\[(?:page|slide|notes|sheet) [^\]\n]{1,80}\]")
_QUANTITY = re.compile(r"\b(?:how (?:many|much|long|big|old|far|large|tall|fast|high)|number|size|year|price|cost|percentage|port|code|version|point|temperature|height|weight|length|distance|population|date|limit)\b", re.I)
# Pages often state a fact with another verb than the question does.
_RELATED = [{_stem(word) for word in group.split()} for group in (
    "created creator designed designer developed founded founder invented inventor author wrote written discovered discoverer",
    "released release launched published introduced",
    "located location headquarters headquartered based",
    "cost costs price priced pricing",
    "height high tall elevation",
    "born birth",
    "long length",
)]
_WHEN = re.compile(r"\b(?:when|what (?:year|date))\b", re.I)
_DATE = re.compile(r"\b(?:1\d|20)\d\d\b")
_NUMBER = re.compile(r"\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b", re.I)
_REFERENCE = re.compile(r"^\W*↑|\bRetrieved\b|\bArchived from\b|\b(?:ISBN|doi)\b|Privacy policy|Create account Log in|move to sidebar|\bToggle\b")
_ARTEFACTS = re.compile(r"\s?\[ (?:\d{1,3}|[a-z]|edit|update|citation needed) \]")


def relevance(query: str, documents: list[tuple[str, str]]) -> list[float]:
    """Score ``(title, text)`` pairs against ``query`` between 0 and 1.

    Words that few of the documents contain count most, and a title about the
    query counts more than a passing mention in the text.
    """
    terms = query_terms(query)
    titles = [_tokens(re.sub(r"\s+[-|–—]\s+[^-|–—]+$", "", title).replace("_", " ")) - _STOPWORDS for title, _ in documents]
    texts = [_tokens(text.replace("_", " ")) for _, text in documents]
    frequency = {term: sum(term in title or term in text for title, text in zip(titles, texts, strict=True)) for term in terms}
    # Names and numbers ("Rust", "3.13") say what the question is about.
    names = {_stem(word.lower()) for word in re.findall(r"(?<=\s)(?:[A-Z][\w.+#-]*|\d[\w.]*)", query)}
    weight = {term: math.log(1 + len(documents) / count) * (2.0 if term in names else 1.0) for term, count in frequency.items() if count}
    total = sum(weight.values())
    if not total:
        return [0.0] * len(documents)
    scores = []
    for title, text in zip(titles, texts, strict=True):
        coverage = sum(value * (1.0 if term in title else 0.6 if term in text else 0.0) for term, value in weight.items()) / total
        about = len(title & terms) / len(title) if title else 0.0
        subject = 0.3 if title and title <= names else 0.0  # the page about the thing itself
        scores.append(min(1.0, 0.75 * coverage + 0.25 * about + subject))
    return scores


def relevant_excerpt(text: str, query: str, max_chars: int, title: str = "") -> tuple[str, bool]:
    """Return the passages of ``text`` that best match ``query``, in page order.

    The flag is ``False`` when no query term occurs; the excerpt is then simply
    the beginning of the text. Words in the page's ``title`` count less: the
    whole page is about them, so they do not tell its passages apart.
    """
    text = _ARTEFACTS.sub("", text)
    terms = query_terms(query)
    chunks = _chunks(text)
    tokens = [_tokens(chunk) for chunk in chunks]
    matches = [terms & found for found in tokens] if terms else []
    frequency: dict[str, int] = {}
    for matched in matches:
        for term in matched:
            frequency[term] = frequency.get(term, 0) + 1
    if not frequency:
        return clip(text.strip(), max_chars), False
    topic = _tokens(title)
    weight = {term: math.log(1 + len(chunks) / count) * (0.25 if term in topic else 1.0) for term, count in frequency.items()}
    # Menus and reference lists repeat keywords without stating facts, so prose
    # is preferred; summaries and fact boxes come early in a page.
    scores = [
        sum(weight[term] for term in matched)
        * (0.3 if _REFERENCE.search(chunk) else 1.0 if chunk.endswith((".", "!", "?", "。")) else 0.6)
        * (1.0 + 0.4 * math.exp(-index / 20))
        for index, (chunk, matched) in enumerate(zip(chunks, matches, strict=True))
    ]
    for group in _RELATED:
        asked = terms & group
        if asked:
            bonus = 0.8 * max((weight.get(term, 0.0) for term in asked), default=0.0) or 1.0
            scores = [score + bonus if score and not asked & found and group & found else score for score, found in zip(scores, tokens, strict=True)]
    words = [word for word in re.findall(r"\w+", query.lower())]
    phrases = [f"{first} {second}" for first, second in zip(words, words[1:], strict=False) if {_stem(first), _stem(second)} <= terms - topic]
    if phrases:
        scores = [score * (1.3 if any(phrase in chunk.lower() for phrase in phrases) else 1.0) for score, chunk in zip(scores, chunks, strict=True)]
    if _WHEN.search(query) or _QUANTITY.search(query):  # the answer contains a date or number
        expected = _DATE if _WHEN.search(query) else _NUMBER
        asked_numbers = re.compile("|".join([_MARKER.pattern, *(re.escape(number) for number in re.findall(r"\d+(?:\.\d+)*", query))]))
        scores = [score * (1.6 if expected.search(asked_numbers.sub("", chunk)) else 1.0) for score, chunk in zip(scores, chunks, strict=True)]
    # Documents mark pages and sheets; keep the mark so passages can be cited.
    markers: list[str] = []
    for chunk in chunks:
        found = _MARKER.findall(chunk)
        markers.append(found[-1] if found else (markers[-1] if markers else ""))
    order = sorted((index for index, score in enumerate(scores) if score > 0), key=lambda index: (-scores[index], index))
    best = scores[order[0]]
    selected: set[int] = set()
    used = 0

    def add(index: int) -> None:
        nonlocal used
        cost = len(chunks[index]) + 4 + len(markers[index])
        if index not in selected and used + cost <= max_chars:
            selected.add(index)
            used += cost

    for index in order:
        if scores[index] < best * 0.4 or used >= max_chars:
            break
        add(index)
    for index in order[:3]:  # a little context around the strongest passages
        for neighbor in (index + 1, index - 1):
            if index in selected and 0 <= neighbor < len(chunks):
                add(neighbor)
    if not selected:
        return clip(chunks[order[0]], max_chars), True
    parts: list[str] = []
    previous: int | None = None
    for index in sorted(selected):
        if previous is not None:
            parts.append(" " if index == previous + 1 else " … ")
        if markers[index] and markers[index] not in chunks[index] and (previous is None or markers[previous] != markers[index]):
            parts.append(markers[index] + " ")
        parts.append(chunks[index])
        previous = index
    return "".join(parts), True


def matching_row(query: str, tables: list, title: str = "") -> str | None:
    """Return the ``label | value`` table row that answers ``query``, if there is one.

    Only rows whose label matches count: a value that repeats the question's
    words does not answer it.
    """
    terms = query_terms(query) - _tokens(title)
    related = set().union(*(group for group in _RELATED if group & terms)) - terms if terms else set()
    best: tuple[float, str] | None = None
    for table in tables:
        for row in table if isinstance(table, list) else []:
            cells = [" ".join(_ARTEFACTS.sub("", str(cell)).split()) for cell in row] if isinstance(row, list) else []
            if len(cells) < 2 or not cells[0] or not any(cells[1:]) or len(cells[0]) > 60:
                continue
            label = _tokens(cells[0])
            score = (2.0 * len(label & terms) + 1.5 * len(label & related)) / (1 + 0.2 * len(label))
            if score > 0 and (best is None or score > best[0]):
                best = (score, " | ".join(cell for cell in cells[:8] if cell))
    return clip(best[1], 300) if best else None


def text_view(text: str, *, max_chars: int, offset: int = 0, query: str | None = None) -> dict[str, Any]:
    """Return query passages, or one resumable window, of a long text."""
    view: dict[str, Any] = {"total_chars": len(text)}
    if query:
        excerpt, matched = relevant_excerpt(text, query, max_chars if len(text) else 0)
        if not matched:
            excerpt = clip(excerpt, min(max_chars, 1_000))
            view["notice"] = "The query terms do not occur on this page; only its beginning is shown."
        view.update(text=excerpt, query_matched=matched)
        return view
    end = min(len(text), offset + max_chars)
    if end < len(text):
        boundary = text.rfind(" ", offset + max_chars // 2, end)
        end = boundary + 1 if boundary > 0 else end
    view.update(text=text[offset:end], offset=offset)
    if end < len(text):
        view["next_offset"] = end
        view["notice"] = "Truncated. Prefer a query to get only relevant passages; use offset=next_offset to continue."
    elif offset and offset >= len(text):
        view["notice"] = "offset is past the end of the text."
    return view


def take_within(items: list, max_chars: int) -> list:
    """Return the longest prefix of ``items`` whose serialized size fits the budget."""
    used = 2
    for index, item in enumerate(items):
        used += serialized_size(item) + 1
        if used > max_chars:
            return items[:index]
    return items


def _cap(value: object, strings: int, entries: int) -> object:
    if isinstance(value, dict):
        return {clip(key, 100): _cap(item, strings, entries) for key, item in list(value.items())[: max(entries, 12)]}
    if isinstance(value, (list, tuple)):
        return [_cap(item, strings, entries) for item in list(value)[:entries]]
    if isinstance(value, str):
        # A shortened URL is worse than none: it sends the agent to a wrong page.
        if value.startswith(("http://", "https://")) and len(value) > strings:
            return value if len(value) <= 300 else ""
        return clip(value, strings)
    return value


def fit(payload: dict, max_chars: int) -> dict:
    """Guarantee that ``payload`` serializes within ``max_chars``."""
    if serialized_size(payload) <= max_chars:
        return payload
    for strings, entries in ((4_000, 50), (2_000, 30), (1_000, 20), (500, 12), (250, 8), (120, 5), (60, 3), (30, 2)):
        candidate = _cap(payload, strings, entries)
        candidate["truncated"] = True  # type: ignore[index]
        if serialized_size(candidate) <= max_chars:
            return candidate  # type: ignore[return-value]
    return {"truncated": True, "error": "response exceeded max_chars; raise max_chars"}


def _compact_source(source: object, include_detail: bool) -> dict:
    if not isinstance(source, dict):
        return {}
    compact = {key: source[key] for key in ("id", "url", "trust_score", "published_at") if source.get(key) is not None}
    if source.get("title"):
        compact["title"] = clip(source["title"], 120)
    if not include_detail:
        return compact  # the answer already quotes the snippet
    compact["snippet"] = clip(source.get("snippet"), 900)
    structured = source.get("structured_data")
    if isinstance(structured, dict):
        detail: dict[str, object] = {}
        for name, width, count in (("evidence_segments", 300, 8), ("connector_fields", 200, 12)):
            if isinstance(structured.get(name), dict):
                detail[name] = {str(key): clip(value, width) for key, value in list(structured[name].items())[:count]}
        media = compact_media(structured.get("media"))
        if media:
            detail["media"] = media
        if detail:
            compact["structured_data"] = detail
    return compact


def _merge_citations(citations: list[dict]) -> list[dict]:
    """Join neighbouring spans with the same source; a heading that cites every source says nothing."""
    every = {source_id for item in citations for source_id in item["source_ids"]}
    merged: list[dict] = []
    for item in citations:
        if len(citations) > 1 and len(every) > 1 and set(item["source_ids"]) == every:
            continue
        if merged and merged[-1]["source_ids"] == item["source_ids"] and item["claim_span"][0] - merged[-1]["claim_span"][1] <= 1:
            merged[-1]["claim_span"] = [merged[-1]["claim_span"][0], item["claim_span"][1]]
        else:
            merged.append(dict(item))
    return merged


def compact_media(media: object, transcript_chars: int = 1_500) -> dict:
    if not isinstance(media, dict):
        return {}
    fields = ("title", "author", "author_name", "provider_name", "publishDate", "uploadDate", "lengthSeconds", "viewCount", "transcript_language")
    compact: dict[str, object] = {key: clip(media[key], 200) for key in fields if media.get(key) not in (None, "")}
    if transcript_chars and isinstance(media.get("transcript"), str):
        compact["transcript"] = clip(media["transcript"], transcript_chars)
    return compact


def compact_research(
    payload: object,
    *,
    include_all_evidence: bool = False,
    max_total_chars: int | None = None,
    max_answer_chars: int | None = None,
    max_sources: int | None = None,
) -> dict:
    """Reduce a solve response to the answer, its sources, and what to do next."""
    if not isinstance(payload, dict):
        return {"status": "failed", "error": "invalid research response"}
    budget = max_total_chars or (24_000 if include_all_evidence else 8_000)
    if payload.get("status") == "failed":
        return fit({**payload, "error": clip(payload.get("error"), 500)}, budget)

    result: dict[str, Any] = {key: payload[key] for key in ("execution_id", "plan_id", "mode", "evidence_score", "stop_reason") if payload.get(key) is not None}
    insufficient = bool(payload.get("insufficient_evidence"))
    result["insufficient_evidence"] = insufficient
    answer = str(payload.get("answer") or "")
    answer_limit = min(max_answer_chars or budget, budget * 7 // 10)
    result["answer"] = answer if len(answer) <= answer_limit else answer[:answer_limit]
    if len(answer) > answer_limit:
        result["answer_truncated"] = True
        result["answer_total_chars"] = len(answer)

    sources = [item for item in payload.get("sources") or [] if isinstance(item, dict)]
    sources.sort(key=lambda item: item.get("cited") is False)  # stable: cited evidence first
    if not include_all_evidence:
        sources = [item for item in sources if item.get("cited") is not False]
    limit = max_sources or (14 if include_all_evidence else 10)
    result["sources"] = [_compact_source(item, include_all_evidence) for item in sources[:limit]]
    kept = {item.get("id") for item in result["sources"]}
    result["citations"] = _merge_citations([
        {"claim_span": item["claim_span"], "source_ids": ids}
        for item in payload.get("citations") or []
        if isinstance(item, dict) and item.get("claim_span") and item["claim_span"][1] <= len(result["answer"])
        and (ids := [source_id for source_id in item.get("source_ids") or [] if source_id in kept])
    ])[:60]
    if payload.get("conflicts"):
        result["conflicts"] = [
            {"field": item.get("field"), "observations": (item.get("observations") or [])[:6]}
            for item in payload["conflicts"][:5] if isinstance(item, dict)
        ]
    if payload.get("evidence_gaps"):
        result["evidence_gaps"] = [clip(item, 400) for item in payload["evidence_gaps"][:8]]
    if insufficient:
        result["next_step"] = "Evidence is insufficient. Try at most one narrower query, then report the gap instead of repeating this search."
        if payload.get("next_research_actions"):
            result["suggested_queries"] = [clip(item, 200) for item in payload["next_research_actions"][:2]]
    elif result.get("evidence_gaps"):
        result["next_step"] = "Answer only what the evidence supports and state the gaps. For a missing fact, make at most one narrower query."
    elif result["sources"]:
        result["next_step"] = "Answer from this result. If one specific fact is missing, call agentweb_extract_page on one source with a query."
    if include_all_evidence:
        trace = payload.get("research_trace")
        if isinstance(trace, dict):
            result["research_trace"] = {"queries": list(trace.get("queries") or [])[:20], **{key: trace[key] for key in ("candidate_count", "ranked_count", "selected_count", "stop_reason") if key in trace}}

    # Shed secondary detail before touching the answer.
    if serialized_size(result) > budget:
        result["truncated"] = True
        result.pop("research_trace", None)
        for source in result["sources"]:
            source.pop("structured_data", None)
        for key, share in (("conflicts", 12), ("evidence_gaps", 12), ("suggested_queries", 12), ("citations", 10), ("sources", 3)):
            if result.get(key):
                result[key] = take_within(result[key], budget // share)
    if serialized_size(result) > budget:
        result["answer_truncated"] = True
        result.setdefault("answer_total_chars", len(answer))
        while serialized_size(result) > budget and len(result["answer"]) > 40:
            result["answer"] = result["answer"][: len(result["answer"]) * 7 // 8]
        result["citations"] = [item for item in result["citations"] if item["claim_span"][1] <= len(result["answer"])]
    return fit(result, budget)


def attach_text(result: dict, text: str, *, max_chars: int, offset: int = 0, query: str | None = None, text_limit: int | None = None) -> dict:
    """Add as much text as the budget allows without ever skipping characters between windows."""
    for key in ("media", "description", "trust_score"):
        if serialized_size(result) <= max_chars // 2:
            break
        result = {name: value for name, value in result.items() if name != key}  # the text matters more
    if serialized_size(result) > max_chars // 2 and result.get("parse_warnings"):
        result = {**result, "parse_warnings": [clip(result["parse_warnings"][0], 90)]}  # why text is missing must stay visible
    result = fit(result, max_chars // 2)
    room = max(50, max_chars - serialized_size(result) - 250)
    room = min(room, text_limit) if text_limit else room
    while True:
        combined = {**result, **text_view(text, max_chars=room, offset=offset, query=query)}
        # Escaped characters (quotes, newlines) can make the JSON longer than the text.
        if serialized_size(combined) <= max_chars or room <= 10:
            return combined
        room = max(10, room * 3 // 4)


def compact_page(
    page: dict,
    *,
    max_chars: int = 6_000,
    offset: int = 0,
    query: str | None = None,
    include_links: bool = False,
) -> dict:
    """Reduce an extracted page to metadata plus passages or one text window."""
    result: dict[str, Any] = {key: page[key] for key in ("url", "status", "confidence", "trust_score") if page.get(key) is not None}
    if page.get("title"):
        result["title"] = clip(page["title"], 200)
    if page.get("description") and not offset:
        result["description"] = clip(page["description"], 300)
    if page.get("parse_warnings"):
        result["parse_warnings"] = [clip(item, 200) for item in page["parse_warnings"][:5]]
    if isinstance(page.get("data"), dict):
        result["data"] = {
            key: {name: clip(item, 200) if isinstance(item, str) else item for name, item in value.items() if name != "source_span"} if isinstance(value, dict) else value
            for key, value in list(page["data"].items())[:20]
        }
    media = compact_media(page.get("media"), transcript_chars=0)  # transcripts are part of the text
    if media:
        result["media"] = media
    links = page.get("links") if isinstance(page.get("links"), list) else []
    if links:
        result["link_count"] = len(links)
    if include_links:
        result["links"] = take_within([link for link in links if isinstance(link, str) and len(link) <= 300], max_chars // 2)
    return attach_text(result, str(page.get("text") or ""), max_chars=max_chars, offset=offset, query=query)
