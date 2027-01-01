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
| 17.12.2026 | Apple M5 Pro | `tools/match.py`, go nodes 5000, 2,000 pairs, seed 1 openings, runner without ucinewgame | ordering tie-break on the mover's squares vs 4d3b52d | -4.95 +/- 9.04 Elo, normalized -5.90, ptnml 324/186/993/217/280: NULL, kept because the symmetry gate needs it |
| 17.12.2026 | Apple M5 Pro | `symtest 1000 1`, every M4 option on | before / after the tie-break | 39 / 0 failures of 97,032 positions |
| 17.12.2026 | Apple M5 Pro | `tests/test_match.py`, same engine both sides, 30 pairs at go nodes 2000 | runner without / with ucinewgame per game | ptnml 4/3/15/3/5 / 0/0/30/0/0 |
| 17.12.2026 | Apple M5 Pro | M4 options, each alone at 4f4e4ce | bench on release, debug, sanitize; `symtest 1000 1`; tactics at 20,000 nodes | every option alone, all together, and four combinations: the same bench on all three builds, 0 symmetry failures, 212/212 tactics. All together with NullMinCD=2, PruneGuardCD=0, QsDropAll off: 211/212. RFP with PruneGuardCD=0: 211/212 even at 20,000 nodes |
| 17.12.2026 | Apple M5 Pro | M4 bench, depth 7 | each option alone vs 4,231,203 | Aspiration 4,052,091; CheckExt 7,533,909; NullMove 2,673,151; RFP 694,177; Futility 2,765,774; LMP 1,898,721; LMR 591,762; HistGravity 4,299,613; SEEPrune 3,253,517; QsSEE 3,787,386; Delta 3,359,073; IIR 4,172,000; CaptHist 4,657,915; ContHist 4,223,674; ProbCut 2,751,769; Singular 4,530,694; QsDropAll off 4,066,756; all together 153,208 |
| 17.12.2026 | Apple M5 Pro | `tools/match.py`, 17 workers, seed 2 openings | game rate, LMR on vs off | go nodes 5000: 160 games/s; 20000: 42 games/s; 50000: 18 games/s. LMR at those budgets (400 pairs, runner without ucinewgame): +47.19 +/- 20.84, +61.88 +/- 20.98, +91.06 +/- 20.14; at 50000 with ucinewgame, 500 pairs: +86.89 +/- 18.52 |
| 17.12.2026 | Apple M5 Pro | SPRT [0, 4] normalized, simulated with the 50k-node pair spread, 30 runs each | pairs to a verdict | 0 Elo: median 14,600, 11 of 30 reach 20,000 without one; +10: 2,300; +25: 1,050; +60: 500 |

## M4 search-feature campaign (18.12.2026)

Apple M5 Pro, 17 workers, `tools/campaign.py`, go nodes 50000,
`openings/trapdoor_2-6_seed2_20k.epd`, SPRT [0, 4] normalized, at most
20,000 pairs, binary at bench 4,231,203 (4f4e4ce..d8aac45), about 4.4 h.
Each test ran on top of every CONFIRMED test above it. Every run but
ProbCut stopped at a bound, so its Elo is a verdict, not an effect size.
State: `campaigns/m4_search.json`.

| Test | Verdict | Pairs | Elo | LLR | Ptnml |
|---|---|---|---|---|---|
| LMR | CONFIRMED | 506 | +86.18 +/- 18.36 | +2.953 | 29 / 41 / 228 / 71 / 137 |
| NullMove | CONFIRMED | 2,085 | +16.59 +/- 7.45 | +2.945 | 166 / 218 / 1180 / 293 / 228 |
| RFP | CONFIRMED | 1,069 | +34.56 +/- 11.53 | +2.949 | 82 / 132 / 525 / 152 / 178 |
| Futility | CONFIRMED | 3,570 | +10.37 +/- 5.77 | +2.957 | 281 / 491 / 1922 / 486 / 390 |
| LMP | CONFIRMED | 1,083 | +31.85 +/- 10.68 | +2.952 | 65 / 142 / 555 / 172 / 149 |
| Aspiration | CONFIRMED | 1,059 | +33.73 +/- 11.03 | +2.945 | 76 / 122 / 526 / 191 / 144 |
| CheckExt | REJECTED | 4,987 | -5.02 +/- 4.93 | -2.953 | 481 / 806 / 2502 / 772 / 426 |
| IIR | CONFIRMED | 9,108 | +4.94 +/- 3.60 | +2.971 | 751 / 1408 / 4629 / 1471 / 849 |
| HistGravity | CONFIRMED | 4,058 | +9.25 +/- 5.39 | +2.946 | 317 / 616 / 2050 / 684 / 391 |
| LMRHist | CONFIRMED | 4,655 | +8.29 +/- 5.04 | +2.961 | 387 / 650 / 2421 / 748 / 449 |
| ContHist | CONFIRMED | 10,851 | +4.29 +/- 3.25 | +2.954 | 896 / 1560 / 5747 / 1676 / 972 |
| CaptHist | CONFIRMED | 10,407 | +4.37 +/- 3.29 | +2.952 | 800 / 1594 / 5483 / 1604 / 926 |
| SEEPrune | CONFIRMED | 1,751 | +20.06 +/- 8.38 | +2.947 | 129 / 237 / 897 / 279 / 209 |
| QsSEE | CONFIRMED | 1,324 | +25.90 +/- 9.45 | +2.970 | 81 / 187 / 663 / 240 / 153 |
| Delta | CONFIRMED | 9,353 | +4.64 +/- 3.42 | +2.945 | 723 / 1349 / 5015 / 1487 / 779 |
| Improving | REJECTED | 1,033 | -30.52 +/- 10.75 | -2.954 | 120 / 206 / 505 / 139 / 63 |
| CorrHist | CONFIRMED | 2,722 | +13.28 +/- 6.65 | +2.964 | 202 / 414 / 1370 / 446 / 290 |
| ProbCut | NULL | 20,000 | +1.11 +/- 2.32 | -0.484 | 1564 / 2871 / 11064 / 2875 / 1626 |
| Singular | CONFIRMED | 2,090 | +16.80 +/- 7.54 | +2.945 | 161 / 278 / 1062 / 376 / 213 |
| NullMinCD=3 | REJECTED | 10,273 | -1.20 +/- 2.43 | -2.962 | 381 / 1237 / 7064 / 1254 / 337 |
| PruneGuardCD=1 | CONFIRMED | 848 | +37.22 +/- 10.79 | +2.958 | 34 / 85 / 489 / 146 / 94 |
| QsDropAll=false | CONFIRMED | 3,847 | +8.58 +/- 4.90 | +2.950 | 205 / 563 / 2180 / 635 / 264 |

With the confirmed defaults (91a5e41) the bench is 89,757, tactics 212/212
at 20,000 nodes, and symtest over 3,000 games finds 0 failures.

## M4 against M3 at a fixed time per move (19.12.2026)

Apple M5 Pro, 9 workers, `go movetime 100`, 1,000 pairs (fixed budget, no
early stop), `openings/trapdoor_2-6_seed2_20k.epd`, frozen engines m4
(53f2243) and m3 (4d3b52d). M4 wins 1,589, draws 210, loses 201:

| Elo | Normalized | Ptnml |
|---|---|---|
| +297.28 +/- 17.29 | +410.67 | 2 / 5 / 199 / 191 / 603 |

Ends: checkmate 1,767, threefold 128, insufficient material 42, kings
exploded 34, king exploded 23, 50-move 5, stalemate 1. No engine failures
and no illegal moves. This is self-play Elo against one opponent at 100 ms.

## Tuned eval against the hand weights, M5 gate (19.12.2026)

Apple M5 Pro, 17 workers, the same binary (dc6db05) with `TunedEval` on
against off, `openings/trapdoor_2-6_seed2_20k.epd`. The SPRT stopped at a
bound, so its Elo is too high and only its verdict counts. The fixed run
gives the size.

| Run | Pairs | Elo | Normalized | LLR | Ptnml |
|---|---|---|---|---|---|
| go nodes 50000, SPRT [0, 4] normalized | 402 | +142.28 +/- 19.38 | +197.19 | +2.951, CONFIRMED | 5 / 17 / 162 / 97 / 121 |
| go nodes 50000, fixed | 1,000 | +128.95 +/- 12.25 | +175.67 | | 17 / 58 / 404 / 240 / 281 |
| go nodes 5000, fixed | 1,000 | +113.49 +/- 13.69 | | | 54 / 61 / 399 / 172 / 314 |

The 50,000-node runs share their first 402 openings, so they are not two
independent results. The 5,000-node run picked the engine for the NNUE data
and used two builds that differ only in the weights. Both sides run the same
eval code on a fixed node count, and no timed match was run.

The fit: 120,000 games at 5,000 nodes per move, 10,051,139 positions,
6,178,140 of them usable. Loss on the held-out games:

| Phase | Positions | Hand | Tuned |
|---|---|---|---|
| countdown 24-13 | 61,476 | 0.64244 | 0.59707 |
| countdown 12-7 | 54,307 | 0.61898 | 0.54991 |
| countdown 6-2 | 38,481 | 0.57040 | 0.50330 |
| after the drop | 453,849 | 0.40988 | 0.40026 |
| all | 608,113 | 0.46222 | 0.44004 |

With `TunedEval` on the bench is 129,793, tactics 212/212 at 20,000 nodes,
and symtest over 3,000 games finds 0 failures.

## Speed, M5b gate (19.12.2026)

Apple M5 Pro, one thread, `tools/speed.py` at depth 13 (3,794,061 nodes on
11 positions). Every step searches the same nodes as m5. The steps were
measured one by one with 8 rounds, the total with 12.

