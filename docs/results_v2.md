# Results (v2)

## Main results: exact match % (all calls and arguments right)

| Router | Params (B) | Clean text | Noisy speech | Speech + window | New tools | New tools + window | Real screens |
|---|---|---|---|---|---|---|---|
| FunctionGemma-270M + LoRA | 0.27 | 80.6 | 62.3 | 61.9 | 86.6 | 84.7 | 61.2 |
| Qwen3-0.6B + LoRA | 0.6 | 87.7 | 68.9 | 68.4 | 91.6 | 90.1 | 78.5 |
| Qwen3-1.7B + LoRA | 1.7 | 89.1 | 69.4 | 70.7 | 92.8 | 91.3 | 81.8 |
| Qwen3-4B + LoRA | 4.0 | 90.6 | 74.7 | 74.1 | 94.2 | 92.9 | 83.6 |
| Qwen3-0.6B v3 + LoRA | 0.6 | 88.6 | 71.4 | 74.1 | 92.5 | 92.5 | 86.1 |
| Qwen3-4B v3 + LoRA | 4.0 | 90.4 | 76.6 | 77.6 | 94.7 | 94.1 | 87.7 |
| Claude Opus 5.5, zero-shot | – | 84.3 | 71.4 | 66.3 | 85.7 | – | 84.1 |

## 95% bootstrap intervals (exact, after snapping)

| Router | Clean text | Noisy speech | Speech + window | New tools | New tools + window | Real screens |
|---|---|---|---|---|---|---|
| FunctionGemma-270M | 77.4–83.7 | 58.4–66.2 | 56.1–67.7 | 84.6–88.7 | 82.4–87.0 | 56.7–65.7 |
| Qwen3-0.6B | 85.0–90.1 | 65.2–72.7 | 62.6–73.5 | 89.9–93.3 | 88.1–91.9 | 74.7–82.3 |
| Qwen3-1.7B | 86.5–91.6 | 65.7–73.2 | 65.0–75.9 | 91.3–94.3 | 89.7–93.1 | 78.3–85.4 |
| Qwen3-4B | 88.2–92.8 | 71.2–78.3 | 68.7–78.9 | 92.8–95.7 | 91.4–94.5 | 80.3–87.0 |
| Qwen3-0.6B v3 | 86.2–91.1 | 67.5–75.1 | 68.7–78.6 | 90.8–94.1 | 90.9–94.1 | 83.0–89.2 |
| Qwen3-4B v3 | 88.2–92.8 | 73.2–79.8 | 72.4–82.3 | 93.4–96.1 | 92.7–95.6 | 84.3–90.4 |

## Seed variance, Qwen3-1.7B (3 seeds)

| Set | mean | sd | per seed |
|---|---|---|---|
| Clean text | 88.4 | 0.8 | 89.1, 87.5, 88.6 |
| Noisy speech | 69.7 | 1.1 | 69.4, 68.9, 70.9 |
| Speech + window | 70.2 | 0.5 | 70.7, 70.1, 69.7 |
| New tools | 92.1 | 0.6 | 92.8, 91.6, 91.9 |
| New tools + window | 90.8 | 0.5 | 91.3, 90.4, 90.7 |
| Real screens | 82.0 | 0.7 | 81.8, 81.4, 82.7 |

## Entity snapping (exact before → after)

| Router | Noisy speech | Other window open |
|---|---|---|
| FunctionGemma-270M | 61.4 → 62.3 | 60.9 → 61.9 |
| Qwen3-0.6B | 67.5 → 68.9 | 66.7 → 68.4 |
| Qwen3-1.7B | 68.5 → 69.4 | 69.7 → 70.7 |
| Qwen3-4B | 74.1 → 74.7 | 73.5 → 74.1 |
| Qwen3-0.6B v3 | 70.7 → 71.4 | 72.8 → 74.1 |
| Qwen3-4B v3 | 75.9 → 76.6 | 75.9 → 77.6 |

## Window effect on the same 294 Tier-1 commands (clean text / speech / speech + window)

