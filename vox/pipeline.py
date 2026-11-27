"""End-to-end pipeline: audio/text -> router -> snapper -> executor, with timings and confirmation."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from vox.calls import Call
from vox.grounding.entities import EntityIndex
from vox.grounding.snapper import snap_calls
from vox.tools import system
from vox.tools.registry import DESTRUCTIVE_WORDS, TIER1_NAMES, TIER2_NAMES, is_destructive, is_enter
from vox.uia.actions import execute_uia
from vox.uia.rag import top_k_elements

YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "do it", "confirm", "go ahead", "okay", "ok"}
NOT_CAUGHT = "Sorry, I didn't catch that."
NOTHING_TO_CONFIRM = "There's nothing to confirm right now."
CANCELLED = "Okay, cancelled."


@dataclass
class Result:
    transcript: str
    calls: list[Call] = field(default_factory=list)
    spoken: str = ""
    timings_ms: dict[str, float] = field(default_factory=dict)
    executed: bool = False
    window: str = ""


NO_WORDS = {"no", "nope", "nah", "not", "don't", "dont", "cancel", "stop", "wait", "never", "unsure", "maybe"}


def is_bare_answer(text: str) -> bool:
    """The whole utterance is just a yes/no-style answer ("No.", "okay", "cancel")."""
    t = " ".join(re.findall(r"[a-z']+", text.lower()))
    return t in YES_WORDS or t in NO_WORDS


def is_yes(text: str) -> bool:
    """Yes only if a yes-word appears as whole words and nothing hedges or negates."""
    import re

    words = re.findall(r"[a-z']+", (text or "").lower())
    if not words or any(w in NO_WORDS for w in words):
        return False
    joined = " " + " ".join(words) + " "
    return any(f" {w} " in joined for w in YES_WORDS)


def describe_target(call: Call) -> str:
    a = call.args
    if call.name == "delete_file":
        f = system.resolve_file(a.get("path", ""))
        if f is not None:
            return f"{f.name} in {f.parent.name or f.parent}"
    if "path" in a:
        return Path(a["path"]).name or a["path"]
    if "name" in a:
        return a["name"]
    if "keys" in a:
        return a["keys"]
    return call.name.replace("_", " ")


def confirm_prompt(call: Call) -> str:
    verbs = {"delete_file": "Delete", "close_app": "Close", "lock_screen": "Lock the computer",
             "press_keys": "Press", "type_text": "Type and send", "type_into": "Type and submit"}
    v = verbs.get(call.name, call.name)
    if call.name == "lock_screen":
        return "Lock the computer?"
    if call.name in {"type_text", "type_into"}:
        return f"{v} \"{call.args.get('text', '')}\"?"
    return f"{v} {describe_target(call)}?"


def _risky_label(name: str) -> bool:
    import re

    n = (name or "").lower()
    return any(re.search(r"\b" + re.escape(w) + r"\b", n) for w in DESTRUCTIVE_WORDS)


def confirmation_needed(calls: list[Call], i: int, by_id: dict, window: str = "") -> str | None:
    """Spoken question to ask before calls[i], or None if it is safe to run."""
    call = calls[i]
    if call.name in {"click", "select_option"}:
        el = by_id.get(call.args.get("element_id"))
        label = el.name if el is not None else ""
        if el is not None and (_risky_label(label) or _risky_label(getattr(el, "automation_id", ""))):
            where = f" in {window}" if window else ""
            return f'Click "{label}"{where}?'
        return None
    if call.name in {"type_text", "type_into"}:
        followed_by_enter = i + 1 < len(calls) and is_enter(calls[i + 1])
        if is_destructive(call) or followed_by_enter:
            return f'Type and send "{call.args.get("text", "").strip()}"?'
        return None
    if is_enter(call) and i > 0 and calls[i - 1].name in {"type_text", "type_into"}:
        return None  # already confirmed together with the typing
    return confirm_prompt(call) if is_destructive(call) else None


class Pipeline:
    def __init__(self, asr=None, router=None, tts=None, index: EntityIndex | None = None, dry_run: bool = False,
                 confirm: Callable[[str], bool] | None = None, snapshot: Callable | None = None,
                 use_snapper: bool = True, k: int = 15, on_update: Callable[[Result], None] | None = None):
        self.asr, self.router, self.tts = asr, router, tts
        self.index = index or EntityIndex()
        self.dry_run, self.confirm = dry_run, confirm or (lambda prompt: False)
        self.snapshot = snapshot or self._default_snapshot
        self.use_snapper, self.k = use_snapper, k
        self.on_update = on_update or (lambda r: None)
        if self.index.apps:
            system.app_paths.update(self.index.apps)

    @staticmethod
    def _default_snapshot():
        from vox.uia.snapshot import snapshot_foreground

        return snapshot_foreground()

    def _say(self, text: str) -> None:
        if self.tts is not None and text:
            try:
                self.tts.speak(text)
            except Exception as e:  # never crash the loop on audio errors
                print(f"[vox] tts error: {e}")

    def handle_audio(self, audio) -> Result:
        t0 = time.perf_counter()
        text = self.asr.transcribe(audio) if audio is not None and len(audio) else ""
        asr_ms = (time.perf_counter() - t0) * 1000
        res = self.handle_text(text)
        res.timings_ms["asr"] = asr_ms
        res.timings_ms["total"] += asr_ms
        return res

    def handle_text(self, text: str) -> Result:
        T: dict[str, float] = {k: 0.0 for k in ("asr", "snapshot", "router", "snap", "exec", "total")}
        res = Result(transcript=(text or "").strip(), timings_ms=T)
        if len(res.transcript.strip(" .,!?")) < 2:
            res.spoken = NOT_CAUGHT
            self._say(res.spoken)
            self.on_update(res)
            return res
        if is_bare_answer(res.transcript):  # a late "yes"/"no" must never become a command
            res.spoken = NOTHING_TO_CONFIRM
            self._say(res.spoken)
            self.on_update(res)
            return res

        t = time.perf_counter()
        try:
            window, elements = self.snapshot()
        except Exception:
            window, elements = "", []
        T["snapshot"] = (time.perf_counter() - t) * 1000
        res.window = window
        shown = top_k_elements(res.transcript, elements, k=self.k)

        t = time.perf_counter()
        calls = self.router.route(res.transcript, window, shown)
        T["router"] = (time.perf_counter() - t) * 1000

        t = time.perf_counter()
        if self.use_snapper:
            calls = snap_calls(calls, self.index, shown, utterance=res.transcript)
        T["snap"] = (time.perf_counter() - t) * 1000
        res.calls = calls
        self.on_update(res)

        t = time.perf_counter()
        by_id = {e.id: e for e in shown}
        replies = []
        for i, call in enumerate(calls):
            if call.name == "delete_file" and system.resolve_file(call.args.get("path", "")) is None:
                replies.append(system.UNKNOWN_FILE)
                break
            question = confirmation_needed(calls, i, by_id, window)
            if question and not self.confirm(question):
                replies.append(CANCELLED)
                break
            try:
                if call.name in TIER2_NAMES:
                    replies.append(execute_uia(call, by_id, dry_run=self.dry_run))
                elif call.name in TIER1_NAMES:
                    if call.name == "read_screen":
                        texts = [e.name for e in elements if e.name][:40]
                        replies.append(". ".join(texts) if texts else "There's nothing to read.")
                    else:
                        replies.append(system.execute_system(call, dry_run=self.dry_run))
                res.executed = res.executed or call.name != "unsupported"
            except Exception as e:
                replies.append(f"That didn't work: {type(e).__name__}")
        T["exec"] = (time.perf_counter() - t) * 1000
        T["total"] = sum(v for k, v in T.items() if k != "total")
        res.spoken = ". ".join(r.rstrip(".") for r in replies) + "." if replies else ""
        self.on_update(res)
        self._say(res.spoken)
        return res
