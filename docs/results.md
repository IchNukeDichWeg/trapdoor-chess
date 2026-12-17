# Measured results

Every measurement, newest last. Elo always with its error margin; a test
that stopped at an SPRT bound gives a verdict, not an effect size. Runs from
different instruments are never pooled.

| Date | Machine | Instrument | What | Result |
|------|---------|------------|------|--------|
| 17.12.2026 | Apple M5 Pro, macOS 27.2.1, Python 3.14.8 | wall clock | `make test` (oracle suite) | all checks pass, 3.5 s |
| 17.12.2026 | Apple M5 Pro, macOS 27.2.1, Python 3.14.8 | wall clock | `make test-full` (oracle suite `--full`) | all checks pass, 7.9 s |
| 17.12.2026 | Apple M5 Pro, macOS 27.2.1, Apple clang, 1 thread | perft (bulk counting) | start position perft 6 (119,060,324 nodes) | release 0.250 s (476M nodes/s), PGO 0.226 s (527M nodes/s), best of 3 |
| 17.12.2026 | Apple M5 Pro | bench signature | `bench` on release, PGO, portable, debug, sanitize | 14,272,527 on all five |
| 17.12.2026 | Apple M5 Pro, 17 workers | `tests/fuzz.py` | 10,000 games (half from fixture FENs), release + debug + sanitize side by side | all agree, 599,727 plies, 45 s |
| 17.12.2026 | Apple M5 Pro | `tests/test_divide.py` | 266 positions, depth 4-5 | 266/266 match the oracle |
| 17.12.2026 | Apple M5 Pro | `tests/plant_bugs.py` | control run + 22 planted bugs | control passes, 22/22 caught (table in docs/testing.md), 546 s |
| 17.12.2026 | Apple M5 Pro, Python 3.14.8 | wall clock | `make test` (M1 gates, three builds) | all pass, 65 s |
| 17.12.2026 | Apple M5 Pro | `tools/match.py`, random `go`, seeds 1 v 2 | 1,000 pairs, openings/trapdoor_2-6_seed1.epd | 912 games/s; W/D/L 416/1,236/348; ptnml 32/207/464/255/42; Elo +11.82 +/- 9.36 (seed noise, same engine); ends: Kings exploded 1,137, King exploded 741, insufficient 66, mate 23, stalemate 14, threefold 10, 50-move 9 |
| 17.12.2026 | Apple M5 Pro | `tools/match.py --sprt 0 10`, random `go`, seeds 3 v 4 | up to 2,000 pairs | stopped at 777 pairs (pairs counted in opening order), LLR -2.960, ACCEPT H0; Elo -10.96 +/- 10.48 (stopped-early value, biased) |
| 17.12.2026 | Apple M5 Pro | `tests/test_match.py` | M2 gate | all 18 checks pass, 15 s |
| 17.12.2026 | Apple M5 Pro | `tests/test_symmetry.py` (gate 4.4) | release 10,000 games, debug and sanitize 2,000 | 943,162 / 188,492 / 188,492 positions, 2,416 / 483 / 483 searched at depth 4, 0 failures; the first eval failed 72 of 188,492 (doomed pieces spent in square order), fixed before commit |
| 17.12.2026 | Apple M5 Pro | `tools/gen_tactics.py` (gate 4.5) | 300 games seed 1 + 4 hand positions, 1,200 candidates | 212 proved positions (115 only-win, 97 only-save) in 102 s; plain negamax and alpha-beta proofs agree; positions 5-6 plies out: none proved within 200,000 oracle nodes (60 games, 411 s) |
| 17.12.2026 | Apple M5 Pro | `tests/test_tactics.py`, nodes per position | 212 positions | search 198 at 1,000, 212 at 5,000, 212 at 20,000 (the gate); Player greedy 106, Player random 9 |
| 17.12.2026 | Apple M5 Pro | `tests/test_tactics.py`, planted drop heuristics off | 1,500-4,000 nodes | measured at 06d5e5d: qsearch-at-countdown-1 off solves 3-7 more than the clean build; doomed term, king-lost score or rescue bonus off solve 2 fewer to 1 more: no heuristic changes the result at the gate budget |
| 17.12.2026 | Apple M5 Pro | `tests/plant_bugs.py` | control + 27 bugs | control passes, 27/27 caught; stalemate-as-loss in the search only by the bench signature |
| 17.12.2026 | Apple M5 Pro | `tools/match.py`, same build both sides | 1,000 pairs, go nodes 5000 | -7.64 +/- 12.20 Elo: the null test of the instrument |
| 17.12.2026 | Apple M5 Pro | `tools/match.py`, go nodes 5000, 1,000 pairs | king slack penalty vs 06d5e5d | +61.61 +/- 12.57 Elo, normalized +76.28, ptnml 74/70/520/103/233 |
| 17.12.2026 | Apple M5 Pro | `tools/match.py`, go nodes 5000, 1,000 pairs | king rescue square not attacked vs 08d3d72 | +47.01 +/- 12.71 Elo, normalized +57.08, ptnml 91/87/496/114/212 |
| 17.12.2026 | Apple M5 Pro | M3 gate, `tools/match.py`, search at go nodes 5000, 500 pairs | vs Player random / greedy, at 4933db3 | random 1,000 W 0 D 0 L; greedy 999 W 0 D 1 L (06d5e5d: random 997/2/1, greedy 990/6/4) |
| 17.12.2026 | Apple M5 Pro | `bench` (depth 7, 12 positions) | release | 4,769,054 nodes; start position depth 10 in 3.5 s, 3.3M nps single thread |
