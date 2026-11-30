"""Prompt building and output parsing in FunctionGemma's native call syntax.

Call syntax (from the model's chat_template.jinja):
    <start_function_call>call:NAME{key:<escape>text<escape>,n:30,flag:true}<end_function_call>
Several calls are concatenated; the template then emits <start_function_response>.
"""
from __future__ import annotations

import os
import re

from vox.calls import Call
from vox.tools.registry import schema, validate_call
from vox.uia.snapshot import Element

CALL_START = "<start_function_call>"
CALL_END = "<end_function_call>"
RESP_START = "<start_function_response>"
ESC = "<escape>"
MAX_CALLS = 3

SYSTEM = (
    "You are a model that can do function calling with the following functions. "
    "You control a Windows laptop for the user. Choose the function calls that do what the command asks, "
    "at most 3, in order. Use on-screen element ids from the Elements list for click/type_into/focus/"
    "select_option/read_element. Use unsupported when nothing fits."
)

UNSUPPORTED_PARSE = [Call("unsupported", {"reason": "parse"})]


# v3: list the retrieved elements in screen (id) order, so "the second one" is countable. v1/v2 adapters were
# trained on relevance order: evaluate them with VOX_ELEMENT_ORDER=rank.
ORDER_BY_ID = os.environ.get("VOX_ELEMENT_ORDER", "id") == "id"


def user_content(text: str, window: str, elements: list[Element]) -> str:
    lines = [f"Window: {window or 'Desktop'}"]
    if elements:
        lines.append("Elements:")
        els = sorted(elements, key=lambda e: e.id) if ORDER_BY_ID else elements
        lines.extend(e.line() for e in els)
    else:
        lines.append("Elements: none")
    lines.append(f"Command: {text.strip()}")
    return "\n".join(lines)


QWEN_END = "<|im_end|>"


def family(base: str) -> str:
    """'gemma' for FunctionGemma (native call tokens), else 'qwen' (same call syntax as plain text)."""
    return "gemma" if "gemma" in str(base).lower() else "qwen"


def build_messages(text: str, window: str, elements: list[Element], fam: str = "gemma") -> list[dict]:
    return [
        {"role": "developer" if fam == "gemma" else "system", "content": SYSTEM},
        {"role": "user", "content": user_content(text, window, elements)},
    ]


def _fmt(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return f"{ESC}{v}{ESC}"


def render_calls(calls: list[Call]) -> str:
    out = []
    for c in calls:
        inner = ",".join(f"{k}:{_fmt(v)}" for k, v in sorted(c.args.items()))
        out.append(f"{CALL_START}call:{c.name}{{{inner}}}{CALL_END}")
    return "".join(out)


def render_target(calls: list[Call], fam: str = "gemma") -> str:
    """Assistant-turn text used as the SFT target (mirrors the chat template)."""
    return render_calls(calls) + (RESP_START if fam == "gemma" else QWEN_END)


_CALL_RE = re.compile(re.escape(CALL_START) + r"call:([A-Za-z_]\w*)\{(.*?)\}" + re.escape(CALL_END), re.S)


def _parse_args(body: str) -> dict | None:
    args: dict = {}
    i, n = 0, len(body)
    while i < n:
        m = re.match(r"\s*([A-Za-z_]\w*)\s*:", body[i:])
        if not m:
            return None
        key = m.group(1)
        i += m.end()
        if body.startswith(ESC, i):
            j = body.find(ESC, i + len(ESC))
            if j < 0:
                return None
            args[key] = body[i + len(ESC):j]
            i = j + len(ESC)
        else:
            m2 = re.match(r"([^,]*)", body[i:])
            raw = m2.group(1).strip()
            i += m2.end()
            if raw == "true":
                args[key] = True
            elif raw == "false":
                args[key] = False
            elif re.fullmatch(r"-?\d+", raw):
                args[key] = int(raw)
            else:
                args[key] = raw.strip("\"'")
        while i < n and body[i] in " ,":
            i += 1
    return args


def _coerce(name: str, args: dict) -> dict:
    """Light type coercion so '30' -> 30 for integer params (model sometimes escapes numbers)."""
    props = schema(name)["properties"]
    out = {}
    for k, v in args.items():
        t = props.get(k, {}).get("type")
        if t == "integer" and isinstance(v, str) and re.fullmatch(r"-?\d+", v.strip()):
            v = int(v.strip())
        elif t == "boolean" and isinstance(v, str) and v.lower() in {"true", "false"}:
            v = v.lower() == "true"
        out[k] = v
    return out


def parse_output(raw: str) -> list[Call]:
    calls: list[Call] = []
    for name, body in _CALL_RE.findall(raw or ""):
        args = _parse_args(body)
        if args is None:
            return list(UNSUPPORTED_PARSE)
        try:
            call = Call(name, _coerce(name, args))
        except KeyError:
            return list(UNSUPPORTED_PARSE)
        if not validate_call(call):
            return list(UNSUPPORTED_PARSE)
        calls.append(call)
        if len(calls) >= MAX_CALLS:
            break
    return calls or list(UNSUPPORTED_PARSE)
