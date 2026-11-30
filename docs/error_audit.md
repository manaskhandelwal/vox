# Manual audit of Qwen3-4B (v2) errors on clean held-out commands

All 56 commands that Qwen3-4B (v2) got wrong on the clean set (594 commands) were read with the screen's
element list and sorted into three groups. Indices refer to the order printed by the audit script
(errors of `runs/cloud/qwen4-s0`, set `clean`, in file order).

| Group | n | Share of errors | Examples |
|---|---|---|---|
| Prediction equally valid (label convention) | 13 | 23% | `open_app` vs `switch_to_app` "Git Bash" (4, 8); query "best pizza near me" vs "what is best pizza near me" (6, 1); extra `label: workout` on a timer (7); reminder text "unmute the sound" vs "Unmute the audio" (9); `system_info(time)` vs reading the clock on screen (37); `window(maximize)` vs clicking the Maximize button (48, 53); `type_text` after opening a tab vs `type_into` the address bar (46); "open my downloads list" → `open_folder(Downloads)` where gold says unsupported (51); reading the Help button before clicking it, as asked (13); a correct call changed by snapping (10) |
| Ambiguous command (both readings defensible) | 8 | 14% | implicit extra steps the gold adds ("...so I can hear the reader" → `read_screen`, 2; "I need to take a screenshot" → `screenshot`, 3; "my eyes hurt" → dark mode, 5); "sitting there untouched" → delete vs open (0); `select_option` vs `type_into` on an editable combo box (36); "open the recipes folder" with or without Enter (33); a filter click before choosing "Last 7 days" (40); "best places to learn guitar chords" (11) |
| Model wrong | 35 | 63% | ordinal / position off by one or two (18, 22, 25, 29, 30, 39, 45, 49, 54); reading a nearby element instead of the value asked for (14, 15, 17, 27, 28, 34, 44, 50); wrong control for a relation ("next week" → Next month, 21; "hit okay" → Copy Level, 12); refusing a visible target (32, 38, 42, 43); file extension added to a new name (35); `submit` on a rename (19) |

Reading: 21 of 56 errors (37%, 3.5 points of the 594 commands) are label conventions or genuinely
ambiguous commands, so on this set Qwen3-4B's accuracy against an adjudicated reference is about 94%, and
the attainable ceiling with these labels is below 100%. Of the 35 real errors, 17 are on-screen grounding
(position, relation, or reading the right value), the target of the v3 changes.
