"""Offline citation fixture: a small stand-in for the Semantic Scholar search. No network."""
from __future__ import annotations

from typing import Any

OFFLINE_CORPUS = [
    {"title": "Attention Is All You Need", "year": 2017, "paperId": "fixture-1"},
    {"title": "Deep Residual Learning for Image Recognition", "year": 2016, "paperId": "fixture-2"},
    {"title": "Language Models are Few-Shot Learners", "year": 2020, "paperId": "fixture-3"},
]


def offline_lookup(title: str) -> list[dict[str, Any]]:
    """Return every fixture paper as a candidate; decide_match does the matching."""
    return OFFLINE_CORPUS
