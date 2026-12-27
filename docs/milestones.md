# Milestones

How the engine got here, one row per milestone. The matches and their settings
are in `docs/results.md`.

| Milestone | What | State |
|-----------|------|-------|
| M0 | Project setup, oracle, `make test` | done |
| M1 | Board, legal move generation, drop, keys, perft over UCI | done |
| M2 | Referee, match runner, SPRT, opening EPD | done 17.12.2026 |
| M3 | Search core and drop-aware hand-written eval | done 17.12.2026 |
| M4 | Full search feature set, each toggle measured | done 18.12.2026 |
| M5 | Texel-tuned eval | done 19.12.2026 |
| M5b | Speed: search, move generation and TT (not the eval, which NNUE replaces), so self-play makes more games per hour. Gate: a pinned NPS bench gain, and a timed SPRT win over M5 | done 19.12.2026 |
| M6 | NNUE, iterated | in progress: the second net beats M5b by +234.12 +/- 13.38 Elo at 100 ms per move, so the gate is passed. More rounds follow until one brings less than 20 Elo (`docs/plan_m6.md`) |
| M6b | NNUE speed: lazy accumulator updates, tuned NEON/AVX2 inference, PGO around the net. Gate: a pinned NPS bench gain, and a timed SPRT win over M6 | done 20.12.2026: +45.42 % nodes per CPU second with the same search, +25.58 +/- 5.99 Elo at 100 ms per move. The net ships with the engine since 22.12.2026; the PGO build is not in use yet |
| M7 | Opening book, time management, Lazy SMP scaling | in progress: Lazy SMP works (option `Threads`), 4 threads beat 1 by +71.95 +/- 22.48 Elo at 50 ms per move. Time management: `stop` and `go infinite`, more time where the move is unclear, +25.02 +/- 7.07 Elo on a node clock and +13.38 +/- 5.51 with a real clock (5+0.05). The book is open |
| M8 | Search round two: eleven new search options and the M4 rejects again, each screened on a node clock | done 21.12.2026: futility up to depth 6 (`FutDepth`) passed, +6.66 +/- 3.46 Elo; then TT use in quiescence, double singular extension and history pruning together, +9.20 +/- 4.17 on top, and +6.27 +/- 3.00 with a real clock (5+0.05), since TT use in quiescence costs 11 % speed (all SPRT stopped at the bound); razoring rejected; the other nine NULL and off |
| M9 | The ideas of the audit (`docs/hunt.md`), one match each on a node clock | first part done 22.12.2026: `ThreatHist` (quiet move history split by attacked squares), `BadCaptLast` (losing captures after the quiet moves), `QsCorr` (correction history in quiescence too) and `MarginPct=80` (pruning margins 20 % narrower) passed. Together with `DeadDraw` (material nobody can win with scores 0) they beat the old defaults with a real clock (5+0.05) by +9.31 +/- 4.33 Elo (all SPRT stopped at the bound) and are on. `LMRCapt`, `ClockEval` and `MarginPct=65` were NULL, `MarginPct=125` was rejected. Six ideas and a new net (`v12fac`, stopped at +1.96 +/- 3.05 after 6,285 pairs) have no verdict |
| M10 | The six ideas M9 left open and `RepRoot`, on top of the M9 defaults (`tools/campaign.py --campaign m10`) | done on 23.12.2026 with five more ideas for the reductions and the correction history: `LMRDeep` is on, `TTBucket` passed with a 1 MB hash but gained nothing with 64 MB. Eight more ideas for the drop failed a cheap screen on 22.12.2026 and play no match |
| Rule fix | A pawn left on the new last rank by the drop promotes where it stands, and the new piece makes the move of that turn (`docs/rules.md`, rows 10 and 15 to 18). Version 1.0 has the old rule | done 23.12.2026, no match: the case is rare in self-play |
| Second audit | 112 findings in `docs/hunt2.md`; the speed patches and thirteen search ideas were played on a rented box | done 23.12.2026: `FailLowMove`, `FutLMR`, `QsTTStand`, `DeltaVal=150` and `TimeEarly=100` are on, and thirteen speed patches are in. Together +23.70 +/- 2.92 Elo against v1.1 at 5+0.05 on a Xeon. Released as v1.2. The nets, the test gaps and most other bugs of the report are open |
| Browser pages | Play with a clock, analyse and review games, simulate positions (`tools/play.py`), and the pages in the download | done 24.12.2026. The search and the net did not change, so there was no match |
| Move ordering and reductions | Three ideas to order or reduce quiet moves better (`tools/campaign.py --campaign order`) | done 27.12.2026: `ContHist4` and stronger reductions (`LMRBase=100`, `LMRDiv=160`) were rejected, `LMRSum` was NULL. All stay off |
| Lost games against Trapfish | 160 lost games read one by one and 2,800 games counted: v1.4 falls behind after the drop, and the search is the cause, not the net | done 27.12.2026: `NullSix` off (no null move after the drop) passed on the node clock on 26.12.2026, +6.25 +/- 3.56 Elo (SPRT stopped at its bound). `PawnPush`, `LMPSix` and `RFPSix`, less pruning after the drop, did not pass. v1.5 with `NullSix` off and a new net is level with Trapfish (27.12.2026), where v1.4 was 6.6 +/- 5.5 Elo behind |
| Net with positions from the search | `r100rold`, trained on 100M positions, 30M of them from inside searches | done 27.12.2026: +7.71 +/- 3.77 Elo against `b2n` at 5+0.05. With `NullSix` off it is v1.5, +10.22 +/- 3.78 Elo against v1.4 at 5+0.05, and level with Trapfish, +2.6 +/- 5.3 |

M5b, M6b and M8 to M10 are not in the original prompt. M5b comes before M6 because
the net needs a lot of self-play, and faster search means more games per
hour. M6b speeds up the net itself, which is the most expensive part once
it is in. Node-identical speedups must keep the bench signature.