| Step | Nodes per CPU second | 95 % interval |
|---|---|---|
| quiescence generates only captures and promotions | +60.25 % | +59.34 to +61.52 |
| one sort key per move | +12.90 % | +12.41 to +14.15 |
| quiet moves pruned before they are made | +2.00 % | +0.96 to +4.06 |
| prefetch of the child's hash entry | +1.24 % | +0.40 to +1.86 |
| move list only after the pre-move pruning | +11.20 % | +10.67 to +12.57 |
| exchange evaluation against a threshold | +4.01 % | +1.35 to +4.29 |
| hopeless quiet moves cut together | +1.96 % | +0.56 to +2.87 |
| the prefetch before the move is made | +1.77 % | +0.65 to +3.35 |
| **all, m5b against m5** | **+125.29 %** | +124.44 to +125.91 |

That is 2.94M to 6.61M nodes per CPU second, and 4,737 to 2,759
instructions per node. Two ideas stayed out because their gain was within
the noise: a PGO build (+0.36 %, -0.25 to +0.89) and the static eval in the
hash entry (+0.73 %, -1.89 to +1.55). The second is worth another try with
the net, whose eval costs more. The layout and the replacement rule of the
hash table did not change.

The timed match: 9 workers, `go movetime 100`, 1,000 pairs (fixed, no early
stop), `openings/trapdoor_2-6_seed2_20k.epd`, m5b (64051c9) against m5
(e506227).

| W / D / L | Elo | Normalized | LLR [0, 4] at the end | Ptnml |
|---|---|---|---|---|
| 887 / 582 / 531 | +62.51 +/- 8.44 | +115.31 | +5.545, CONFIRMED | 7 / 73 / 556 / 285 / 79 |

Ends: checkmate 1,414, threefold 400, insufficient material 102, kings
exploded 39, 50-move 23, stalemate 18, king exploded 4.

## First nets against the hand-written eval, M6 (19.12.2026)

Two nets with H 256, 30 epochs on 60.5M positions of `data/v1`, about 35
minutes each on an Apple M5 Pro. They differ only in `--k`, the scale that
turns a score into an expected result: 400 for `v1_de6c9b76fcd4`, 200 for
`v1k200_f6b03b6ffed0`. Their validation losses use different scales, so only
the matches compare them.

All matches: engine 479c4d8, opponent m5b (64051c9) unless noted,
`openings/trapdoor_2-6_seed2_20k.epd`, fixed number of pairs, no early stop.

| Match | Limit | Pairs | W / D / L | Elo | LLR [0, 4] at the end | Ptnml |
|---|---|---|---|---|---|---|
| v1 against m5b | 50,000 nodes | 1,000 | 1,571 / 250 / 179 | +298.62 +/- 16.38 | +6.350, CONFIRMED | 0 / 2 / 181 / 240 / 577 |
| v1k200 against m5b | 50,000 nodes | 1,000 | 1,602 / 234 / 164 | +314.63 +/- 16.99 | +6.171, CONFIRMED | 0 / 0 / 166 / 230 / 604 |
| v1k200 against v1 | 50,000 nodes | 1,500 | 1,112 / 804 / 1,084 | +3.24 +/- 6.63 | +0.407, no decision | 38 / 242 / 930 / 234 / 56 |
| v1k200 against m5b | 100 ms per move, 9 workers | 300 | 391 / 115 / 94 | +188.54 +/- 22.03 | +2.051, no decision | 0 / 3 / 99 / 96 / 102 |

Both nets beat the hand-written eval at equal nodes, and the two are equal
within the error. The timed match is lower because a net about halves the
nodes per second. It was too short for the test to reach its bound of 2.944,
although the error bar is far from zero.

## Countdown rows 21-24 filled (20.12.2026)

`v1k200_0831771be774` is `v1k200_f6b03b6ffed0` with the rows of countdown
21-24, which were zero, copied from 19 and 20. Both sides ran engine 479c4d8 at
50,000 nodes from `openings/trapdoor_2-6_seed2_20k.epd`, 1,500 pairs, fixed.

| W / D / L | Elo | LLR [0, 4] at the end | Ptnml |
|---|---|---|---|
| 1,053 / 884 / 1,063 | -1.16 +/- 2.44 | -0.773, no decision | 6 / 40 / 1417 / 32 / 5 |

NULL. The static eval two plies into a game is 28 cp from a 50,000-node search
instead of 180, but that does not change who wins. The trainer fills the rows
anyway, because the scores of the first moves are wrong without it.

## Second nets, from data made with the first one (20.12.2026)

`v2k200_0b4995467b97` is trained on `data/v2` alone (151.6M positions),
`v12k200_df2c80e038b1` on v1 and v2 together (212.1M). Both have H 256, `--k 200`
and 20 epochs: 56 and 78 minutes on an Apple M5 Pro. The current net in the
table is `v1k200_0831771be774`. Same engine (479c4d8) and openings as above,
fixed number of pairs, no early stop.

| Match | Limit | Pairs | W / D / L | Elo | LLR [0, 4] at the end | Ptnml |
|---|---|---|---|---|---|---|
| v2k200 against the current net | 50,000 nodes | 1,000 | 942 / 527 / 531 | +72.43 +/- 8.14 | +5.682, CONFIRMED | 3 / 54 / 550 / 315 / 78 |
| v12k200 against the current net | 50,000 nodes | 1,000 | 950 / 548 / 502 | +79.17 +/- 8.35 | +5.854, CONFIRMED | 2 / 50 / 537 / 320 / 91 |
| v12k200 against v2k200 | 50,000 nodes | 1,000 | 710 / 583 / 707 | +0.52 +/- 7.49 | -0.062, no decision | 21 / 160 / 631 / 171 / 17 |
| v12k200 against m5b | 100 ms per move, 9 workers | 1,000 | 1,422 / 331 / 247 | +234.12 +/- 13.38 | +6.594, CONFIRMED | 0 / 2 / 252 / 315 / 431 |

The last row is the M6 gate. `v12k200_df2c80e038b1` becomes the current net.
Adding the v1 data made no measurable difference, so the next round can train
on the newest data alone if time is short.

Validation loss (x 1000, lower is better) does not rank nets across data sets.
Each net is best on the kind of data it was trained on: on the v1 positions
v2k200 has 11.106 and the net it beats by 72 Elo has 9.179.

## Speed of the net, M6b gate (20.12.2026)

Apple M5 Pro, one thread, `tools/speed.py` at depth 13 with
`v12k200_df2c80e038b1` (5,284,641 nodes on 11 positions). Every step searches
the same nodes as m6net. 8 rounds per step, 12 for the total.

| Step | Nodes per CPU second | 95 % interval |
|---|---|---|
| last layers: weights in reading order, 32-bit sums | +22.07 % | +20.73 to +25.37 |
| table of finished scores | +10.57 % | +10.26 to +11.36 |
| first-layer sums from the parent position | +4.41 % | +1.47 to +5.76 |
| **all, m6b against m6net** | **+45.42 %** | +42.60 to +46.30 |

That is 3.09M to 4.51M nodes per CPU second, and 6,405 to 3,800 instructions
per node. Without a net the speed did not change measurably (+0.74 %, -2.22 to
+8.03).

Not used:

| Idea | Nodes per CPU second | 95 % interval |
|---|---|---|
| skip groups of inputs that are all zero (32 % of them) | -11.16 % | -12.91 to -10.11 |
| load the weight rows before the move is made | -3.52 % | -6.23 to +1.64 |
| PGO build trained with the net | +3.27 % | +2.22 to +4.75 |

The PGO build needs a net when the engine is built, so it waits until the net
ships with the engine.

The timed match: both sides with `v12k200_df2c80e038b1`, 9 workers, `go
movetime 100`, 1,000 pairs (fixed, no early stop),
`openings/trapdoor_2-6_seed2_20k.epd`, m6b (e6a6b5a) against m6net (479c4d8).

| W / D / L | Elo | LLR [0, 4] at the end | Ptnml |
|---|---|---|---|
| 785 / 577 / 638 | +25.58 +/- 5.99 | +3.784, CONFIRMED | 2 / 70 / 721 / 193 / 14 |

Ends: checkmate 1,420, threefold 416, insufficient material 75, kings
exploded 44, 50-move 25, stalemate 17, king exploded 3.

## Faster move lists (20.12.2026)

Apple M5 Pro, one thread, 300 positions from played games at depth 10 with
`v12k200_df2c80e038b1`. CPU cycles per node, the best of 6 interleaved runs per
block of 30 positions, because other programs kept the cores busy and times were
noisy. Two copies of the same code differed by 0.7 %.

| Build | Cycles per node | Speed against m6b |
|---|---|---|
| m6b (e6a6b5a) | 1,140 | |
| net: one loop for short updates, prefetch of the score table | 1,124 | +1.4 % |
| and the move list in stages, fewer quiet moves scored | 1,048 | +8.8 % |

The first step searches the same nodes as m6b. The second does not, because the
quiet moves read newer history scores. Nodes to depth 11 on 900 positions
changed by +0.6 % (95 %: -1.4 to +2.6), and at 10,000 nodes per move it scored
-1.56 +/- 8.45 Elo against m6b (1,000 pairs, 725 / 541 / 734, ptnml 36 / 166 /
607 / 153 / 38).

At a fixed time, m6c (2759fea) against m6b with `v12k200_df2c80e038b1` on both
sides: `go movetime 100`, 9 workers, 2,000 pairs (fixed, no early stop), W/D/L
1,440 / 1,162 / 1,398, ptnml 3 / 230 / 1,497 / 262 / 8, **+3.65 +/- 3.94 Elo**.
Positive, but inside the error. Other matches used part of the machine during
the first 14 minutes of the 50.

Tried and not used: the sums and the activation in one pass, with or without
the first small layer (no gain that repeated), a score table of 2^20 entries
(-2.5 %) and -O2 (-2.2 %).

## Threads (M7, 20.12.2026)

