"""Router runtime: tiny function-calling LM (+ optional LoRA adapter)."""
from __future__ import annotations

import time
from pathlib import Path

from vox import config
from vox.calls import Call
from vox.router.format import QWEN_END, RESP_START, build_messages, family, parse_output
from vox.tools.registry import TOOLS
from vox.uia.snapshot import Element


class Router:
    def __init__(self, base: str = config.ROUTER_BASE, adapter: Path | None = None, device: str | None = None,
                 with_tools: bool | None = None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        import json
        import os

        if adapter and base == config.ROUTER_BASE and (Path(adapter) / "adapter_config.json").exists():
            base = json.loads((Path(adapter) / "adapter_config.json").read_text())["base_model_name_or_path"]
            if "functiongemma" in base and not Path(base).exists():  # trained on a cloud copy of the base
                base = config.ROUTER_BASE
        self.base, self.fam = base, family(base)
        offline = os.environ.get("VOX_ALLOW_DOWNLOAD") != "1"
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        dtype = torch.bfloat16 if self.device == "cuda" else torch.float32
        try:  # offline: never download at runtime
            tok_src = adapter if adapter and (Path(adapter) / "tokenizer_config.json").exists() else base
            self.tok = AutoTokenizer.from_pretrained(tok_src, local_files_only=offline)
            model = AutoModelForCausalLM.from_pretrained(base, dtype=dtype, local_files_only=offline)
        except (OSError, ValueError) as e:
            raise RuntimeError(f"Router model '{base}' not available offline ({type(e).__name__}). "
                               "Run: python scripts/download_models.py") from e
        if adapter:
            from peft import PeftModel

            model = PeftModel.from_pretrained(model, str(adapter))
            model = model.merge_and_unload()
        self.model = model.to(self.device).eval()
        self.stop_ids = [i for i in {self.tok.convert_tokens_to_ids(RESP_START),
                                     self.tok.convert_tokens_to_ids("<end_of_turn>"),
                                     self.tok.convert_tokens_to_ids(QWEN_END),
                                     self.tok.eos_token_id} if isinstance(i, int) and i >= 0]
        # Fine-tuned adapters are trained without tool declarations in the prompt.
        self.with_tools = (adapter is None) if with_tools is None else with_tools
        self.last_ms = 0.0
        self.last_raw = ""

    def prompt_ids(self, text: str, window: str, elements: list[Element]):
        return self.tok.apply_chat_template(
            build_messages(text, window, elements, self.fam), tools=TOOLS if self.with_tools else None,
            add_generation_prompt=True, enable_thinking=False,
            return_tensors="pt", return_dict=True,
        )

    def route(self, text: str, window: str = "", elements: list[Element] | None = None) -> list[Call]:
        import torch

        t0 = time.perf_counter()
        enc = self.prompt_ids(text, window, elements or [])
        enc = {k: v.to(self.device) for k, v in enc.items()}
        with torch.inference_mode():
            out = self.model.generate(**enc, max_new_tokens=128, do_sample=False,
                                      eos_token_id=self.stop_ids, pad_token_id=self.tok.pad_token_id)
        gen = out[0, enc["input_ids"].shape[1]:]
        self.last_raw = self.tok.decode(gen, skip_special_tokens=False)
        self.last_ms = (time.perf_counter() - t0) * 1000
        return parse_output(self.last_raw)

    def route_batch(self, items: list[tuple[str, str, list[Element]]], max_new_tokens: int = 96) -> list[list[Call]]:
        """Greedy decode several prompts at once (left padding). Used by the evaluator."""
        import torch

        prompts = [self.tok.apply_chat_template(build_messages(t, w, e, self.fam),
                                                tools=TOOLS if self.with_tools else None,
                                                add_generation_prompt=True, tokenize=False, enable_thinking=False)
                   for t, w, e in items]
        self.tok.padding_side = "left"
        enc = self.tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to(self.device)
        with torch.inference_mode():
            out = self.model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False,
                                      eos_token_id=self.stop_ids, pad_token_id=self.tok.pad_token_id)
        gen = out[:, enc["input_ids"].shape[1]:]
        return [parse_output(self.tok.decode(g, skip_special_tokens=False)) for g in gen]
