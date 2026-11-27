# Results

Eval: 300 Tier-1 + 300 Tier-2 held-out commands. Tier-1 templates are never seen in training; Tier-2 commands are unseen but some screen types also appear in training, and eval rows identical to a training row are dropped. The router sees Element-RAG top-15 computed from the input text (clean or noisy), so retrieval misses count as errors. 'args' = share of calls with the right arguments among examples whose tool sequence is right. Noisy speech = Kokoro TTS with 4 held-out voices, speed 0.85-1.15, white/brown noise at clean/20/10 dB SNR, transcribed by Moonshine-small. 'Unrelated window open' = the Tier-1 commands again (noisy) with a random Tier-2 eval screen in front, as at runtime where some window is always focused. GPU: RTX 3050 Laptop 4 GB.

| Router | Clean text: tool / args / exact | Noisy speech: tool / args / exact | Tier-1 exact (noisy) | Tier-2 exact (noisy) | Tier-1 exact, unrelated window open (noisy) | Latency p50 / p90 ms |
|---|---|---|---|---|---|---|
| FunctionGemma-270M base (tools in prompt) | 4.8 / 67.2 / 3.2 | 4.3 / 59.6 / 2.3 | 3.3 | 1.3 | 0.7 | 3816 / 4746 |
| + LoRA on clean text | 88.0 / 84.4 / 73.5 | 77.0 / 71.8 / 52.7 | 54.3 | 51.0 | 5.7 | 575 / 986 |
| + LoRA on noisy ASR text | 88.7 / 84.3 / 73.8 | 78.8 / 73.3 / 55.2 | 58.0 | 52.3 | 7.7 | 556 / 902 |
| + noisy LoRA + entity snapping | 88.7 / 84.5 / 74.0 | 78.8 / 73.9 / 55.7 | 59.0 | 52.3 | 7.7 | 556 / 902 |
| + noisy LoRA, Tier-1 trained with unrelated screens | 89.5 / 84.2 / 74.7 | 77.2 / 75.4 / 55.8 | 59.0 | 52.7 | 53.0 | 568 / 950 |
| + unrelated screens + entity snapping (runtime config) | 89.5 / 84.2 / 74.7 | 77.2 / 76.1 / 56.5 | 60.3 | 52.7 | 54.3 | 568 / 950 |

'exact' = every call's tool and arguments right, in order.