Apple M5 Pro (18 cores: 6 fast, 12 slower), net `v12k200`, 256 MB hash, 20
positions from games, each from an empty hash. Other programs kept part of the
machine busy during all runs of this section, so the numbers for 8 and 18
threads are probably too low. The speedup is the geometric mean over the
positions of the time one thread needs for depth 15, divided by the time here.

| Threads | Nodes per second | Nodes, against 1 thread | Speedup to depth 15 |
|---|---|---|---|
| 1 | 2.98M | 1.00 | 1.00 |
| 2 | 5.39M | 1.81 | 1.45 |
| 4 | 10.95M | 3.67 | 1.93 |
| 8 | 20.95M | 7.03 | 2.71 |
| 18 | 30.18M | 10.12 | 2.38 |

18 threads were not faster to the depth than 8. Repeated runs of one setting
differ by 10 to 20 %.

Match, 4 threads against 1 thread of the same engine: 120 pairs at 50 ms per
move, 3 games at a time, `trapdoor_2-6_seed2_20k.epd`, fixed number of games.
W/D/L 108/73/59, ptnml 0/5/70/36/9, **+71.95 +/- 22.48 Elo**.

Helpers that skip depths (three runs each, speedup to depth 15):

| Scheme | 4 threads | 8 threads |
|---|---|---|
| all threads go through all depths | 1.84, 1.83, 1.67 | 1.99, 1.85, 2.11 |
| blocks of 1 to 4 depths in turn (used) | 2.15, 2.21, 2.16 | 2.56, 2.35, 2.36 |
| every second helper leaves out even depths | 1.97, 2.03, 2.01 | 2.42, 2.33, 2.10 |

One thread searches the same tree as before (bench 122,079). The speed over 300
game positions, -0.70 %, is within the noise of that measurement (0.7 %).

## Time use per move (M7, 20.12.2026)

Instrument: a clock that counts nodes (`tools/match.py --clock 2+0.02
--nodes-time 1000`, 1,000 nodes per millisecond, so about the real speed of the
net at a third of the time). The games do not depend on the load of the machine;
another program kept 8 cores busy during these runs. Net `v12k200` on both
sides, `trapdoor_2-6_seed2_20k.epd`, a fixed number of pairs, no early stop.
`PartialIter` was measured at 10,000 nodes per move instead, because it acts only
when the hard limit cuts a depth.

| Test | Base | Pairs | Elo | Ptnml |
|---|---|---|---|---|
| PartialIter, 10,000 nodes | off | 1,500 | +11.59 +/- 4.94 | 15 / 109 / 1,172 / 169 / 35 |
| PartialIter, node clock | off | 800 | +0.22 +/- 0.74 | 0 / 1 / 797 / 2 / 0 |
| TimeMoves 22 | 30 | 800 | +9.34 +/- 6.88 | 7 / 86 / 567 / 137 / 3 |
| all of the bundle and TimeMoves 22 | TimeMoves 30 | 800 | **+25.02 +/- 7.07** | 2 / 70 / 550 / 167 / 11 |
| TimeNodes | TimeMoves 22 | 800 | +7.17 +/- 7.00 | 7 / 88 / 580 / 115 / 10 |
| TimeStable | TimeMoves 22 | 800 | +1.09 +/- 6.77 | 3 / 103 / 592 / 90 / 12 |
| TimeScore | TimeMoves 22 | 800 | -0.87 +/- 6.71 | 10 / 88 / 606 / 88 / 8 |
| TimeDrop 30 | TimeMoves 22 | 800 | -1.52 +/- 4.95 | 2 / 64 / 674 / 59 / 1 |
| the bundle (the four above) | TimeMoves 22 | 1,200 | +13.76 +/- 5.86 | 6 / 129 / 851 / 192 / 22 |
| the bundle | TimeMoves 22 and TimeNodes | 1,200 | +12.17 +/- 5.33 | 2 / 118 / 887 / 180 / 13 |

Alone, only TimeNodes showed a gain, and that one inside the error. Together the
four gain more than the sum of their single results, so they ship as a bundle.
Which of them it needs is not measured. The defaults are the bundle,
TimeMoves 22 and PartialIter. After the review two details changed: the stability count starts at depth 2,
and PartialIter acts in the main thread only. The final version was then checked
with a real clock on an idle Mac (21.12.2026, `--clock 5+0.05`, 1,000 pairs,
net on both sides, against the same binary with the old time rule):

| Test | Pairs | Elo | Ptnml | W / D / L |
|---|---|---|---|---|
| new time use vs old, real clock 5+0.05 | 1,000 | **+13.38 +/- 5.51** | 3 / 78 / 766 / 145 / 8 | 731 / 615 / 654 |

No game was lost on time. The gain is about half of the node-clock result; the
node clock gives 2+0.02 at a third of the real speed, so the two are not the
same time control.

## Search round two (M8, 21.12.2026)

Instrument: the node clock of the time tests (`--clock 2+0.02 --nodes-time
1000`), net `v12k200` on both sides, `trapdoor_2-6_seed2_20k.epd`, SPRT [0,4]
normalized, at most 3,000 pairs per test, same binary on both sides (bench
122,079 with every M8 option off). `tools/campaign.py --campaign m8`, state in
`campaigns/m8_search.json`. A confirmed test joins the base of the tests after
it. The node clock does not see speed, so a change that costs NPS looks free
here.

| Test | Base | Verdict | Pairs | Elo | LLR | Ptnml |
|---|---|---|---|---|---|---|
| QsTT | defaults | NULL | 3,000 | +4.46 +/- 3.46 | +1.847 | 21 / 344 / 2,192 / 423 / 20 |
| TTEval | defaults | NULL | 3,000 | -2.55 +/- 3.49 | -1.670 | 22 / 412 / 2,172 / 376 / 18 |
| NullR | defaults | NULL | 3,000 | -2.32 +/- 3.50 | -1.549 | 24 / 400 / 2,192 / 360 / 24 |
| LMRStat | defaults | NULL | 3,000 | +2.49 +/- 3.44 | +0.866 | 24 / 341 / 2,229 / 380 / 26 |
| LMPDepth | defaults | NULL | 3,000 | -0.93 +/- 3.45 | -0.867 | 23 / 380 / 2,207 / 370 / 20 |
| FutDepth | defaults | **CONFIRMED** | 2,946 | +6.66 +/- 3.46 | +2.945 | 15 / 319 / 2,180 / 402 / 30 |
| SingNeg | FutDepth | NULL | 3,000 | +2.32 +/- 3.38 | +0.800 | 18 / 348 / 2,232 / 380 / 22 |
| SingDouble | FutDepth | NULL | 3,000 | +4.75 +/- 3.44 | +2.023 | 10 / 366 / 2,178 / 424 / 22 |
| Razor | FutDepth | REJECTED | 2,293 | -6.90 +/- 3.92 | -2.963 | 21 / 320 / 1,694 / 245 / 13 |
| HistPrune | FutDepth | NULL | 3,000 | +3.47 +/- 3.40 | +1.389 | 15 / 354 / 2,207 / 404 / 20 |
| TTHist | FutDepth | NULL | 3,000 | +1.22 +/- 3.50 | +0.210 | 21 / 378 / 2,184 / 393 / 24 |
| Improving | FutDepth | NULL | 3,000 | -3.88 +/- 3.41 | -2.387 | 25 / 396 / 2,214 / 351 / 14 |
| ProbCut | FutDepth | NULL | 3,000 | -0.41 +/- 3.40 | -0.606 | 29 / 347 / 2,245 / 360 / 19 |
| CheckExt | FutDepth | NULL | 3,000 | -0.06 +/- 3.51 | -0.427 | 27 / 380 / 2,177 / 399 / 17 |

FutDepth is the new default (bench 116,490; with `FutDepth` off it is still
122,079). It stopped at the upper bound, so +6.66 is a verdict and not an
effect size. Razor is rejected. The M4 rejects (Improving,
CheckExt, ProbCut) stay off. Three NULLs lean positive (QsTT, SingDouble,
HistPrune); none of them reached a bound alone. The run of the three together
follows.

The three NULLs that leaned positive were then run together on top of the new
defaults (FutDepth on), same instrument, engine A with `QsTT`, `SingDouble` and
`HistPrune`, engine B without (record in `campaigns/m8_bundle.json`):

| Test | Base | Verdict | Pairs | Elo | nElo | LLR | Ptnml |
|---|---|---|---|---|---|---|---|
| QsTT + SingDouble + HistPrune | defaults with FutDepth | **CONFIRMED** | 2,135 | +9.20 +/- 4.17 | +23.02 | +2.961 | 13 / 221 / 1,568 / 306 / 27 |

Which of the three carries the gain is not measured, and the stopped-early
value is a verdict, not an effect size.

The node clock counts nodes, so it cannot see speed. A bench with the net on an
idle Mac (Apple Silicon, four rounds with the options interleaved, the first
round dropped as warm-up) shows that `QsTT` costs speed:

| Options on | Bench nodes | NPS (mean of 3) | vs none |
|---|---|---|---|
| none | 76,327 | 4,423,258 | |
| QsTT | 81,866 | 3,921,831 | -11.3 % |
| SingDouble | 80,305 | 4,457,192 | +0.8 % |
| HistPrune | 76,327 | 4,488,810 | +1.5 % |
| all three | 100,755 | 3,908,109 | -11.6 % |

The SingDouble and HistPrune rows are within the noise. An 11 % loss in speed
can cost as much as the +9.20 gain, so a match with a real clock decided it
(idle Mac, `--clock 5+0.05`, 9 workers, net on both sides, the same openings,
A with the three options and B without, SPRT [0,4], at most 3,000 pairs):

| Test | Base | Verdict | Pairs | Elo | nElo | LLR | Ptnml |
|---|---|---|---|---|---|---|---|
| QsTT + SingDouble + HistPrune, real clock 5+0.05 | defaults with FutDepth | **CONFIRMED** | 2,440 | +6.27 +/- 3.00 | +20.34 | +2.953 | 1 / 184 / 1,983 / 270 / 2 |

