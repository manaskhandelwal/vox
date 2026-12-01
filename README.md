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

## Results (v3)

Exact match % (every call and argument right) on held-out commands; full tables, intervals, seeds,
error types and per-tool numbers in [docs/results_v2.md](docs/results_v2.md), paper in
[docs/paper/vox-paper.pdf](docs/paper/vox-paper.pdf).

| Router | Clean text | Spoken (Whisper + hints) | New tools | Real screens |
|---|---|---|---|---|
| v1: FunctionGemma-270M (Moonshine) | 74.7 | 56.5 | – | – |
| FunctionGemma-270M, v2 data | 80.6 | 74.2 | 86.6 | 61.2 |
| Qwen3-0.6B, v2 data | 87.7 | 81.6 | 91.6 | 78.5 |
| Qwen3-1.7B, v2 data | 89.1 | 84.3 | 92.8 | 81.8 |
| Qwen3-4B, v2 data | 90.6 | 85.9 | 94.2 | 83.6 |
| **Qwen3-0.6B, v3 data (runtime default)** | 88.6 | 85.2 | 92.5 | 86.1 |
| Qwen3-4B, v3 data | 90.4 | 87.7 | 94.7 | 87.7 |
| Claude Opus 5.5, zero-shot | 84.3 | – | 85.7 | 84.1 |

v3 adds training data aimed at the v2 errors (Whisper transcripts of training commands, 59 real training
screens disjoint from the test screens, position commands with elements listed in screen order, look-alike
distractor windows). The v3 0.6B router runs in 1.3 GB on a 4 GB laptop GPU at 0.9 s median.
A manual audit of the remaining clean-text errors is in [docs/error_audit.md](docs/error_audit.md).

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

## Data and models

- Dataset: [manaskhandelwal/vox-commands](https://huggingface.co/datasets/manaskhandelwal/vox-commands) (train v2/v3, all eval sets; personal identifiers replaced).
- Routers: [manaskhandelwal/vox-router](https://huggingface.co/manaskhandelwal/vox-router) (LoRA adapters, v2 and v3).

```powershell
hf download manaskhandelwal/vox-router --include "v3-qwen3-0.6b/*" --local-dir hf-router
Move-Item hf-router3-qwen3-0.6b modelsouter-v3
```

## Run

```powershell
.venv\Scripts\python -m vox --dry-run   # shows the calls, touches nothing
.venv\Scripts\python -m vox             # live
.venv\Scripts\python -m vox --text      # type commands at a vox> prompt instead of speaking
.venv\Scripts\python -m vox --text "Open my downloads folder."   # run one command, then exit
```

`--adapter models/router-v3` (Qwen3-0.6B, v3 data) is the default. The v2 adapters were trained with elements
in retrieval order: run them with `VOX_ELEMENT_ORDER=rank`. `--adapter models/router-ctx` is the v1 router. `--asr whisper-small.en` or `--asr moonshine-small` use a lighter recogniser.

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

v3 (about $13 more on Modal; Claude $5.20 more):

```powershell
python cloud/modal_asr.py prepare --n 32000; modal run --detach cloud/modal_asr.py   # Whisper transcripts
$env:VOX_CAPTURE_SET="train"; python -m datagen.capture_safe   # real training screens (opens and closes its own windows)
python -m datagen.v3_extra ordinal; python -m datagen.v3_extra real
python -m datagen.build_v3                                    # data/v3_train.jsonl (114,392 rows)
modal volume put vox-data data/v3_train.jsonl /
modal run --detach cloud/modal_app.py --runs qwen0.6:0,qwen4:0 --data v3_train.jsonl --suffix -v3
```

Claude API cost $58.65 in total (Opus 5.5, Message Batches: data, baseline, real-screen labels). Test with `pytest` (add
`-m "not desktop and not model and not audio"` for the fast suite).
