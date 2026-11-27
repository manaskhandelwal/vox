# Demo script (≤ 5 min, Wi-Fi off)

Setup: headset mic, `python -m vox` running, overlay top-right, Explorer and the demo page ready.
Open the local page first: `start demo\login.html` (opens from disk in the default browser).

| # | Say | Shows | Expected calls |
|---|---|---|---|
| 1 | "Open my cloud assignments folder." | snapping a messy spoken name to a real folder | `open_folder(path=…\cloud\assignments)` |
| 2 | "Volume thirty, dark mode on, and start a twenty-five minute focus timer." | 3 chained calls | `set_volume(level=30)` → `toggle_dark_mode(on=true)` → `set_timer(minutes=25, label="focus")` |
| 3 | (on demo/login.html) "Click sign in." | on-screen control via the accessibility tree | `click(element_id=…)` |
| 4 | "Type hello world in the search box." | typing into a specific field | `type_into(element_id=…, text="hello world")` |
| 5 | "Read what's on screen." | low-vision mode | `read_screen()` → spoken element names |
| 6 | "Delete notes dot text." → "Delete notes.txt?" → "No." | safety: resolved name in the question, cancel | `delete_file(…)` → "Okay, cancelled." |
| 7 | "Order me a pizza." | refusal instead of guessing | `unsupported` → "Sorry, I can't do that yet." |

Throughout: point at the overlay's transcript line, the calls, and the per-stage milliseconds.
End on the ablation table from `docs/results.md`.

## Rehearsal record

Fill in after running each line once with `--dry-run` and once live.

| # | dry-run | live | notes |
|---|---|---|---|
| 1 | ok | | snaps to `sem7\cloudssignments` (needed utterance-aware snapping + index depth 5) |
| 2 | ok | | 3 calls in order |
| 3 | ok (refused: page not open) | ok | live on demo/login.html: clicked Sign in, page shows "Signed in as guest" |
| 4 | ok | right element, not typed | confirmation declined because focus left the demo window; keep the page in front |
| 5 | ok | ok | reads the focused window |
| 6 | ok | | "I don't know which file you mean." when notes.txt does not exist; create it before the demo |
| 7 | ok | | refuses |
