# TrapDoorEngine

A chess engine for chess.com's variant Trap Door Chess. The game is standard
chess until Black's 12th move. Right after that move the outer ring of the
board drops out with every piece on it, and play goes on on the 6x6 board
b2-g7. A king that falls loses. `docs/rules.md` has the full rules
and the positions each one was checked on.

The engine is for analysis and engine-vs-engine play. chess.com's fair-play
rules forbid engine help in rated games, so there is no live-game
integration.

## Status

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
| M6b | NNUE speed: lazy accumulator updates, tuned NEON/AVX2 inference, PGO around the net. Gate: a pinned NPS bench gain, and a timed SPRT win over M6 | done 20.12.2026: +45.42 % nodes per CPU second with the same search, +25.58 +/- 5.99 Elo at 100 ms per move. The PGO build waits until the net ships with the engine |
| M7 | Opening book, time management, Lazy SMP scaling | in progress: Lazy SMP works (option `Threads`), 4 threads beat 1 by +71.95 +/- 22.48 Elo at 50 ms per move. Time management: `stop` and `go infinite`, more time where the move is unclear, +25.02 +/- 7.07 Elo on a node clock and +13.38 +/- 5.51 with a real clock (5+0.05). The book is open |
| M8 | Search round two: eleven new search options and the M4 rejects again, each screened on a node clock | done 21.12.2026: futility up to depth 6 (`FutDepth`) passed, +6.66 +/- 3.46 Elo; then TT use in quiescence, double singular extension and history pruning together, +9.20 +/- 4.17 on top, and +6.27 +/- 3.00 with a real clock (5+0.05), since TT use in quiescence costs 11 % speed (all SPRT stopped at the bound); razoring rejected; the other nine NULL and off |
| M9 | The ideas of the audit (`docs/hunt.md`), one match each on a node clock | first part done 22.12.2026: `ThreatHist` (quiet move history split by attacked squares), `BadCaptLast` (losing captures after the quiet moves), `QsCorr` (correction history in quiescence too) and `MarginPct=80` (pruning margins 20 % narrower) passed. Together with `DeadDraw` (material nobody can win with scores 0) they beat the old defaults with a real clock (5+0.05) by +9.31 +/- 4.33 Elo (all SPRT stopped at the bound) and are on. `LMRCapt`, `ClockEval` and `MarginPct=65` were NULL, `MarginPct=125` was rejected. Six ideas and a new net (`v12fac`, stopped at +1.96 +/- 3.05 after 6,285 pairs) have no verdict |

M5b, M6b, M8 and M9 are not in the original prompt. M5b comes before M6 because
the net needs a lot of self-play, and faster search means more games per
hour. M6b speeds up the net itself, which is the most expensive part once
it is in. Node-identical speedups must keep the bench signature.

## Layout

| Path | Contents |
|------|----------|
| `src/` | the engine, C11 |
| `oracle/` | the reference move generator in pure Python and its tests |
| `tools/` | referee and match runner (`match.py`), match rounds (`campaign.py`), SPRT, speed comparison (`speed.py`), datagen driver, trainer, browser page (`play.py`), `freeze.sh`; the tuner is C (`texel.c`) |
| `openings/` | opening files of the matches |
| `campaigns/` | the results of every match round |
| `engines/` | frozen engines of the milestones, made by `tools/freeze.sh` (not in git) |
| `tests/` | correctness suites that check the engine against the oracle |
| `nets/` | NNUE weights; the net in use, `v12k200_df2c80e038b1.nnue`, is in git |
| `docs/` | rules, design notes, test gates, measured results |

## The oracle

`oracle/trapdoor.py` implements the rules and nothing else. It is slow and
written to be easy to check. Every C component gets compared against it.
`oracle/test_trapdoor.py` checks it with standard perft numbers, with a
second implementation built on python-chess that has to agree move for move
through the drop, and with every rule observed on chess.com's analysis
board. Both files were copied unchanged from the Pygin repository, so their
docstrings still give the paths they had there (`TrapDoor/...`).

## Building and testing

Needs a C11 compiler (clang or gcc; `make pgo` needs clang), Python 3.11 or newer, python-chess and numpy:

```bash
python3 -m pip install -r requirements.txt
```

```bash
make test
```

`make test` builds the engine in six variants and runs every
correctness suite: the oracle's own tests, FEN input checks, perft, perft
divides against the oracle on 266 positions around the drop, 10,000 random
games played through the oracle and all three builds side by side, the
bench signature, and the net code against a second implementation. It must
pass before each commit.
`docs/testing.md` lists what each suite checks and which planted bugs it
catches.

Build targets:

| Target | Output |
|--------|--------|
| `make release` | `build/trapdoor`, tuned for this machine |
| `make portable` | `build/trapdoor-portable`, no CPU-specific flags |
| `make debug` | `build/trapdoor-debug`, asserts on |
| `make sanitize` | `build/trapdoor-sanitize`, address and undefined-behaviour sanitizers |
| `make race` | `build/trapdoor-race`, thread sanitizer |
| `make plain` | `build/trapdoor-plain`, without the vector code of the net |
| `make texel` | `build/texel`, the tuner of the hand-written eval |
| `make nnuedata` | `build/libnnuedata.so`, training positions for `tools/train.py` |
| `make test-full` | everything in `make test`, deeper on the debug build, with 50,000 fuzz games |
| `make clean` | removes `build/` |
| `make pgo` | `build/trapdoor-pgo`, profile-guided, trained on `bench` and on searches with a net of random weights |

## Using it

The engine speaks UCI on stdin, plus a few test commands:

```bash
./build/trapdoor
```

```
position startpos moves e2e4 e7e5
d
perft 5
divide 3
bench
```

The engine starts with its hand-written eval. The net in `nets/` is much
stronger. Load it from the project folder with

```
setoption name EvalFile value nets/v12k200_df2c80e038b1.nnue
```

In a chess GUI, set the option `EvalFile` to the full path of that file.

`setoption name Threads value 8` searches with 8 threads. The default is 1,
which gives the same search every time.

`setoption name MultiPV value 3` makes `go` show the three best moves, each with
its score and its line. It works with up to 256.

`docs/design.md` describes the board and the protocol.

To play against it in a browser:

```bash
python3 tools/play.py
```

then open http://127.0.0.1:8765. The page shows the board, the countdown to
the drop, the engine's score and line, and the moves. You pick a side and how
long the engine thinks (0.1 to 5 s per move, one thread). The oracle referees
the game, as in the match runner. It loads `nets/v12k200_df2c80e038b1.nnue`;
`--net` takes another.

## Training a net

Needs PyTorch on top of the requirements. Self-play data comes from
`tools/datagen.py`; then:

```bash
make nnuedata
```

```bash
python3 tools/train.py pack data/v1 data/v2 data/v12.pack
```

```bash
python3 tools/train.py run data/v12.pack --name v12k200
```

The net lands in `nets/`, with its hash in the name, and the UCI option
`EvalFile` loads it. A net counts as better only after it wins an SPRT match.
`tools/datagen.py` with `--net nets/NAME.nnue` then makes the data for the
next one.

## Results

Every measured result goes into `docs/results.md`, with the date, the
machine, the instrument and the numbers.

## License

MIT, see `LICENSE`. It covers the code and the net.
