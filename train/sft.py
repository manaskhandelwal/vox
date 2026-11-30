"""LoRA SFT of the router on (command [+screen]) -> FunctionGemma calls.

python -m train.sft --data data/train_clean.jsonl --out models/router-clean [--max-steps N]

The prompt omits tool declarations (the model learns the tool set), so training and
inference must both use Router(..., with_tools=False) - Router does this when an adapter is given.
Loss is computed only on assistant tokens, and the 262k-vocab head is applied only at those
positions (keeps memory inside a 4 GB laptop GPU).
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

from vox import config
from vox.calls import Call
from vox.router.format import build_messages, family, render_target
from vox.uia.snapshot import Element


def encode(tok, rec: dict, max_len: int = 1024, fam: str = "gemma") -> tuple[list[int], int] | None:
    """Return (ids, n_prompt). None if too long."""
    els = [Element.from_dict(e) for e in (rec.get("shown") or [])]
    prompt = tok.apply_chat_template(build_messages(rec["text"], rec.get("window", ""), els, fam),
                                     add_generation_prompt=True, tokenize=False, enable_thinking=False)
    target = render_target([Call.from_dict(c) for c in rec["calls"]], fam)
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    t_ids = tok(target, add_special_tokens=False)["input_ids"]
    ids = p_ids + t_ids
    if len(ids) > max_len:
        return None
    return ids, len(p_ids)


def batches(encoded: list[tuple[list[int], int]], bs: int, rng: random.Random):
    """Length-bucketed batches, shuffled order."""
    order = sorted(range(len(encoded)), key=lambda i: len(encoded[i][0]) + rng.random())
    chunks = [order[i:i + bs] for i in range(0, len(order), bs)]
    rng.shuffle(chunks)
    return chunks


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default=config.ROUTER_BASE)
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--max-len", type=int, default=1024)
    ap.add_argument("--max-steps", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-gc", action="store_true", help="skip gradient checkpointing (big GPUs: faster)")
    args = ap.parse_args()

    import torch
    import torch.nn.functional as F
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)
    tok = AutoTokenizer.from_pretrained(args.base)
    recs = [json.loads(l) for l in Path(args.data).read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        recs = recs[: args.limit]
    fam = family(args.base)
    enc = [e for e in (encode(tok, r, args.max_len, fam) for r in recs) if e]
    print(f"examples={len(enc)} (dropped {len(recs) - len(enc)} too long)", flush=True)

    model = AutoModelForCausalLM.from_pretrained(args.base, torch_dtype=torch.bfloat16).cuda()
    if not args.no_gc:
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05,
                                             target_modules="all-linear", task_type="CAUSAL_LM"))
    model.print_trainable_parameters()
    inner = model.base_model.model  # *ForCausalLM (LoRA injected in place)
    decoder, head = inner.model, inner.lm_head

    steps_per_epoch = math.ceil(len(enc) / args.bs / args.accum)
    total = args.max_steps or max(1, int(steps_per_epoch * args.epochs))
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.0)
    warm = max(1, int(0.03 * total))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warm) * 0.5 * (1 + math.cos(math.pi * min(1.0, s / total))))
    pad = tok.pad_token_id or 0
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    tok.save_pretrained(out_dir)  # so mid-run checkpoints load in Router too
    model.train()
    step, micro, t0, run_loss = 0, 0, time.time(), 0.0
    while step < total:
        for chunk in batches(enc, args.bs, rng):
            L = max(len(enc[i][0]) for i in chunk)
            ids = torch.full((len(chunk), L), pad, dtype=torch.long)
            att = torch.zeros((len(chunk), L), dtype=torch.long)
            lab = torch.full((len(chunk), L), -100, dtype=torch.long)
            for r, i in enumerate(chunk):
                seq, n_p = enc[i]
                ids[r, :len(seq)] = torch.tensor(seq)
                att[r, :len(seq)] = 1
                lab[r, n_p:len(seq)] = torch.tensor(seq[n_p:])
            ids, att, lab = ids.cuda(), att.cuda(), lab.cuda()
            hidden = decoder(input_ids=ids, attention_mask=att).last_hidden_state
            tgt = lab[:, 1:]
            mask = tgt != -100
            h = hidden[:, :-1][mask]
            logits = head(h).float()
            if getattr(inner.config, "final_logit_softcapping", None):
                c = inner.config.final_logit_softcapping
                logits = torch.tanh(logits / c) * c
            loss = F.cross_entropy(logits, tgt[mask]) / args.accum
            loss.backward()
            run_loss += loss.item()
            micro += 1
            if micro % args.accum == 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                sched.step()
                opt.zero_grad(set_to_none=True)
                step += 1
                if step % 10 == 0 or step == total:
                    el = time.time() - t0
                    print(f"step {step}/{total} loss {run_loss / 10:.4f} lr {sched.get_last_lr()[0]:.2e} "
                          f"{el / step:.2f}s/step eta {(total - step) * el / step / 60:.0f}min", flush=True)
                    run_loss = 0.0
                if step % 500 == 0:
                    model.save_pretrained(out_dir)
                if step >= total:
                    break
    model.save_pretrained(out_dir)
    tok.save_pretrained(out_dir)
    print(f"saved {out_dir}", flush=True)


if __name__ == "__main__":
    main()