W / D / L 1,765 / 1,438 / 1,677. The gain survives the speed loss, so the
three are on by default (bench 118,129). It stopped at the bound, so +6.27 is
a verdict and not an effect size.

## The static eval in the hash table (21.12.2026): closed without a match

A hash entry has 16 unused bits, enough for the static eval of the position, so
a hit could skip the net. It was built and taken out again. The search was the
same node for node (bench 118,129, and 100,755 with the net), and a debug build
compared every stored eval with a fresh one. Cost of the whole process against
461e3d8, net `v12k200_df2c80e038b1`, 4 bench positions, 64 MB hash. The Mac was
busy (load about 70), so the instructions count and the cycles are only a hint:

| Nodes per search | Eval in the hash: instructions | Cycles | Score table 16 times larger: instructions | Cycles |
|---|---|---|---|---|
| 300,000 | -0.29 % | -0.81 % | +1.94 % (clearing it) | -0.83 % |
| 1,000,000 | -0.26 % | +2.21 % | -1.07 % | -0.64 % |
| 4,000,000 | -0.02 % | -1.04 % | -3.33 % | -1.33 % |
| 12,000,000 | +0.18 % | +1.18 % | not run | |

The score table of M6b (2^18 entries) already answers most evaluations that come
back. A quiescence node that stops at its static eval never reaches the hash
table, so the hash does not know those evals either. The larger score table
shows about how much any such cache can still save: 1 to 3 % of the
instructions, for 32 MB instead of 2.

## Speed patches of the audit (22.12.2026)

S-01 to S-05, S-07 to S-09 and S-11 of docs/hunt.md, a712f83 against f3cb0dc.
Apple M5 Pro, `tools/speed.py`, 12 rounds, net `v12k200_df2c80e038b1`, 64 MB
hash. Both engines search the same nodes (bench 118,129, and 100,755 with the
net). The Mac was busy (load about 20), so the intervals are wide.

| Positions | Speed | 95 % interval | Instructions per node |
|---|---|---|---|
| bench, depth 13 | +10.15 % | +8.86 to +23.05 | 3,750 to 3,320 |
| from games, 50,000 nodes | +17.25 % | +12.12 to +18.89 | 4,282 to 3,719 |
| from games, the old engine against itself (6 rounds) | -1.31 % | -3.23 to +0.64 | 4,278 and 4,285 |

The audit measured +9.29 % and +9.83 % for its version of these patches, so
+17.25 % is probably too high. No match was played.

`make pgo` now trains with a net of random weights too (S-12). The same
command, the PGO build against the release build of a712f83:

| Positions | Speed | 95 % interval | Instructions per node |
|---|---|---|---|
| bench, depth 13 (8 rounds) | +0.16 % | -2.22 to +1.59 | 3,317 to 3,333 |
| from games, 50,000 nodes (12 rounds) | -2.41 % | -4.24 to +0.03 | 3,724 to 3,733 |

Before, the PGO build was 30 to 35 % slower with a net. That is gone, but PGO
gives no speed here, so the release build stays the one that plays. The bench
positions are part of the training; those from games are not.

Measured again on 28.12.2026 on the same Mac, with the code of v1.5 and its net, 12 rounds on the positions
from games, 50,000 nodes each:

| B against A | Speed | 95 % interval |
|---|---|---|
| PGO against release | +3.47 % | +2.24 to +4.95 |
| release against PGO | -3.26 % | -3.64 to -2.76 |
| PGO against release, again | +3.04 % | +2.72 to +3.49 |
| release against a copy of itself | +0.08 % | -0.60 to +1.03 |

The node counts are the same. So PGO now gives about 3 % here. The Mac download is still a release build, and
no match was played.

## Two more nets from the same data (22.12.2026)

Both were trained on the 212,107,264 training positions of the current net
`v12k200_df2c80e038b1`, for 20 epochs like it. Validation loss x 1000, the lower the better:

| Net | Change in training | Target with K = 200 | Target with K per countdown group |
|---|---|---|---|
| `v12k200_df2c80e038b1` | current net | 8.482 | 12.694 |
| `v12cal_046d91280dad` | `--calibrate`: K fitted per countdown group (I-01) | 11.273 | 10.106 |
| `v12fac_e797cef0acaa` | `--factor`: the king buckets share rows while training (I-14) | 8.426 | not run |

Each of the first two wins on its own target, so a match had to decide. Both sides
ran the same engine on a node clock (2+0.02, `NodesTime=1000`, 17 workers, openings
`trapdoor_2-6_seed3_bal200.epd`), so only the net differs:

| `v12cal` against `v12k200` | |
|---|---|
| Games | 17,882 of 20,000 |
| Wins / draws / losses | 4,693 / 8,417 / 4,772 |
| Elo | -1.53 +/- 2.60 |
| Ptnml | 132 / 1857 / 5035 / 1792 / 125 |
| SPRT | [0,4] normalized, LLR -2.963, ACCEPT H0 (stopped early) |

`v12cal` is rejected as a replacement with the present search, and the current net
stays. Its scores have another size in centipawns, so docs/hunt.md asks for one more
match with fitted pruning margins (`MarginPct`, I-08) before I-01 is closed. The SPRT
stopped at a bound, so the Elo figure is biased and only the verdict counts. `v12fac`
played later the same day against `v12k200` on the same instrument, both with the M9
defaults and 12 workers, and was stopped for lack of time, without a verdict: 6,285 of
10,000 pairs, +1.96 +/- 3.05 Elo, LLR +0.797, ptnml 78 / 1231 / 3598 / 1298 / 80.

## Audit ideas in the search (M9, 22.12.2026)

`python3 tools/campaign.py --campaign m9`, state in `campaigns/m9_search.json`.
Node clock 2+0.02 with `NodesTime=1000`, 17 workers, net `v12k200_df2c80e038b1`,
openings `trapdoor_2-6_seed3_bal200.epd` (no opening with a decided side), SPRT
[0, 4] normalized, at most 10,000 pairs per test. Each test plays on top of the
options confirmed before it. The engine is the release build of 6874d40, whose
source last changed in 075b1bc. `ThreatHist` played first and `DeadDraw` moved from
the start to the end of the list (its first 1,230 pairs do not count, because the base has changed), because
it corrects a wrong score and becomes the default after a NULL too.
`MarginPct=80` joined the list when 125 was rejected, as I-08 of docs/hunt.md plans.
65 joined when 80 was confirmed; it is the third and last value of that plan.

| Test | Base | Verdict | Pairs | Elo | nElo | LLR | Ptnml |
|---|---|---|---|---|---|---|---|
| ThreatHist | defaults | CONFIRMED | 4,759 | +5.59 +/- 3.42 | +11.41 | +2.965 | 43 / 877 / 2784 / 994 / 61 |
| BadCaptLast | ThreatHist=true | CONFIRMED | 4,860 | +5.47 +/- 3.39 | +11.14 | +2.946 | 39 / 909 / 2843 / 998 / 71 |
| LMRCapt | ThreatHist=true BadCaptLast=true | NULL | 10,000 | -0.52 +/- 2.37 | -1.06 | -2.027 | 122 / 1961 / 5853 / 1953 / 111 |
| QsCorr | ThreatHist=true BadCaptLast=true | CONFIRMED | 6,083 | +4.66 +/- 3.08 | +9.33 | +2.953 | 72 / 1134 / 3520 / 1273 / 84 |
| MarginPct=125 | ThreatHist=true BadCaptLast=true QsCorr=true | REJECTED | 2,838 | -6.92 +/- 4.55 | -13.75 | -2.959 | 50 / 593 / 1649 / 512 / 34 |
| MarginPct=80 | ThreatHist=true BadCaptLast=true QsCorr=true | CONFIRMED | 3,379 | +7.71 +/- 4.20 | +15.22 | +2.953 | 41 / 618 / 1925 / 740 / 55 |
| MarginPct=65 | ThreatHist=true BadCaptLast=true QsCorr=true MarginPct=80 | NULL | 10,000 | +2.71 +/- 2.38 | +5.48 | +2.305 | 110 / 1918 / 5800 / 2050 / 122 |
| ClockEval | ThreatHist=true BadCaptLast=true QsCorr=true MarginPct=80 | NULL | 10,000 | +1.27 +/- 2.26 | +2.70 | +0.463 | 95 / 1795 / 6145 / 1872 / 93 |

`MarginPct=65` played its full budget against 80 and ended just short of the upper
bound. The budget was fixed before, so it stays a NULL and 80 stays the value.

An Elo figure from an SPRT that stopped at a bound is biased, so only the verdict
counts. A node clock does not see speed, so the four confirmed options played one
more match with a real clock before they became the default. `DeadDraw` joined them.
It corrects a wrong score and was to become the default unless rejected, so this match
tests exactly the new defaults. Apple M5 Pro, `--clock 5+0.05`, 9 workers, net on both
sides, the same openings, SPRT [0, 4], at most 3,000 pairs. The Mac was idle except for a
web scraper of another project that used 1 to 2 of the 18 cores:

| Test | Base | Verdict | Pairs | Elo | nElo | LLR | Ptnml |
|---|---|---|---|---|---|---|---|
| ThreatHist + BadCaptLast + QsCorr + MarginPct=80 + DeadDraw, real clock 5+0.05 | defaults of 6874d40 | **CONFIRMED** | 2,258 | +9.31 +/- 4.33 | +21.81 | +2.965 | 4 / 326 / 1489 / 423 / 16 |

W / D / L 1,173 / 2,291 / 1,052. All five are on by default now. The bench goes from
118,129 to 120,726 nodes, and with the net from 100,755 to 78,928. The engine with the
new defaults searches the same nodes as the one that played the match with the options set.
`DeadDraw` was not measured alone. Every match of M9 had the net on both sides, so the new
defaults are not measured with the hand-written eval.

