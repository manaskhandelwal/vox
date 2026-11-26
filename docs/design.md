# Vox — Offline Voice Control for a Windows Laptop (Design)

*Working name. Date: 2026-11-27.*

## 1. Intent and why

Build a fully offline voice assistant that controls a Windows laptop with natural speech, using only tiny models (< 1 GB total) that run on a mid-range laptop (RTX 3050 4 GB, 64 GB RAM, i5-12500H).

Why: it is a college project graded on novelty and impression. "We trained a mini-GPT" no longer impresses; a tiny model that does a real job offline does. It doubles as an accessibility tool for people who can't comfortably use a keyboard and mouse.

Audience reality: a reviewer watches the demo for at most ~5 minutes. Optimise for a tight, reliable live demo plus a clean results table, not for breadth.

## 2. Goals, non-goals, anti-goals

**Goals**
- Speech → action on Windows, fully offline (demo with Wi-Fi off).
- Two action tiers: (1) system tools via function calling, (2) on-screen control via the Windows UI Automation (accessibility) tree.
- A measurable novelty with an ablation table (see §6).
- Build time ≤ 6 hours of development, excluding data generation and training runs.
- Anyone with a Windows laptop can install and try it from a README.

**Non-goals**
- Pixel/screenshot computer-use agents (too slow on 4 GB, ~20% OSWorld for 3B models).
- macOS/Linux support.
- Multi-turn conversation, long-form chat, wake-word training.
- Training an ASR model.

**Anti-goals (failure even if it "works")**
- Any cloud call at runtime.
- Destructive actions (delete, send, close unsaved) without spoken confirmation.
- A demo that needs re-takes: the 6 demo commands must work > 90% of attempts.

## 3. Constraints

- Hardware: RTX 3050 Laptop 4 GB VRAM, 64 GB RAM. Python 3.10.11 installed (all chosen libs support 3.10).
- Runtime memory budget: ASR + router + TTS ≤ ~1.5 GB.
- Latency target: end-of-speech → action start ≤ ~1 s p50 (stretch: Moonshine v2's 250 ms ASR target).
- Data generation budget: ≤ $100 Claude API credits (expected ~$20–45, §7).
- Training: local LoRA on the 3050 is feasible; optional rented GPU for speed (< 1 h, ~$1–3).

## 4. Research basis (papers)

| Role | Paper | Use in Vox |
|---|---|---|
| **Base paper** | TinyAgent: Function Calling at the Edge (Berkeley, 2024, arXiv 2409.00608) | Architecture template: small fine-tuned model + Tool RAG + local Whisper on a Mac. 1.1B model matched GPT-4-Turbo (80.1% vs 79.1%). |
| Follow-up | Small Models, Big Tasks (Apr 2025, 2504.19277) | Evidence small models need fine-tuning for function calling. |
| Follow-up | TinyLLM: SLMs for agentic tasks on edge (Nov 2025, 2511.22138) | Edge evaluation methodology. |
| Follow-up | FunctionGemma 270M (Google, 2026) | Router base model; 58% → 85% on Mobile Actions after fine-tuning. |
| Voice gap | VoiceAgentBench (Oct 2025), Audio2Tool (Apr 2026), From Text to Voice (May 2026, 2605.15104) | Key finding we exploit: spoken tool-calling errors keep the right call **structure** but get **argument values** wrong. Audio2Tool's perturbation idea informs our noisy-speech eval. |
| ASR | Moonshine v2: Ergodic Streaming Encoder ASR (Feb 2026, 2602.12241) | Streaming on-device ASR (34M/123M/245M), 250 ms latency framing. |
| Gap (no prior work found) | DexAssist (2024, DOM-based voice web nav), MCP accessibility-tree standardisation (2026, conceptual) | No paper combines Windows UIA tree + sub-1B local model + voice. |

## 5. Approaches considered (decided)

| Approach | Trade-off | Decision |
|---|---|---|
| A. Tools only | Fastest, most reliable; can't touch arbitrary on-screen UI. | Rejected as too narrow. |
| **B. Tools + accessibility tree** | Light (text only), reliable on well-built apps; trees vary across apps (Chrome/Electron messy). | **Chosen by user.** |
| C. Tools + pixel computer use | Handles anything visually; 2–3B VLM too slow/unreliable on 4 GB. | Rejected; possible future fallback. |

## 6. Novelty (what we claim)

1. **Accessibility-tree control with a sub-1B model on Windows.** Snapshot the foreground window's UIA tree, retrieve the top-K relevant elements for the utterance ("Element RAG", analogous to TinyAgent's Tool RAG), and have a 270M model choose `click/type/focus/scroll` by element id. No vision model.
2. **Speech-robust argument grounding** (the headline, directly measurable):
   - **(a) Noisy-transcript training:** synthesise each training command as audio (Kokoro TTS, multiple voices, speed, added noise), transcribe it with Moonshine, and train the router on the *real ASR output* paired with the correct call. The model learns to map "open spot if I" → `open_app("Spotify")`.
   - **(b) Live-entity snapping:** after decoding, snap string arguments to the nearest real entity on this machine (installed apps, indexed files/folders, on-screen element names) with phonetic + fuzzy matching.
   - Ablation: base model → +clean fine-tune → +noisy fine-tune → +snapping. Reported on tool accuracy, argument accuracy, exact-call match.
