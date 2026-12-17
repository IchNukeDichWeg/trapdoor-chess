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