`PruneGuardCD=2`, `TTBucket`, `CorrKing`, `LMRStat`, `SingNeg` and `TTHist` have not been
decided in this round. They need a new round, because the base engine has changed:
`--campaign m10`, where `TTBucket` plays with a 1 MB hash on both sides. With 64 MB the
table hardly fills in these games.

## Ideas for the drop, screened without a match (22.12.2026)

I-17 of `docs/hunt.md` lists seven ideas for the last plies before the drop, and B-04 a
milder score for a king that is lost by rule. The audit had no evidence for any of
them, so they had to pass a cheap screen before they could play a match. A prototype
of 4142394 had each one as an option. 2,400 positions of `data/v2`, 300 at each countdown from
2 to 9, went through the engine once per option with 30,000 nodes. Where the moves
differed, a search of 1,000,000 nodes after each move judged them. The gain is in win rate
x 1000 (a score of 200 cp counts as 909) against the unmodified engine over all
positions, with one standard error. `PushKeep` acts after the drop, so it had 600 positions of
its own, each with a pawn that can go to the rank before promotion.

| Option | What it does | Other move | Gain |
|---|---|---|---|
| twice the nodes | for comparison | 14.3 % | +2.23 +/- 0.82 |
| `MarginPct=85` | for comparison, a change that should do nothing | 17.4 % | -0.71 +/- 0.91 |
| `SeeDrop` 2 / 4 | SEE counts nothing on a rim square | 7.8 / 11.9 % | +0.28 +/- 0.50 / +0.96 +/- 0.76 |
| `QsRescue` 2 / 4 | quiescence also tries quiet moves from the rim inwards | 17.5 / 18.4 % | -0.82 +/- 0.93 / +0.25 +/- 0.78 |
| `DropLeaf` 1 / 2 | full plies in place of quiescence | 18.1 / 21.3 % | -0.99 +/- 1.06 / -0.22 +/- 1.08 |
| `RimCorr` | a second correction history for the rim pieces | 15.7 % | -0.82 +/- 0.88 |
| `LMRCD` 2 / 4 / 9 | one ply less reduction | 13.8 / 17.5 / 21.9 % | -1.15 +/- 0.83 / -1.31 +/- 0.95 / -2.20 +/- 1.05 |
| `CheckCD` 2 / 4 / 9 | extend a check to a king on the rim | 0.8 / 4.6 / 6.6 % | -0.29 +/- 0.27 / +0.02 +/- 0.54 / -0.25 +/- 0.62 |
| `DoomedBoth` 150 / 1000 | the score (cp) of a doomed king at countdown 2 with the other king on the rim | 1.7 / 0.3 % | +0.28 +/- 0.46 / +0.05 +/- 0.05 |
| `PushKeep`, after the drop | no pruning of a pawn push to the rank before promotion | 22.2 % | +1.02 +/- 1.35 |
| twice the nodes, after the drop | for comparison | 13.3 % | +3.43 +/- 1.61 |

The numbers after an option are the countdown from which it acts, or the score. An idea needed two
standard errors for a match. Twice the nodes got there in both sets, so the screen
can see a gain, but none of the ideas did. `DoomedBoth` also cost three of the drop
tactics with the net and two without it. All eight are closed and their code is not in the
engine. The judge is the engine itself, so an idea it misjudges in both places would not show.

## The win, draw and loss model (23.12.2026)

`tools/wdl.py` fitted `UCI_ShowWDL` on games of v1.1 against itself, 10,000 nodes per
move (`tools/datagen.py --seed 77`): 1,369,313 searched positions of 19,865 games. One game
in five stayed out of the fit. Those games against the model:

| Score of the side to move | Win before the drop, model / games | Draw | Loss | Win after the drop, model / games | Draw | Loss |
|---|---|---|---|---|---|---|
| under -400 | 0.1 / 0.2 % | 1.1 / 1.1 | 98.8 / 98.7 | 0.0 / 0.0 % | 3.2 / 3.3 | 96.8 / 96.7 |
| -400 to -200 | 1.3 / 1.4 % | 17.0 / 15.3 | 81.6 / 83.3 | 0.4 / 0.3 % | 53.3 / 46.6 | 46.3 / 53.1 |
| -200 to -100 | 5.1 / 4.0 % | 43.0 / 41.0 | 51.9 / 54.9 | 1.3 / 1.1 % | 80.3 / 76.1 | 18.4 / 22.7 |
| -100 to -30 | 10.9 / 9.5 % | 57.8 / 55.4 | 31.3 / 35.0 | 2.7 / 0.9 % | 88.7 / 91.3 | 8.7 / 7.7 |
| -30 to 30 | 17.9 / 14.7 % | 64.0 / 68.7 | 18.1 / 16.6 | 4.1 / 1.4 % | 91.8 / 97.1 | 4.1 / 1.5 |
| 30 to 100 | 31.0 / 32.7 % | 58.0 / 56.8 | 11.0 / 10.5 | 8.6 / 7.0 % | 88.7 / 92.0 | 2.7 / 1.0 |
| 100 to 200 | 52.0 / 52.8 % | 42.9 / 42.6 | 5.2 / 4.5 | 18.1 / 20.5 % | 80.6 / 78.3 | 1.3 / 1.1 |
| 200 to 400 | 81.3 / 81.1 % | 17.3 / 17.1 | 1.4 / 1.7 | 46.1 / 51.8 % | 53.6 / 47.8 | 0.4 / 0.4 |
| over 400 | 98.8 / 98.6 % | 1.2 / 1.1 | 0.1 / 0.2 | 96.8 / 96.5 % | 3.1 / 3.5 | 0.0 / 0.0 |

After the drop the model gives too few draws near an equal score: at -30 to 30 it says
91.8 %, and 97.1 % of the games were drawn. From -100 down to -400 it gives too many: at
-400 to -200 it says 53.3 %, and 46.6 % were drawn. Before the drop the largest
difference is 4.7 points, for the draws at -30 to 30. The fit replaces the one of
22.12.2026, which belonged to the net of v1.0. The numbers hold for two equal engines at
this speed. A longer think or a weaker opponent changes the chances, but not the score.

## The promotion rule, and 57 human games (23.12.2026)

Up to version 1.0 the engine and the reference rules held that a pawn standing on the
new last rank at the drop is stuck. chess.com lets it promote where it stands, and the new
piece moves in the same turn (`docs/rules.md`, rows 10 and 15 to 18). All match
results above were played with the old rule. In 7,741 self-play games of data/v2 a
White pawn stood on rank 7 at the drop in 0.06 % of the games and a Black pawn on
rank 2 in 0.13 %, so those Elo numbers should hardly change. People get such pawns
more often: it decided 1 of the 57 games below.

57 finished chess.com games of the variant (1,864 half-moves) were replayed with
version 1.0. Every one is legal under the new rules and ends as chess.com recorded it.
Each position was searched with the node counts below. A position counts as near equal
if its score is within 0.80, and as wrong if the score then moved by 1.20 or more within
8 half-moves although the losing side played the engine's own first choice.

| Nodes per position | Near equal | Wrong |
|---|---|---|
| 5,000 | 383 | 9 |
| 40,000 | 333 | 4 |
| 300,000 | 388 | 1 |

The one left at 300,000 nodes moved by 1.32, at move 2. The judge is the same engine a
few plies later, so a mistake that the net makes in all these positions stays hidden.

The search is the same where no pawn can reach that rank: `bench` stays at 78,928 with
the net. With the hand-written eval it goes from 120,726 to 120,903, all of it from the
one bench position with a White pawn on d7, and of the 600 small boards of
`tests/test_bench.py` 9 give another result with the hand-written eval and 11 with the
net. In all of them a pawn is near its last rank shortly before the drop. With the rule switched off in the source the
engine searches 454 opening positions of the 57 games to depth 9 and to depth 10 with
the same node counts as version 1.0. The new code costs 3 % more instructions per node
(`tools/speed.py --depth 11`, Apple M5 Pro, busy machine, so the time is not reliable:
-1.87 %, 95 % interval -3.06 to +1.41).

An engine with the old rule cannot read the new moves, so version 1.0 cannot play a
match against a newer one. The baseline is the first engine with this fix, which has
the search and the net of version 1.0.

## A night on a rented box (23.12.2026)

2x Xeon Gold 6330, 112 threads at 2.0 GHz without turbo, Ubuntu 26.04, no GPU. The
engine is 9a01a54 (bench 78,928), built with clang and PGO. All games follow the
promotion rule of 1295681, which was still too wide: after a promotion in place any
piece could move, on chess.com only the new one can. Both sides of every match had the
same rule. In the self-play data of the box (4,337,600 games) 12,160 games have a
promotion in place, and in 5,261 of them, 0.12 % of all games, another piece moved after
it. So the Elo numbers should hardly change. That is reasoning, not a measurement.

### Two rounds of data and nets

Each round is 2 hours of self-play at 10,000 nodes per move. The data of round 1 was
played by `v12k200_df2c80e038b1` and gave 68.6M training positions, that of round 2 by
`b1ft` and gave 69.5M. Every net has H 256 and `--factor`. All but `b1sc` start from the
weights of an older net (`tools/train.py run --init`, `--lr 2e-4`); `b1sc` starts from
random weights with `--lr 1e-3`.

Matches at 5+0.05 on a real clock, 42 workers, 1,000 pairs, fixed size, openings
`trapdoor_2-6_seed3_bal200.epd`, the same engine on both sides:

