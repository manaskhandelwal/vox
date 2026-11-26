"""Build train / eval splits (by template id) and pick the shared training subset.

python -m datagen.build_splits
Writes data/split_train.jsonl (subset used by both models), data/split_eval.jsonl.
"""
from __future__ import annotations

import argparse
import hashlib
import random

from datagen.expand import read_jsonl, write_jsonl
from vox.config import DATA_DIR
from vox.uia.rag import top_k_elements
from vox.uia.snapshot import Element

K = 15


def is_eval(template_id: str, frac: float = 0.08) -> bool:
    h = int(hashlib.md5(template_id.encode()).hexdigest()[:8], 16)
    return (h % 10_000) < frac * 10_000


def shown_elements(rec: dict, k: int = K) -> list[dict] | None:
    """Elements the router would see at runtime (Element RAG top-K); referenced ids always kept."""
    if not rec.get("elements"):
        return None
    els = [Element.from_dict(e) for e in rec["elements"]]
    top = top_k_elements(rec["text"], els, k=k)
    ids = {e.id for e in top}
    needed = [c["args"]["element_id"] for c in rec["calls"] if "element_id" in c["args"]]
    by_id = {e.id: e for e in els}
    for i in needed:
        if i not in ids and i in by_id:
            top = top[:-1] + [by_id[i]] if len(top) >= k else top + [by_id[i]]
            ids = {e.id for e in top}
    return [e.to_dict() for e in top]


def target_in_topk(rec: dict, k: int = K) -> bool:
    els = [Element.from_dict(e) for e in rec["elements"]]
    ids = {e.id for e in top_k_elements(rec["text"], els, k=k)}
    needed = [c["args"]["element_id"] for c in rec["calls"] if "element_id" in c["args"]]
    return all(i in ids for i in needed)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-t1", type=int, default=14000)
    ap.add_argument("--train-t2", type=int, default=14000)
    ap.add_argument("--eval-t1", type=int, default=900)
    ap.add_argument("--eval-t2", type=int, default=900)
    args = ap.parse_args()
    rng = random.Random(42)
    t1 = read_jsonl(DATA_DIR / "tier1_examples.jsonl")
    t2 = read_jsonl(DATA_DIR / "tier2_examples.jsonl")
    out_train, out_eval = [], []
    for name, recs, ntr, nev in (("t1", t1, args.train_t1, args.eval_t1), ("t2", t2, args.train_t2, args.eval_t2)):
        rng.shuffle(recs)
        tr = [r for r in recs if not is_eval(r["template_id"])]
        ev = [r for r in recs if is_eval(r["template_id"])]
        for r in tr[:ntr]:
            out_train.append({**r, "tier": name, "split": "train"})
        for r in ev[:nev]:
            out_eval.append({**r, "tier": name, "split": "eval"})
        print(f"{name}: pool train={len(tr)} eval={len(ev)} -> using {min(ntr, len(tr))}/{min(nev, len(ev))}")
    for r in out_train + out_eval:
        r["shown"] = shown_elements(r)
    tr_ids = {r["template_id"] for r in out_train}
    assert not any(r["template_id"] in tr_ids for r in out_eval)
    rng.shuffle(out_train)
    write_jsonl(out_train, DATA_DIR / "split_train.jsonl")
    write_jsonl(out_eval, DATA_DIR / "split_eval.jsonl")
    t2e = [r for r in out_eval if r["tier"] == "t2"]
    hit = sum(target_in_topk(r) for r in t2e) / max(1, len(t2e))
    print(f"train={len(out_train)} eval={len(out_eval)}  Element-RAG recall@{K} on eval t2: {hit:.1%}")


if __name__ == "__main__":
    main()