3. **Latency profile on a consumer laptop:** per-stage timing (VAD, ASR, router, execute) with p50/p90.
4. **Accessibility framing:** natural requests vs Windows Voice Access's exact-name commands ("click the button next to save"), shown qualitatively in the demo.

## 7. Synthetic data plan

**Can this Claude session generate it directly?** Technically yes, but 10–15k examples ≈ 1.5–2M output tokens in this chat: hours of wall-clock, heavy on subscription usage limits, and context churn. Instead: this session writes the generator script and a small hand-checked seed set; the bulk runs on the Claude API via the **Message Batches API (50% off)**.

**Hybrid generation (keeps cost tiny and diversity high):**
1. **Tool-call data (Tier 1), ~10k examples.** For each of ~25 tools, Claude writes diverse *templates* with slots (`"could you pop open {app}"`, `"turn it down to {n} percent"`), including indirect phrasing, filler words, chained commands (2–3 calls), refusals/no-op ("what's the weather" → `unsupported`), and confirmations. A script fills slots from entity lists (apps, folders, file names, numbers) → ~10k examples. ~300 batch requests.
2. **Accessibility data (Tier 2), ~3–5k examples.** Capture ~150 real UIA snapshots from common apps on this laptop (Explorer, Settings, Notepad, Chrome pages, Office, VS Code). For each snapshot Claude writes 20–30 commands that target specific elements with the correct `{action, element_id, text}`. ~200 batch requests.
3. **Noise pass (local, free):** TTS → noise → Moonshine on every utterance to produce the noisy transcripts for novelty 2a. Kokoro on CPU/GPU: roughly 1–2 h for 15k short clips; run in background.

**Token and cost estimate (Claude Opus 5.5: $4 in / $20 out per MTok; batch = half):**

| Part | Requests | Input | Output (incl. thinking) | Opus 5.5 batch cost |
|---|---|---|---|---|
| Tier-1 templates | ~300 | ~0.9M | ~1.8M | ~$20 |
| Tier-2 per-snapshot commands | ~200 | ~1.0M | ~0.8M | ~$10 |
| Eval set authoring + retries | — | ~0.3M | ~0.3M | ~$4 |
| **Total** | ~500 | ~2.2M | ~2.9M | **~$35** (Sonnet 5.5 ≈ $17) |

Use effort `low`/`medium` (generation is simple). Validate every example in code: tool name exists, args match schema, element id exists in the snapshot; drop failures.

## 8. Architecture

```
[Push-to-talk hotkey (Ctrl+Space) or toggle]
      │
      ▼
Mic → Moonshine v2 streaming (small, 123M; tiny 34M fallback)  → transcript
      │
      ▼
Context builder:  Tool RAG (top-k tool schemas)  +  Element RAG (top-K UIA elements of foreground window)
      │
      ▼
Router: FunctionGemma-270M + LoRA (fine-tuned)  → function call(s)
      │
      ▼
Entity snapper (apps / files / on-screen names; phonetic + fuzzy)
      │
      ▼
Executor:  Tier 1 system tools  |  Tier 2 UIA actions (click/type/focus/scroll/select)
      │      └─ destructive → spoken "Are you sure?" → yes/no
      ▼
Feedback: Kokoro-82M TTS short reply  +  overlay (transcript, chosen call, per-stage ms)
```

**Tier-1 tool set (~25):** open_app, close_app, switch_to_app, open_folder, search_files, open_file, open_url, web_search (opens browser, still offline-safe), set_volume, mute, set_brightness, media_play_pause/next/prev, set_timer, set_reminder (local), screenshot, lock_screen, toggle_dark_mode, toggle_wifi/bluetooth, window_snap_left/right/maximize/minimize, type_text, press_keys, read_screen (UIA text → TTS), unsupported.

**Tier-2 UIA actions:** click(element_id), type_into(element_id, text), focus(element_id), scroll(direction), select_option(element_id, option), read_element(element_id).

**Routing between tiers:** a single router model sees both the tool list and the element list and picks either; trained on mixed data.

## 9. Stack (builder's calls unless noted)