| Router | Clean text | Speech | Speech + window | window cost |
|---|---|---|---|---|
| FunctionGemma-270M | 91.2 | 66.0 | 61.9 | -4.1 |
| Qwen3-0.6B | 94.6 | 68.0 | 68.4 | +0.3 |
| Qwen3-1.7B | 95.2 | 69.4 | 70.7 | +1.4 |
| Qwen3-4B | 95.9 | 76.2 | 74.1 | -2.0 |
| Qwen3-0.6B v3 | 95.6 | 74.1 | 74.1 | +0.0 |
| Qwen3-4B v3 | 95.2 | 78.9 | 77.6 | -1.4 |
| Claude Opus 5.5 | 89.8 | 69.0 | 66.3 | -2.7 |

## Error types (Qwen3-4B; share of all examples in the set)

| Error | Clean text | Noisy speech | Speech + window | New tools | New tools + window | Real screens |
|---|---|---|---|---|---|---|
| wrong element | 4.7 | 5.4 | 0.0 | 0.0 | 0.0 | 8.1 |
| wrong argument value | 1.2 | 6.7 | 9.2 | 1.4 | 1.8 | 0.2 |
| extra/missing optional argument | 0.2 | 1.0 | 1.7 | 0.4 | 0.8 | 1.1 |
| wrong tool | 1.7 | 7.2 | 9.5 | 1.8 | 2.5 | 3.8 |
| missing or extra call | 0.8 | 2.9 | 4.1 | 0.5 | 0.5 | 0.7 |
| refused (unsupported) | 0.7 | 1.0 | 1.0 | 1.0 | 0.9 | 1.8 |
| acted on an unsupported request | 0.2 | 1.5 | 1.0 | 0.5 | 0.6 | 0.4 |
| unparseable output | 0.0 | 0.2 | 0.0 | 0.1 | 0.0 | 0.2 |

## Error types, Qwen3-4B v2 → v3 (share of all examples)

| Error | Clean text | Noisy speech | Speech + window | New tools | New tools + window | Real screens |
|---|---|---|---|---|---|---|
| wrong element | 4.7 → 4.0 | 5.4 → 4.7 | 0.0 → 0.0 | 0.0 → 0.0 | 0.0 → 0.0 | 8.1 → 6.3 |
| wrong argument value | 1.2 → 1.3 | 6.7 → 7.4 | 9.2 → 10.5 | 1.4 → 1.6 | 1.8 → 1.3 | 0.2 → 0.2 |
| extra/missing optional argument | 0.2 → 0.2 | 1.0 → 0.8 | 1.7 → 1.4 | 0.4 → 0.6 | 0.8 → 0.8 | 1.1 → 1.3 |
| wrong tool | 1.7 → 2.7 | 7.2 → 6.2 | 9.5 → 8.8 | 1.8 → 0.9 | 2.5 → 1.2 | 3.8 → 2.5 |
| missing or extra call | 0.8 → 0.5 | 2.9 → 2.2 | 4.1 → 2.4 | 0.5 → 0.7 | 0.5 → 0.6 | 0.7 → 0.4 |
| refused (unsupported) | 0.7 → 0.5 | 1.0 → 0.7 | 1.0 → 0.3 | 1.0 → 0.8 | 0.9 → 0.9 | 1.8 → 0.9 |
| acted on an unsupported request | 0.2 → 0.3 | 1.5 → 1.9 | 1.0 → 0.7 | 0.5 → 0.6 | 0.6 → 0.9 | 0.4 → 0.7 |
| unparseable output | 0.0 → 0.0 | 0.2 → 0.2 | 0.0 → 0.0 | 0.1 → 0.0 | 0.0 → 0.0 | 0.2 → 0.0 |

## Qwen3-0.6B v2 → v3, paired (examples fixed / broken, exact McNemar p)

| Set | fixed | broken | p |
|---|---|---|---|
| asr:moonshine-small | 44 | 23 | 0.0139 |
| asr:whisper-large-v3-turbo | 38 | 22 | 0.0519 |
| asr:whisper-large-v3-turbo+hints | 40 | 19 | 0.0086 |
| asr:whisper-small.en | 44 | 20 | 0.0037 |
| Clean text | 21 | 16 | 0.5114 |
| New tools | 22 | 14 | 0.2430 |
| New tools + window | 30 | 7 | 0.0002 |
| Noisy speech | 41 | 26 | 0.0864 |
| Real screens | 42 | 8 | 0.0000 |
| Speech + window | 26 | 9 | 0.0060 |
| position words, Clean text (n=58) | 67.2 → 72.4 | | |
| position words, Real screens (n=41) | 51.2 → 70.7 | | |

