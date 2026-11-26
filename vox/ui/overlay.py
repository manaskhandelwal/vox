"""Small always-on-top overlay: state, transcript, calls, per-stage latency."""
from __future__ import annotations

import queue
import tkinter as tk

BG, FG, DIM, ACC = "#16181d", "#e8e8e8", "#8a8f98", "#7cc4ff"


class Overlay:
    def __init__(self, title: str = "Vox"):
        self.q: queue.Queue = queue.Queue()
        self.root = tk.Tk()
        self.root.title(title)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=BG)
        w, h = 460, 190
        x = self.root.winfo_screenwidth() - w - 24
        self.root.geometry(f"{w}x{h}+{x}+24")
        mk = lambda size, color, bold=False: tk.Label(self.root, text="", bg=BG, fg=color, anchor="w", justify="left",
                                                     wraplength=w - 24, font=("Segoe UI", size, "bold" if bold else "normal"))
        self.state = mk(11, ACC, True)
        self.transcript = mk(13, FG)
        self.calls = tk.Label(self.root, text="", bg=BG, fg=FG, anchor="w", justify="left", wraplength=w - 24,
                              font=("Consolas", 10))
        self.spoken = mk(10, DIM)
        self.timing = tk.Label(self.root, text="", bg=BG, fg=DIM, anchor="w", font=("Consolas", 9))
        for wdg in (self.state, self.transcript, self.calls, self.spoken, self.timing):
            wdg.pack(fill="x", padx=12, pady=1)
        self.set_state("Hold Ctrl+Space and speak")
        self.root.after(50, self._drain)

    # Thread-safe API (called from the worker thread)
    def set_state(self, text: str) -> None:
        self.q.put(("state", text))

    def show(self, res) -> None:
        self.q.put(("result", res))

    def _drain(self) -> None:
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "state":
                    self.state.config(text=val)
                else:
                    self._render(val)
        except queue.Empty:
            pass
        self.root.after(50, self._drain)

    def _render(self, res) -> None:
        self.transcript.config(text=f"“{res.transcript}”" if res.transcript else "")
        self.calls.config(text="\n".join(f"→ {c}" for c in res.calls))
        self.spoken.config(text=res.spoken)
        t = res.timings_ms
        self.timing.config(text="  ".join(f"{k} {t.get(k, 0):.0f}" for k in ("asr", "snapshot", "router", "snap", "exec", "total")) + " ms")

    def run(self) -> None:
        self.root.mainloop()