| Net | Trained on | Epochs | Opponent | W / D / L | Elo | Ptnml |
|---|---|---|---|---|---|---|
| `b1ft_990edbc54bbe`, from v12k200 | round 1 | 6 | v12k200 | 611 / 1,000 / 389 | +38.72 +/- 7.31 | 3 / 107 / 577 / 291 / 22 |
| `b1sc_3379a50bb1bc`, from zero | round 1 | 8 | v12k200 | 545 / 1,005 / 450 | +16.52 +/- 7.11 | 4 / 146 / 617 / 217 / 16 |
| `b2ft_78887d136174`, from b1ft | rounds 1 and 2 | 4 | b1ft | 525 / 1,018 / 457 | +11.82 +/- 6.64 | 2 / 145 / 643 / 203 / 7 |
| `b2n_f7bba62ca0b1`, from b1ft | round 2 | 6 | b1ft | 532 / 1,010 / 458 | +12.86 +/- 6.48 | 0 / 141 / 649 / 205 / 5 |

The rule fixed before the matches takes the net with the most Elo, so `b2n` goes on. The
matches do not tell `b2n` and `b2ft` apart.

### Search tests (M10)

`python3 tools/campaign.py --campaign m10`, state in `campaigns/m10_search.json`. The
instrument is the one of M9 with 83 workers. During the round the five new ideas moved
ahead of `RepRoot` and `TTBucket`. The games `RepRoot` had played by then do not count,
because `LMRDeep` joined the base later.

| Test | Base | Verdict | Pairs | Elo | nElo | LLR | Ptnml |
|---|---|---|---|---|---|---|---|
| LMRStat | defaults | NULL | 10,000 | -0.12 +/- 2.38 | -0.25 | -1.488 | 114 / 1995 / 5792 / 1982 / 117 |
| SingNeg | defaults | NULL | 10,000 | +0.19 +/- 2.39 | +0.39 | -1.070 | 118 / 1980 / 5793 / 1991 / 118 |
| CorrKing | defaults | NULL | 10,000 | -0.83 +/- 2.31 | -1.74 | -2.476 | 112 / 1889 / 6040 / 1853 / 106 |
| TTHist | defaults | NULL | 10,000 | -0.14 +/- 2.43 | -0.28 | -1.508 | 139 / 1992 / 5739 / 1998 / 132 |
| PruneGuardCD=2 | defaults | REJECTED | 1,779 | -11.53 +/- 5.69 | -23.17 | -2.949 | 27 / 403 / 1029 / 301 / 19 |
| LMRCut | defaults | NULL | 10,000 | +0.35 +/- 2.39 | +0.70 | -0.861 | 126 / 1955 / 5809 / 1993 / 117 |
| CorrPiece | defaults | NULL | 10,000 | -0.23 +/- 2.40 | -0.45 | -1.625 | 130 / 1979 / 5795 / 1966 / 130 |
| CorrCont | defaults | NULL | 10,000 | -0.35 +/- 2.39 | -0.70 | -1.790 | 128 / 1972 / 5801 / 1990 / 109 |
| LMRTTCapt | defaults | REJECTED | 6,479 | -2.41 +/- 2.94 | -4.90 | -2.963 | 81 / 1299 / 3801 / 1225 / 73 |
| LMRDeep | defaults | CONFIRMED | 5,244 | +5.23 +/- 3.31 | +10.51 | +2.952 | 62 / 969 / 3032 / 1111 / 70 |
| RepRoot | LMRDeep=true | REJECTED | 4,693 | -1.96 +/- 1.84 | -7.51 | -2.960 | 9 / 317 / 4088 / 276 / 3 |
| TTBucket | LMRDeep=true (both sides Hash=1) | CONFIRMED | 2,113 | +11.51 +/- 5.21 | +23.19 | +2.959 | 14 / 384 / 1192 / 494 / 29 |

A test that stopped at a bound gives a verdict; its Elo is biased. `TTBucket` stays off:
with the normal 64 MB hash it gained nothing (the last match of this section).

### Everything together

9a01a54 with `b2n` and `LMRDeep=true` against 1295681 with `v12k200`, which has the
search and the net of version 1.0 with the corrected rule. Both are clang PGO builds on
the same box. 5+0.05 on a real clock, 42 workers, 5,000 pairs, fixed size:

| W / D / L | Elo | Ptnml |
|---|---|---|
| 3,292 / 4,789 / 1,919 | +48.01 +/- 3.09 | 5 / 378 / 2958 / 1557 / 102 |

The new engine also has the AVX-512 code of 54f39c6, which a Mac does not use. The gain
on other machines is not measured.

### A third round, and a tuning that gave nothing

Round 3 is another 2 hours of self-play, played by `b2n`, with 69.9M training positions.
Both nets start from the weights of `b2n` and train with `--lr 2e-4`. The matches have the
same settings as in the first two rounds, and the engine is still 9a01a54:

| Net | Trained on | Epochs | Opponent | W / D / L | Elo | Ptnml |
|---|---|---|---|---|---|---|
| `b3ft_97f302bccfd3`, from b2n | rounds 2 and 3 | 4 | b2n | 484 / 1,048 / 468 | +2.78 +/- 6.43 | 1 / 167 / 647 / 185 / 0 |
| `b3n_bd500d2f4a54`, from b2n | round 3 | 6 | b2n | 475 / 1,026 / 499 | -4.17 +/- 6.22 | 4 / 161 / 696 / 133 / 6 |

A new net had to win by more than its error margin, so `b2n` stays.

`tools/spsa.py` tuned nine search numbers in 30,000 pairs at 2+0.02 on the node clock, with
`b2n` and `LMRDeep` (state in `campaigns/m10_spsa.json`):

| Number | Before | Tuned |
|---|---|---|
| LMRBase | 75 | 89 |
| LMRDiv | 170 | 180 |
| SEEQuiet | 50 | 53 |
| SEECapt | 100 | 119 |
| HistMargin | 1500 | 1758 |
| SingMargin | 20 | 18 |
| AspWindow | 25 | 29 |
| CorrCap | 64 | 42 |
| MarginPct | 80 | 81 |

The tuned numbers against the old ones, 5+0.05 on a real clock, 42 workers, 2,500 pairs,
fixed size: 1,253 / 2,521 / 1,226, +1.88 +/- 3.98 Elo, ptnml 6 / 385 / 1696 / 402 / 11. That
is no clear gain either, and the old numbers stay.

### The match for v1.1

The defaults against the strength of v1.0, both with the corrected promotion rule. Both
sides are the same clang PGO build of 3347631, so both have the AVX-512 code. One side
plays with its defaults (`b2n`, `LMRDeep`), the other with `EvalFile` set to `v12k200` and
`LMRDeep=false`. 5+0.05 on a real clock, 42 workers, 5,000 pairs, fixed size:

| W / D / L | Elo | Ptnml |
|---|---|---|
| 3,193 / 4,780 / 2,027 | +40.70 +/- 3.15 | 5 / 478 / 2963 / 1454 / 100 |

The +48.01 above came from a match in which only the new side had the AVX-512 code. That
probably explains the difference, but it was not measured on its own. No match was played on
a Mac.

### `TTBucket` with a 64 MB hash

`TTBucket` passed in M10 with 1 MB on both sides. With the default of 64 MB, the engine of
the v1.1 match against itself with the option on, same clock and workers, 2,500 pairs,
fixed size:

| W / D / L | Elo | Ptnml |
|---|---|---|
| 1,228 / 2,536 / 1,236 | -0.56 +/- 4.10 | 5 / 433 / 1637 / 415 / 10 |

There is no gain at this clock, so the option stays off. A longer game fills the table more
and could give another result; that was not measured.

## The second audit, played (23.12.2026)

Thirteen options from docs/hunt2.md were played on a rented 2x Xeon Gold 6330 (112 threads
at 2.0 GHz, Ubuntu, clang 21 PGO builds); the last one ended after midnight. Both sides had
the speed patches of the same audit. The openings are new,
`openings/trapdoor_2-6_seed4_b2n150.epd`: 20,000 positions that `b2n` scores within 150 cp.
More than half of the first 10,000 openings of the seed 3 file score above 100 cp with
`b2n`. These rows are therefore not pooled with older ones.

### One option at a time

2+0.02 on the node clock (1,000 nodes per ms), 111 workers, SPRT [0, 4] normalized, at most
10,000 pairs. An option that passed joined both sides of the next matches, in the order of the
table:

