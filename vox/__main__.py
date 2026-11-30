"""python -m vox [--dry-run] [--adapter models/router-ctx] [--text [COMMAND]]

Hold Ctrl+Space, speak, release. --text reads typed commands instead of the mic.
"""
from __future__ import annotations

import argparse
import threading
from pathlib import Path

from vox import config


def main() -> None:
    ap = argparse.ArgumentParser(prog="vox")
    ap.add_argument("--dry-run", action="store_true", help="show calls, never touch the system")
    ap.add_argument("--adapter", type=Path, default=config.MODELS_DIR / "router-ctx")
    ap.add_argument("--no-snap", action="store_true")
    ap.add_argument("--text", nargs="?", const="", default=None, metavar="COMMAND",
                    help='type commands instead of speaking; with a COMMAND, run just that one and exit')
    ap.add_argument("--no-overlay", action="store_true")
    ap.add_argument("--asr", default=config.ASR_BACKEND, help="whisper-large-v3-turbo (default), whisper-small.en, "
                                                             "moonshine-small")
    args = ap.parse_args()
    once = args.text or None  # a command given on the command line
    if once:
        args.no_overlay = True

    from vox.audio.asr import ASR, make_asr
    from vox.audio.tts import TTS
    from vox.grounding.entities import EntityIndex
    from vox.pipeline import Pipeline, is_yes
    from vox.router.model import Router

    print("[vox] loading models...")
    adapter = args.adapter if args.adapter and args.adapter.exists() else None
    if adapter is None:
        print("[vox] no adapter found, using the base router (slower, less accurate)")
    router = Router(adapter=adapter)
    tts = TTS()
    index = EntityIndex.build()
    print(f"[vox] indexed {len(index.apps)} apps, {len(index.files)} files")
    asr = None
    if args.text is None:
        home = Path.home()
        near = {home, home / "Desktop", home / "Documents", home / "Downloads"}
        hints = list(index.apps)[:50] + [f.name for f in index.folders if f.parent in near][:30]
        asr = make_asr(args.asr, hints=hints)

    overlay = None
    if not args.no_overlay:
        from vox.ui.overlay import Overlay

        overlay = Overlay("Vox (dry run)" if args.dry_run else "Vox")

    def state(s: str) -> None:
        print(f"[vox] {s}")
        if overlay:
            overlay.set_state(s)

    def confirm(prompt: str) -> bool:
        state(f"Confirm: {prompt}")
        if args.text is not None:
            tts.speak(prompt)
            return is_yes(input(f"{prompt} (yes/no) > "))
        tts.speak(prompt + " Hold the key and say yes or no.")
        audio = ASR.listen_push_to_talk(max_s=4.0)
        ans = asr.transcribe(audio)
        state(f"Heard: {ans!r}")
        return is_yes(ans)

    def on_update(res) -> None:
        if overlay:
            overlay.show(res)
        if res.calls:
            print("[vox] " + " ; ".join(str(c) for c in res.calls))

    pipe = Pipeline(asr=asr, router=router, tts=tts, index=index, dry_run=args.dry_run, confirm=confirm,
                    use_snapper=not args.no_snap, on_update=on_update)

    def loop() -> None:
        # Keep COM/UIA initialised for this whole thread so element handles stay valid between
        # the snapshot and the click.
        import uiautomation as auto

        _uia = auto.UIAutomationInitializerInThread()  # noqa: F841 (lives as long as the loop)
        while True:
            try:
                if once:
                    res = pipe.handle_text(once)
                    print(f"[vox] {res.spoken}  ({res.timings_ms.get('total', 0):.0f} ms)")
                    break
                if args.text is not None:
                    text = input("vox> ")
                    state("Thinking...")
                    res = pipe.handle_text(text)
                else:
                    state("Hold Ctrl+Space and speak")
                    audio = ASR.listen_push_to_talk()
                    state("Thinking...")
                    res = pipe.handle_audio(audio)
                print(f"[vox] {res.spoken}  ({res.timings_ms.get('total', 0):.0f} ms)")
            except (EOFError, KeyboardInterrupt):
                break
            except Exception as e:  # keep the assistant alive
                state(f"Error: {type(e).__name__}: {e}")

    if overlay:
        threading.Thread(target=loop, daemon=True).start()
        overlay.run()
    else:
        loop()


if __name__ == "__main__":
    main()
