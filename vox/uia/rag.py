"""Element RAG: pick the K on-screen elements most relevant to an utterance."""
from __future__ import annotations

import re

from rapidfuzz import fuzz

from vox.uia.snapshot import Element

ROLE_HINTS = {
    "button": {"Button", "SplitButton"}, "box": {"Edit", "ComboBox"}, "field": {"Edit"},
    "search": {"Edit"}, "type": {"Edit", "Document"}, "write": {"Edit", "Document"},
    "tab": {"TabItem"}, "link": {"Hyperlink"}, "check": {"CheckBox"}, "tick": {"CheckBox"},
    "dropdown": {"ComboBox"}, "menu": {"MenuItem"}, "option": {"RadioButton", "ListItem", "ComboBox"},
    "item": {"ListItem", "TreeItem", "DataItem"}, "email": {"ListItem", "DataItem"},
}
STOP = {"the", "a", "an", "on", "in", "into", "to", "please", "click", "press", "tap", "hit", "open", "select",
        "type", "can", "you", "me", "my", "that", "this", "it", "and", "then", "of", "for", "with", "go"}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]


def score(utterance: str, el: Element) -> float:
    words = " ".join(_tokens(utterance))
    hay = f"{el.name} {el.automation_id} {el.value}".lower()
    s = fuzz.token_set_ratio(words, hay) if words and hay.strip() else 0.0
    s = max(s, 0.6 * fuzz.partial_ratio(words, hay)) if words and hay.strip() else s
    s += 0.25 * fuzz.token_set_ratio(words, el.parent.lower()) if el.parent else 0
    low = utterance.lower()
    for hint, roles in ROLE_HINTS.items():
        if re.search(rf"\b{hint}", low) and el.role in roles:
            s += 25
    if el.role in {"Text"}:
        s -= 10
    return s


def top_k_elements(utterance: str, elements: list[Element], k: int = 15) -> list[Element]:
    if not elements:
        return []
    ranked = sorted(elements, key=lambda e: score(utterance, e), reverse=True)
    return ranked[:k]