## Qwen3-4B v2 → v3, paired (examples fixed / broken, exact McNemar p)

| Set | fixed | broken | p |
|---|---|---|---|
| asr:moonshine-small | 27 | 17 | 0.1742 |
| asr:whisper-large-v3-turbo | 28 | 13 | 0.0275 |
| asr:whisper-large-v3-turbo+hints | 25 | 14 | 0.1081 |
| asr:whisper-small.en | 26 | 13 | 0.0533 |
| Clean text | 13 | 14 | 1.0000 |
| New tools | 17 | 12 | 0.4583 |
| New tools + window | 22 | 10 | 0.0501 |
| Noisy speech | 31 | 20 | 0.1608 |
| Real screens | 24 | 6 | 0.0014 |
| Speech + window | 18 | 8 | 0.0755 |
| position words, Clean text (n=58) | 74.1 → 75.9 | | |
| position words, Real screens (n=41) | 58.5 → 70.7 | | |

## Per-tool exact %, Qwen3-4B v3 (clean + new tools, by first gold call)

| Tool | n | exact |
|---|---|---|
| copy_text | 188 | 98.4 |
| click | 184 | 85.9 |
| unsupported | 172 | 96.5 |
| create_folder | 145 | 97.2 |
| compose_email | 138 | 86.2 |
| system_info | 109 | 93.6 |
| read_clipboard | 91 | 97.8 |
| calculate | 88 | 95.5 |
| open_settings | 81 | 92.6 |
| read_element | 27 | 55.6 |
| open_app | 26 | 92.3 |
| close_app | 21 | 100.0 |
| set_volume | 20 | 90.0 |
| type_into | 19 | 94.7 |
| delete_file | 18 | 94.4 |
| web_search | 18 | 77.8 |
| open_file | 18 | 94.4 |
| search_files | 18 | 94.4 |
| select_option | 18 | 88.9 |
| set_timer | 16 | 93.8 |
| toggle_dark_mode | 16 | 93.8 |
| switch_to_app | 14 | 92.9 |
| open_url | 13 | 100.0 |
| set_reminder | 13 | 100.0 |
| type_text | 13 | 100.0 |
| window | 13 | 100.0 |
| open_folder | 10 | 100.0 |
| set_brightness | 10 | 100.0 |
| mute | 10 | 90.0 |
| screenshot | 9 | 100.0 |
| media | 7 | 100.0 |
| press_keys | 7 | 100.0 |
| lock_screen | 5 | 100.0 |
| focus | 4 | 75.0 |
| read_screen | 2 | 100.0 |

## By number of calls in the command (clean)

| Router | 1 call | 2 calls | 3 calls |
|---|---|---|---|
| FunctionGemma-270M | 79.5 | 84.1 | 71.4 |
| Qwen3-0.6B | 86.3 | 92.4 | 71.4 |
| Qwen3-1.7B | 87.8 | 93.5 | 71.4 |
| Qwen3-4B | 89.5 | 94.7 | 71.4 |
| Qwen3-0.6B v3 | 86.8 | 93.5 | 78.6 |
| Qwen3-4B v3 | 89.8 | 93.5 | 71.4 |

## Real screens by app (Qwen3-4B v3)

| Screen | n | exact |
|---|---|---|
| Settings (19 pages) | 385 | 88.3 |
| notepad | 21 | 81.0 |
| calc | 20 | 75.0 |
| paint | 20 | 95.0 |

## Router exact % on each recogniser's transcripts (same held-out audio)

| Router | moonshine-small | whisper-large-v3-turbo | whisper-large-v3-turbo+hints | whisper-small.en |
|---|---|---|---|---|
| FunctionGemma-270M | 62.3 | 74.9 | 74.2 | 73.7 |
| Qwen3-0.6B | 68.4 | 82.5 | 81.6 | 80.1 |
| Qwen3-1.7B | 70.4 | 84.5 | 84.3 | 83.8 |
| Qwen3-4B | 74.6 | 85.7 | 85.9 | 84.8 |
| Qwen3-0.6B v3 | 71.9 | 85.2 | 85.2 | 84.2 |
| Qwen3-4B v3 | 76.3 | 88.2 | 87.7 | 87.0 |
