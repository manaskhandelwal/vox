# Vox — voice and text control of Windows with small fine-tuned models

Hold **Ctrl+Space**, say what you want, release. Vox hears you (Whisper large-v3-turbo with the names
of your apps and folders as hints), decides which function calls to make (a LoRA-tuned Qwen3-0.6B),
fixes misheard names against what is actually on your machine and screen, does it, and answers out
loud (Kokoro). Nothing leaves the laptop.

It works at two levels:

- **System tools** (30): open/close/switch apps, open folders/files, search files, volume,
  brightness, media keys, timers, reminders, dark mode, window snapping, typing, hotkeys,
  screenshots, lock, read the screen, and (v2) Settings pages, time/date/battery/Wi-Fi/disk,
  calculator, copy/read clipboard, new folder, and email drafts (never sent).
- **On-screen control** (6) through the Windows accessibility tree (UI Automation): click,
  type into, focus, scroll, select, read an element. The foreground window's controls are
  ranked against the command (Element-RAG, top-15) so the tiny model only sees what matters.

Based on **TinyAgent** (Erdogan et al., 2024 — small models trained for function calling on a
laptop) and work that builds on it (FunctionGemma, voice tool-calling benchmarks showing that
errors concentrate in *argument values* once speech is involved).

## What is new here

1. **Accessibility-tree control with a sub-1B model**: UIA snapshot → Element-RAG (recall@15 = 94.6%
   on held-out screens) → element-id calls.
2. **Speech-robust arguments**, in two parts:
   - *Noisy-transcript training*: every command is spoken by Kokoro (varied voice/speed),
     corrupted with white/brown noise at 10–20 dB SNR, and transcribed back by Moonshine; the
     router learns from what the recogniser actually writes ("open notes" → Notepad).
   - *Live-entity snapping*: decoded names are snapped to real apps, files and folders with
     fuzzy + phonetic (metaphone) matching.
3. **Latency profile** per stage (ASR / snapshot / router / snapping / execution) in the overlay.
4. **Accessibility framing**: hands-free and low-vision use ("read what's on screen").

## Results (v2)

Exact match % (every call and argument right) on held-out commands; full tables, intervals, seeds,
error types and per-tool numbers in [docs/results_v2.md](docs/results_v2.md), paper in
[docs/paper/vox-paper.pdf](docs/paper/vox-paper.pdf).

| Router | Clean text | Spoken (Whisper + hints) | New tools | Real screens |
|---|---|---|---|---|
| v1: FunctionGemma-270M (Moonshine) | 74.7 | 56.5 | – | – |
| FunctionGemma-270M, v2 data | 80.6 | 74.2 | 86.6 | 61.2 |
| **Qwen3-0.6B (runtime default)** | 87.7 | 81.6 | 91.6 | 78.5 |
| Qwen3-1.7B | 89.1 | 84.3 | 92.8 | 81.8 |
| Qwen3-4B | 90.6 | 85.9 | 94.2 | 83.6 |
| Claude Opus 5.5, zero-shot | 84.3 | – | 85.7 | 84.1 |

v1 results: [docs/results.md](docs/results.md).

## Install (Windows 11, Python 3.10, NVIDIA GPU optional)

```powershell
uv venv --python 3.10
uv pip install torch --index-url https://download.pytorch.org/whl/cu128
uv pip install -r requirements.txt
```

FunctionGemma is gated: accept the licence at https://huggingface.co/google/functiongemma-270m-it,
then `hf auth login`. Download the speech models:

```powershell
.venv\Scripts\python scripts/download_models.py
```

## Run

```powershell
.venv\Scripts\python -m vox --dry-run   # shows the calls, touches nothing
.venv\Scripts\python -m vox             # live
.venv\Scripts\python -m vox --text      # type commands at a vox> prompt instead of speaking
.venv\Scripts\python -m vox --text "Open my downloads folder."   # run one command, then exit
```

`--adapter models/router-v2` (Qwen3-0.6B) is the default; `--adapter models/router-ctx` is the v1
router. `--asr whisper-small.en` or `--asr moonshine-small` use a lighter recogniser.

## Safety

- Destructive calls ask out loud first and need a spoken "yes": `delete_file`, `close_app`,
  `lock_screen`, `press_keys` with Alt+F4 / Ctrl+W / Delete, and typing followed by Enter.
  The question names the *resolved* target ("Delete report_final.pdf?").
- Delete always goes to the Recycle Bin, never permanent.
- Anything the router cannot express becomes `unsupported` and is never executed.
- `--dry-run` executes nothing.

## Reproduce the training data and models

```powershell
python -m datagen.tier1_templates        # Claude batch: command templates (Tier 1)
python -m datagen.tier2_synth            # Claude batch: synthetic screens + commands (Tier 2)
python -m datagen.build_splits           # split by template id, Element-RAG shown elements
python -m datagen.noisify --workers 3    # TTS -> noise -> ASR (resumable)
python -m datagen.merge_noisy
python -m train.sft --data data/train_clean.jsonl --out models/router-clean --epochs 1
python -m train.sft --data data/train_noisy.jsonl --out models/router-noisy --epochs 1
python -m datagen.distractors data/train_noisy.jsonl data/train_noisy_ctx.jsonl
python -m train.sft --data data/train_noisy_ctx.jsonl --out models/router-ctx --epochs 1   # runtime router
python -m eval.run_eval --n 300
```

v2 (cloud GPUs on Modal, about $14.45 for all training and evaluation):

```powershell
python -m datagen.tier1_templates --tools v2 --tag v2tools   # new-tool commands
python -m datagen.build_v2                                    # data/v2_train.jsonl (80,217 rows)
modal run --detach cloud/modal_app.py --runs fg270:0,qwen0.6:0,qwen1.7:0,qwen1.7:1,qwen1.7:2,qwen4:0
python -m eval.asr_bench; python -m eval.claude_baseline; python -m datagen.real_eval
python -m eval.analyze_v2                                     # docs/results_v2.md
```

Claude API cost $53.45 in total (Opus 5.5, Message Batches: data, baseline, real-screen labels). Test with `pytest` (add
`-m "not desktop and not model and not audio"` for the fast suite).