| Option | Finding | Games | W / D / L | Elo | Ptnml | LLR | Verdict |
|---|---|---|---|---|---|---|---|
| `FailLowMove` | B-102 | 12,738 | 2,461 / 7,979 / 2,298 | +4.45 +/- 2.98 | 57 / 1228 / 3653 / 1357 / 74 | +2.956 | CONFIRMED |
| `FailBlend` | I-109 | 17,528 | 3,043 / 11,367 / 3,118 | -1.49 +/- 2.48 | 86 / 1730 / 5200 / 1669 / 79 | -2.956 | REJECTED |
| `FutLMR` | I-107 | 7,690 | 1,453 / 4,930 / 1,307 | +6.60 +/- 3.76 | 27 / 717 / 2217 / 851 / 33 | +2.956 | CONFIRMED |
| `QsTTStand` | I-104 | 11,708 | 2,182 / 7,501 / 2,025 | +4.66 +/- 3.05 | 49 / 1094 / 3423 / 1227 / 61 | +2.947 | CONFIRMED |
| `QsEvasion` | I-102 | 20,000 | 3,480 / 13,041 / 3,479 | +0.02 +/- 2.28 | 82 / 1930 / 5967 / 1947 / 74 | -1.301 | NULL |
| `Hindsight` | I-110 | 20,000 | 3,565 / 12,898 / 3,537 | +0.49 +/- 2.31 | 92 / 1918 / 5944 / 1962 / 84 | -0.652 | NULL |
| `SingCutNeg` | I-108 | 20,000 | 3,482 / 12,991 / 3,527 | -0.78 +/- 2.30 | 76 / 1969 / 5982 / 1870 / 103 | -2.411 | NULL |
| `KingLost` | I-103 | 20,000 | 3,565 / 12,957 / 3,478 | +1.51 +/- 2.23 | 79 / 1784 / 6181 / 1883 / 73 | +0.841 | NULL |
| `DeltaVal=150` | I-106 | 8,640 | 1,627 / 5,535 / 1,478 | +5.99 +/- 3.55 | 28 / 802 / 2539 / 895 / 56 | +2.971 | CONFIRMED |
| `PawnHist` | I-111 | 20,000 | 3,549 / 13,036 / 3,415 | +2.33 +/- 2.28 | 90 / 1832 / 6008 / 1994 / 76 | +1.930 | NULL |
| `PriorBonus` | I-125 | 20,000 | 3,551 / 12,946 / 3,503 | +0.83 +/- 2.29 | 65 / 1955 / 5939 / 1949 / 92 | -0.165 | NULL |
| `LMRKiller` | I-115 | 14,154 | 2,438 / 9,193 / 2,523 | -2.09 +/- 2.76 | 65 / 1436 / 4152 / 1367 / 57 | -2.967 | REJECTED |
| `TimeEarly=50` | I-114 | 5,076 | 925 / 3,357 / 794 | +8.97 +/- 4.39 | 12 / 410 / 1578 / 511 / 27 | +2.946 | CONFIRMED |
| `DeltaVal=200` against 150 | I-106 | 20,000 | 3,520 / 13,059 / 3,421 | +1.72 +/- 2.27 | 83 / 1849 / 6027 / 1968 / 73 | +1.093 | NULL |
| `TimeEarly=100` against 50 | I-114 | 8,068 | 1,459 / 5,283 / 1,326 | +5.73 +/- 3.33 | 20 / 622 / 2627 / 735 / 30 | +2.953 | CONFIRMED |
| `TimeEarly=150` against 100 | I-114 | 20,000 | 3,446 / 13,154 / 3,400 | +0.80 +/- 2.04 | 49 / 1567 / 6728 / 1601 / 55 | -0.074 | NULL |

A match that stopped at a bound gives a verdict, and its Elo is biased. `PawnHist` and
`KingLost` have a positive LLR, but not enough for a verdict. The options that did not pass are
not in the engine.

### Everything together

The new engine against v1.1, two PGO builds, 5+0.05 on a real clock, 56 workers, fixed size. The
second row is the speed patches alone:

| New side | Pairs | W / D / L | Elo | Ptnml |
|---|---|---|---|---|
| speed patches and five options | 5,000 | 1,934 / 6,813 / 1,253 | +23.70 +/- 2.92 | 3 / 581 / 3177 / 1210 / 29 |
| speed patches | 3,000 | 1,038 / 4,056 / 906 | +7.64 +/- 3.50 | 5 / 381 / 2106 / 493 / 15 |

No game was lost on time. The speed patches gain most with AVX-512, less with AVX2, and several
of them do nothing on other processors (docs/hunt2.md has the numbers). No match was played on a
Mac, so the gain there is not known.

## The levels of the Play page (24.12.2026)

`tools/levels.py`, every level against the one below it, on an Apple M5 Pro. Levels 1 to 4 look one
move ahead and give the score of every move a random error (550, 280, 130 and 60 centipawns).
Levels 5 to 10 have a limit of 200 to 100,000 positions, and an error of 8 to 20 centipawns in
their first 8 moves only. The random mover, "level 0", plays any legal move.

| Level | against | Games | Score | Elo | Different openings |
|---|---|---|---|---|---|
| 1 | random moves | 300 | 98.3% | +708 +/- 108 | 299 |
| 2 | 1 | 300 | 91.3% | +409 +/- 59 | 300 |
| 3 | 2 | 300 | 91.2% | +405 +/- 60 | 300 |
| 4 | 3 | 300 | 74.8% | +189 +/- 40 | 298 |
| 5 | 4 | 300 | 85.5% | +308 +/- 51 | 278 |
| 6 | 5 | 300 | 82.2% | +265 +/- 44 | 239 |
| 7 | 6 | 300 | 85.0% | +301 +/- 43 | 219 |
| 8 | 7 | 300 | 84.7% | +297 +/- 42 | 145 |
| 9 | 8 | 60 | 78.3% | +223 +/- 72 | 33 |
| 10 | 9 | 60 | 75.8% | +199 +/- 60 | 38 |

These are games of the levels against each other. They do not say how strong a level is against
people, and the steps cannot be added up to a rating. The weakest level until v1.3.3 (30 positions
for each move) was about as strong as an error of 100: it lost 53.5% to 46.5% over 200 games.
An error in every move costs a stronger level a lot, because the engine has to search several
moves fully: 100,000 positions with 3 lines scored 14.2% in 60 games against the same number with one.

## Other open source engines (26.12.2026)

v1.4 against six other engines for this variant, `tools/match.py` on an Apple M5 Pro: 5 s + 0.05 s,
one thread and 64 MB hash per engine, 9 games at once, both colours from every opening, a fixed
number of games. Every engine ran behind a small adapter, v1.4 too. The other engines leave out the promotion of a pawn
on its own square after the drop (rule 10 in docs/rules.md) or play it differently from chess.com, so
the adapter translates it for them. trapdoor-stockfish has no promotion on the new last rank at
all, so the adapter makes a queen there. In a few positions an engine had no legal move of its own
and the adapter chose one. The adapters and the openings are not in this repository.

| Opponent | Games | W/D/L | Elo | Ptnml |
|---|---|---|---|---|
| Trapfish | 400 | 55/278/67 | -10.4 +/- 15.0 | 0 / 44 / 125 / 30 / 1 |
| awonder676/trapdoor | 400 | 106/259/35 | +62.3 +/- 15.4 | 0 / 12 / 108 / 77 / 3 |
| ninkhang237-svg/trapdoorchess-engine | 400 | 337/59/4 | +415.6 +/- 44.7 | 0 / 1 / 6 / 52 / 141 |
| Spentine/Fairy-Stockfish-Trap-Door | 400 | 341/55/4 | +427.3 +/- 45.2 | 0 / 1 / 4 / 52 / 143 |
| LouisbasilX/Trapdoorbot | 400 | 341/55/4 | +427.3 +/- 44.4 | 0 / 0 / 6 / 51 / 143 |
| Pawwz85/trapdoor-stockfish | 400 | 388/12/0 | +726.9 +/- 108.9 | 0 / 0 / 0 / 12 / 188 |
| Trapfish, second match | 2,800 | 377/1,993/430 | -6.6 +/- 5.5 | 6 / 252 / 946 / 181 / 15 |

The first six matches share 200 openings: 96 known ones, 89 from human games and 15 of random
moves close to the best one. The second match against Trapfish has 1,400 other openings, 5 to 9 random moves that
are each at most 60 centipawns worse than the best one. In both sets v1.4 sees at most 150
centipawns for either side with 1,000,000 nodes. The two Trapfish matches are not pooled.

Trapfish crashed in 4 games of the first match and in 3 of the second. They count as wins for
v1.4, and its last search showed a winning score in all seven. With draws instead, the first match is
-13.9 +/- 14.8 and the second one -6.9 +/- 5.5. These numbers hold for this time control on this machine only.

## No null move after the drop (26.12.2026)

v1.4 loses more points than Trapfish on the 6x6 board, although its net alone predicts the
results of the games slightly better. In some lost games null move hid the reason: the side to move
had no useful move left, and a free move looked fine. `python3 tools/campaign.py --campaign null` on an
Apple M5 Pro, 17 workers, 2+0.02 on a node clock (1,000 nodes per ms), openings
`trapdoor_2-6_seed4_b2n150.epd`, SPRT [0, 4] normalized; state in `campaigns/null_search.json`:

| Test | Base | Verdict | Pairs | Elo | nElo | LLR | Ptnml |
|---|---|---|---|---|---|---|---|
| NullSix=false | defaults | CONFIRMED | 3,863 | +6.25 +/- 3.56 | +13.60 | +2.964 | 27 / 634 / 2409 / 759 / 34 |
| NullVerify | NullSix=false | SKIPPED: needs NullSix | | | | | |
| NullStrict | NullSix=false | SKIPPED: needs NullSix | | | | | |

The test stopped at its bound, so the Elo is likely too high. `NullSix` is off by default now.

## Less pruning after the drop (26.12.2026)

Three more ideas from the lost games, on top of `NullSix` off, with the instrument of the section
above: `python3 tools/campaign.py --campaign six`, state in `campaigns/six_search.json`. None passed,
so the defaults did not change:

| Test | Base | Verdict | Pairs | Elo | nElo | LLR | Ptnml |
|---|---|---|---|---|---|---|---|
| PawnPush | defaults | NULL | 10,000 | +1.39 +/- 2.11 | +3.17 | +0.774 | 64 / 1632 / 6525 / 1718 / 61 |
| LMPSix=200 | defaults | REJECTED | 8,759 | -1.41 +/- 2.36 | -3.07 | -2.945 | 55 / 1649 / 5426 / 1570 / 59 |
| RFPSix=150 | defaults | NULL | 10,000 | +0.36 +/- 2.23 | +0.79 | -0.804 | 76 / 1834 / 6161 / 1851 / 78 |

## Nets with positions from the search (27.12.2026)

Before `b3t` every net was trained on positions of games only. These four also saw positions from inside
the search, each labelled with its own search (N-104 in docs/hunt2.md, the training is in
docs/plan_net.md). Each net played `b2n` with the same program on an Apple M5 Pro: 12 workers, 2+0.02 on
a node clock (1,000 nodes per ms), openings `trapdoor_2-6_seed4_b2n150.epd`, 10,000 pairs, fixed size:

