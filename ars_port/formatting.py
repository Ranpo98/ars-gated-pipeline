"""Check the formatter's output against the draft that passed the final integrity gate."""
from __future__ import annotations

from .schemas import FormattedManuscript, PaperDraft, manuscript_text


def _normalized(text: str) -> str:
    return " ".join(text.split())


def formatting_problems(draft: PaperDraft, formatted: FormattedManuscript) -> list[str]:
    """The formatter runs after the final gate, so it may change whitespace only."""
    problems: list[str] = []
    if formatted.title != draft.title:
        problems.append("formatter changed the title")
    if formatted.cited_keys != draft.cited_keys:
        problems.append("formatter changed the cited keys")
    if _normalized(formatted.text) != _normalized(manuscript_text(draft)):
        problems.append("formatter changed the text")
    return problems