- ASR: `moonshine-voice` (pip; Windows x64 wheels; `MicTranscriber` streaming).
- Router: `google/functiongemma-270m-it` (gated on HF: accept the Gemma licence once). Fallback: `Qwen3-0.6B` if FunctionGemma underperforms.
- Training: HF `transformers` + `trl` SFT + `peft` LoRA, bf16 on the 3050.
- Inference: `transformers` on GPU (270M is fast enough); optional GGUF/llama.cpp later.
- UIA: `uiautomation` (or `pywinauto` with `backend="uia"`).
- System actions: `pycaw` (volume), `screen-brightness-control`, `pyautogui`/`keyboard` (keys), `subprocess`/`os.startfile`, Windows registry for dark mode.
- Entity snapping: `rapidfuzz` + `jellyfish` (metaphone).
- TTS: `kokoro-onnx` (needs `kokoro-v1.0.onnx` + `voices-v1.0.bin`).
- Overlay UI: `tkinter` always-on-top panel.
- Data gen: `anthropic` Python SDK, Message Batches API, model `claude-opus-5-5`.

## 10. Evaluation

- **Held-out offline set (~400):** 300 synthetic spoken commands (unseen TTS voices + noise) + ~100 real recordings by the user and friends. Metrics: tool accuracy, argument accuracy, exact-match; ablation rows per §6.2.
- **Live task set (30 scripted tasks):** end-to-end success rate, run on the laptop.
- **Latency:** per-stage p50/p90 over the live set.
- **Baselines:** base FunctionGemma (no fine-tune); fine-tune on clean text; Claude Haiku 5.5 via API as a non-offline upper bound (optional); Windows Voice Access (qualitative).

## 11. Demo script (≤ 5 min, Wi-Fi off)

1. "Open my cloud assignments folder and the latest PDF." (search + open, snapping on a messy name)
2. "Volume thirty, dark mode on, and start a twenty-five minute focus timer." (chained calls)
3. In a browser/settings page: "Click sign in… type hello world in the search box… press enter." (Tier 2)
4. "Click the button next to save." (beats Voice Access exact-name requirement)
5. "Read what's on screen." (low-vision mode)
6. "Delete this file." → "Are you sure?" → "No." (safety)
Overlay shows transcript, call, and per-stage latency throughout. Show the ablation table slide at the end.

## 12. Build schedule (≤ 6 h dev; training/data runs in background)

| Hour | Work |
|---|---|
| 0–1 | Repo, env, mic → Moonshine transcript, Kokoro TTS, push-to-talk, overlay skeleton. |
| 1–2 | Tier-1 tools + executor + confirmation; run with base FunctionGemma end-to-end. |
| 2–3 | UIA snapshotter, Element RAG, Tier-2 actions; snapshot capture script. |
| 3–4 | Data-gen scripts → launch batches; noise pipeline; LoRA training script → launch. |
| 4–5 | Entity snapper; swap in fine-tuned router; fix demo-path failures. |
| 5–6 | Eval harness + ablation runs, latency logging, README, demo rehearsal. |

## 13. Risks

- UIA trees in Chrome/Electron are deep or partial → cap depth, filter to interactive controls, demo on apps that expose good trees.
- 270M model too weak for Tier 2 → fall back to Qwen3-0.6B (still < 1 GB at 4-bit).
- FunctionGemma licence gate / format quirks → use the official chat template via `apply_chat_template(tools=...)`.
- Mic noise in the demo room → push-to-talk, tested headset mic.

## 14. Calls made during review (check these)

1. **Destructive actions & delete.** Add `delete_file(path)` → Recycle Bin only (never permanent). Destructive set requiring spoken yes/no: `delete_file`, `close_app`, `lock_screen`, `press_keys` containing Alt+F4 / Ctrl+W / Delete, and any `type_text`/`type_into` followed by Enter in a messaging/email app. "This file" = the item currently selected in Explorer (UIA selection), else the last file Vox opened.
2. **Offline Tier-2 demo surface.** Step 3 runs on the Windows Settings app and a bundled local demo page (`demo/login.html`, opened from disk in Edge/Chrome) with a sign-in button and search box. `open_url`/`web_search` just launch the browser; they are not part of the offline demo.
3. **Privacy of snapshots sent to the API.** Before any UIA snapshot goes to Claude, a redaction pass replaces the Windows username, emails, phone numbers and file names under the user profile with synthetic values. Training entities are generic (common apps, typical folder/file names) so the router works on other people's machines; the machine's real entities are used only at runtime by the snapper.
4. **Human steps (outside the 6 h):** accept the Gemma licence on Hugging Face; record ~100 real commands (optional; the eval runs on synthetic speech without them); rehearse the demo with the headset mic.
5. **Cut order if time runs out (first cut first):** 30-task live set → Haiku upper-bound baseline → real-recording eval rows → README polish → overlay styling. Never cut: the demo path, Tier 2, and the 4-row ablation (they are the novelty).
6. **Training location:** local LoRA on the 3050 by default (~30–60 min for ~15k short examples); rent a GPU only if a run exceeds ~2 h.

## 15. Left to the builder

Exact tool signatures, prompt formats, K for RAG, LoRA hyperparameters, overlay styling, file layout.