| Net | W / D / L | Elo | Ptnml |
|---|---|---|---|
| `b3t_574529038da0` | 3,654 / 12,991 / 3,355 | +5.19 +/- 2.30 | 74 / 1821 / 5926 / 2090 / 89 |
| `r100r0_d7a6eb9c3769` | 3,853 / 12,803 / 3,344 | +8.84 +/- 2.33 | 84 / 1732 / 5894 / 2171 / 119 |
| `r100r15_e9c8e1b50db9` | 3,802 / 12,947 / 3,251 | +9.57 +/- 2.32 | 72 / 1744 / 5849 / 2231 / 104 |
| `r100rold_ce36e5e5f8f8` | 3,885 / 12,902 / 3,213 | +11.68 +/- 2.33 | 66 / 1693 / 5877 / 2231 / 133 |

The last three differ only in the share of the game result in the training target, and their Elo is too
close to rank them.

The best one then played `b2n` on a real clock, 5+0.05, 9 workers, the same machine, program and openings,
2,500 pairs, fixed size:

| Net | W / D / L | Elo | Ptnml |
|---|---|---|---|
| `r100rold_ce36e5e5f8f8` | 732 / 3,647 / 621 | +7.71 +/- 3.77 | 3 / 307 / 1779 / 398 / 13 |

`r100rold` becomes the built-in net. For about 11 of the 106 minutes one more core was busy with
compressing files.

## The win, draw and loss model for `r100rold` (27.12.2026)

The fit of 23.12.2026 belonged to `b2n`. The new one uses 20,000 games of the engine with `r100rold`
against itself, 10,000 nodes per move (`tools/datagen.py --seed 78`): 1,416,219 searched positions of
19,870 games. One game in five stayed out of the fit. Those games against the model, in percent, model /
games:

| Score of the side to move | Win before the drop | Draw | Loss | Win after the drop | Draw | Loss |
|---|---|---|---|---|---|---|
| under -400 | 0.0 / 0.0 | 1.2 / 1.2 | 98.8 / 98.8 | 0.0 / 0.0 | 3.8 / 4.1 | 96.2 / 95.9 |
| -400 to -200 | 1.0 / 0.8 | 21.4 / 20.4 | 77.6 / 78.9 | 0.2 / 0.3 | 60.6 / 58.3 | 39.2 / 41.4 |
| -200 to -100 | 3.8 / 3.7 | 50.5 / 49.2 | 45.6 / 47.1 | 1.0 / 0.8 | 83.0 / 80.4 | 16.0 / 18.9 |
| -100 to -30 | 8.4 / 8.3 | 65.8 / 65.0 | 25.7 / 26.7 | 1.8 / 0.6 | 92.1 / 93.2 | 6.1 / 6.1 |
| -30 to 30 | 14.0 / 11.1 | 71.9 / 76.5 | 14.1 / 12.4 | 2.8 / 1.0 | 94.4 / 97.9 | 2.8 / 1.1 |
| 30 to 100 | 25.4 / 23.4 | 66.1 / 67.8 | 8.5 / 8.9 | 6.0 / 5.2 | 92.2 / 94.0 | 1.8 / 0.8 |
| 100 to 200 | 45.5 / 43.2 | 50.7 / 52.2 | 3.9 / 4.7 | 16.0 / 18.0 | 83.0 / 81.3 | 1.0 / 0.7 |
| 200 to 400 | 77.7 / 76.5 | 21.3 / 22.6 | 1.0 / 0.9 | 38.6 / 39.3 | 61.1 / 60.2 | 0.2 / 0.4 |
| over 400 | 98.8 / 98.6 | 1.2 / 1.3 | 0.0 / 0.0 | 96.3 / 95.7 | 3.7 / 4.3 | 0.0 / 0.0 |

On the same games the loss of the old fit is 0.3668 before the drop and 0.1643 after it, that of the new
fit 0.3599 and 0.1585. The largest difference is still the draws at -30 to 30: before the drop the model
says 71.9 % and 76.5 % of the games were drawn, after it 94.4 % and 97.9 %.

## Move ordering and stronger reductions (27.12.2026)

`tools/campaign.py --campaign order`: three search ideas with the net `r100rold` on both sides, node clock
2+0.02 (`--nodes-time 1000`), 17 workers on an Apple M5 Pro, SPRT [0, 4] normalized, at most 10,000 pairs,
openings `trapdoor_2-6_seed4_b2n150.epd`. The state is in `campaigns/order_search.json`.

| Test | Verdict | Pairs | Elo | nElo | LLR | Ptnml |
|---|---|---|---|---|---|---|
| `ContHist4` | REJECTED | 6,137 | -2.46 +/- 2.88 | -5.25 | -2.949 | 44 / 1221 / 3690 / 1142 / 40 |
| `LMRSum` | NULL | 10,000 | +2.05 +/- 2.26 | +4.38 | +1.574 | 70 / 1850 / 6048 / 1956 / 76 |
| `LMRBase=100`, `LMRDiv=160` | REJECTED | 4,555 | -3.62 +/- 3.32 | -7.79 | -2.953 | 37 / 881 / 2818 / 778 / 41 |

The two rejected tests stopped at the bound, so their Elo looks worse than it is. `LMRSum` stays off: the
gain is within the error, and a node clock does not charge it for any time that it costs. The option for
stronger reductions was meant to go on top of a better move order, and there was none to put it on.

## v1.5 against v1.4 (27.12.2026)

The two frozen engines of `docs/testing.md`, each with its own net, on an Apple M5 Pro: 5+0.05 on a real
clock, 9 workers, 2,500 pairs, fixed size, openings `trapdoor_2-6_seed4_b2n150.epd`. v1.5 has the net
`r100rold` and `NullSix` off.

| W / D / L | Elo | Ptnml |
|---|---|---|
| 757 / 3,633 / 610 | +10.22 +/- 3.78 | 4 / 300 / 1744 / 449 / 3 |

The match was stopped after 802 pairs because the Mac was needed, and went on half an hour later. The two
changes were chosen in matches from the same openings.

## v1.5 against Trapfish (27.12.2026)

The long match of v1.4 again, with v1.5: the same 1,400 openings, the same Trapfish (499d424, still its newest
public version), 5+0.05, one thread and 64 MB hash per engine, 9 games at once on the Apple M5 Pro, fixed
size.

| Engine | W/D/L | Elo against Trapfish | Ptnml |
|---|---|---|---|
| v1.4 (26.12.2026) | 377/1,993/430 | -6.6 +/- 5.5 | 6 / 252 / 946 / 181 / 15 |
| v1.5 | 390/2,041/369 | +2.6 +/- 5.3 | 0 / 207 / 987 / 184 / 22 |

v1.5 is not shown to be the stronger one: zero is well within the error. Opening by opening it scored
9.2 +/- 6.8 Elo more than v1.4 did. Trapfish crashed in 2 games, which count as wins for v1.5; the last search
of v1.5 showed a winning score in both. With draws instead, the result is +2.4 +/- 5.3.

## Why v1.5 loses points to Trapfish (01.01.2027)

The 2,800 games of v1.5 against Trapfish at 5+0.05 (390 wins, 2,041 draws, 369 losses) were
searched for the causes of the losses. Apple M5 Pro, one core, no match was played.

**v1.5 is better before the drop and worse after it.** The turning point is the last position
in which the later loser's own score was still above -1.50:

| Turning point | v1.5 lost (369) | Trapfish lost (390) |
|---|---|---|
| bad from the opening | 63 | 57 |
| before the drop | 167 | 250 |
| moves 13 to 24 | 96 | 65 |
| moves 25 to 40 | 38 | 17 |
| later | 5 | 1 |

Bad openings hit both about equally often. In 29 of the 390 wins Trapfish
claimed a win at move 12 while its own king stood on the rim, which loses by rule 5 of
docs/rules.md. Counted as draws, these games would make the result -1.0 Elo and not +2.6,
which is inside the error either way.

**After the drop the scores of Trapfish predict the results better, but only with the memory
of earlier searches.** 598 positions after the drop, one per opening, 300,000 nodes each.
The number is the log loss against the result of the game with the scale fitted on the other
half, less the smallest loss possible; lower is better. The last row has the scores of the game
itself, with a median of 371,000 nodes for v1.5 and 280,000 for Trapfish:

| Memory | v1.5 | Trapfish | Difference |
|---|---|---|---|
| empty | 0.068 | 0.065 | +0.003 +/- 0.002 |
| kept over the last 8 own moves | 0.067 | 0.056 | +0.011 +/- 0.003 |
| in the game | 0.064 | 0.049 | +0.015 +/- 0.003 |

The errors are one standard error. With an empty memory the two are equal within the noise at
1,000, 10,000, 100,000 and 350,000 nodes too, so the net is probably not the main cause.
What Trapfish does better with its memory was not found. It kept the gain with a hash of
1 MB, without its correction histories, without its move histories, without all three, without its
rule for an upcoming repetition, and without its smaller depth after a better move. In v1.5
neither `TTBucket` nor `CorrPiece` with `CorrCont` lowered the error. A better prediction
is not a measured gain in Elo.

**What else was checked:**

| Cause | Result |
|---|---|
| search mistakes of 50 cp or more after the drop that repeat with 2M nodes, in up to 10 moves per game with a score inside 4.00 | 3.8 per 100 such moves in lost games, 1.0 in draws, 0 in wins; 29 % of 59 lost games had one. If all of those games became draws or wins, that would be about 13 or 27 Elo (ESTIMATE) |
| 29 single changes of the pruning options, 264 positions after the drop | none better than the default beyond the noise |
| time management | a simulated better split gave too few extra nodes to avoid more than a few of the mistakes (ESTIMATE) |
| endgame tables with 4 men | none of the 369 losses was still open with 4 men or fewer |
| king, bishop and pawn against king with the wrong bishop | drawn 13 times at scores of mostly +4.00 to +5.25; the option `WrongBishop` is made for them and is off; at most 2 Elo (ESTIMATE) |
