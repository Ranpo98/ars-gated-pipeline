"""Safeguard #1: citation verification (Semantic Scholar API + Levenshtein fuzzy matching).

Spec (from ARS deep-research/references/semantic_scholar_api_protocol.md):
- Title normalization: lowercase + strip punctuation
- sim = Levenshtein_similarity(norm(query), norm(result))
- ACCEPT if and only if sim >= 0.70 (PaperOrchestra threshold, hard-coded)
- DOI hit but title sim < 0.70 → DOI_MISMATCH in the standalone matcher
- Multiple results all >= 0.70 → pick the one whose year matches
- S2 being unavailable does not raise here. This port has no WebSearch fallback, so the
  pipeline gate (gates.py) counts an unavailable lookup as an unverified citation.

The pure-algorithm parts (normalize / levenshtein / routing decision) need no network and are unit-testable offline.
"""
from __future__ import annotations

import re
import string
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable

_PUNCT_RE = re.compile(f"[{re.escape(string.punctuation)}]")
_WS_RE = re.compile(r"\s+")


def normalize_title(title: str) -> str:
    """Lowercase + strip punctuation + collapse whitespace. The normalization the spec prescribes."""
    t = title.lower()
    t = _PUNCT_RE.sub(" ", t)
    t = _WS_RE.sub(" ", t)
    return t.strip()


def _levenshtein_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(
                min(
                    prev[j] + 1,        # deletion
                    cur[j - 1] + 1,     # insertion
                    prev[j - 1] + (ca != cb),  # substitution
                )
            )
        prev = cur
    return prev[-1]


def levenshtein_similarity(a: str, b: str) -> float:
    """Normalized Levenshtein similarity in [0,1]. Two empty strings count as identical."""
    na, nb = normalize_title(a), normalize_title(b)
    if not na and not nb:
        return 1.0
    dist = _levenshtein_distance(na, nb)
    return 1.0 - dist / max(len(na), len(nb))


class MatchStatus(str, Enum):
    S2_VERIFIED = "S2_VERIFIED"
    S2_NOT_FOUND = "S2_NOT_FOUND"        # no verified title match
    DOI_MISMATCH = "DOI_MISMATCH"        # SERIOUS: DOI Misdirection
    API_UNAVAILABLE = "API_UNAVAILABLE"  # the pipeline treats this as unverified


@dataclass
class S2Result:
    status: MatchStatus
    similarity: float = 0.0
    matched_title: str | None = None
    matched_year: int | None = None
    paper_id: str | None = None
    detail: str = ""


THRESHOLD = 0.70  # hard-coded, do not change


def decide_match(
    query_title: str,
    candidates: list[dict[str, Any]],
    *,
    query_year: int | None = None,
    doi_lookup: bool = False,
) -> S2Result:
    """Pure function: given a query title and the candidate list returned by S2, decide per the spec.

    candidates look like [{"title":..., "year":..., "paperId":...}, ...]
    Unit-testable offline (makes no network request).
    """
    if candidates is None:
        return S2Result(MatchStatus.API_UNAVAILABLE, detail="S2 API unavailable; citation remains unverified")

    scored = [
        (levenshtein_similarity(query_title, c.get("title", "")), c) for c in candidates
    ]
    passing = [(s, c) for s, c in scored if s >= THRESHOLD]

    if not passing:
        if doi_lookup and candidates:
            # DOI hit but title does not match → known hallucination pattern #5
            best = max(scored, key=lambda x: x[0]) if scored else (0.0, {})
            return S2Result(
                MatchStatus.DOI_MISMATCH,
                similarity=best[0],
                matched_title=best[1].get("title"),
                detail="DOI hit but title similarity < 0.70 (DOI Misdirection, marked SERIOUS)",
            )
        return S2Result(
            MatchStatus.S2_NOT_FOUND,
            detail="0 results with sim>=0.70; citation remains unverified",
        )

    # Multiple pass → pick the year match; otherwise take the highest similarity
    if query_year is not None:
        year_matched = [(s, c) for s, c in passing if c.get("year") == query_year]
        if year_matched:
            passing = year_matched
    best_sim, best = max(passing, key=lambda x: x[0])
    return S2Result(
        MatchStatus.S2_VERIFIED,
        similarity=best_sim,
        matched_title=best.get("title"),
        matched_year=best.get("year"),
        paper_id=best.get("paperId"),
        detail="S2 existence check passed",
    )


class CitationVerifier:
    """Citation verifier for the Semantic Scholar Graph API.

    A 429 response is retried up to `max_attempts` times in total. The wait follows
    Retry-After when the server sends it, otherwise 2, 4, 8, 16 s, capped at 30 s.
    A 5xx or network error returns API_UNAVAILABLE, which the pipeline gate blocks.
    An injected `lookup(title)` replaces the network call (offline runs and tests).
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        lookup: Callable[[str], list[dict] | None] | None = None,
        max_attempts: int = 5,
    ):
        self.api_key = api_key
        self.base_url = base_url or "https://api.semanticscholar.org/graph/v1"
        self.lookup = lookup
        self.max_attempts = max_attempts

    @staticmethod
    def _retry_delay(retry_after: str | None, attempt: int) -> float:
        try:
            return min(max(float(retry_after), 0.0), 30.0)
        except (TypeError, ValueError):
            return min(2.0 * 2 ** attempt, 30.0)

    def _headers(self) -> dict[str, str]:
        return {"x-api-key": self.api_key} if self.api_key else {}

    async def search_title(self, title: str) -> list[dict] | None:
        """Return the candidate list; on a network/5xx error return None (= API_UNAVAILABLE)."""
        if self.lookup is not None:
            return self.lookup(title)

        import httpx

        url = f"{self.base_url}/paper/search"
        params = {"query": title, "limit": 5,
                  "fields": "title,authors,year,externalIds,venue,publicationDate"}
        for attempt in range(self.max_attempts):
            try:
                async with httpx.AsyncClient(timeout=15) as client:
                    r = await client.get(url, params=params, headers=self._headers())
                if r.status_code == 429:
                    import asyncio

                    if attempt + 1 < self.max_attempts:
                        await asyncio.sleep(self._retry_delay(r.headers.get("Retry-After"), attempt))
                    continue
                if r.status_code >= 500:
                    return None
                r.raise_for_status()
                return r.json().get("data", [])
            except Exception:
                return None
        return None

    async def verify(self, title: str, *, year: int | None = None) -> S2Result:
        candidates = await self.search_title(title)
        return decide_match(title, candidates, query_year=year)
