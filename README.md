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
| M1 | Board, legal move generation, drop, keys, perft over UCI | next |
| M2 | Referee, match runner, SPRT, opening EPD | |
| M3 | Search core and drop-aware hand-written eval | |
| M4 | Full search feature set, each toggle measured | |
| M5 | Texel-tuned eval | |
| M6 | NNUE, iterated | |
| M7 | Opening book, time management, Lazy SMP scaling | |

## Layout

| Path | Contents |
|------|----------|
| `src/` | the engine, C11 |
| `oracle/` | the reference move generator in pure Python and its tests |
| `tools/` | referee, match runner, SPRT, datagen driver, tuner, trainer (Python) |
| `tests/` | correctness suites that check the engine against the oracle |
| `nets/` | NNUE weights |
| `docs/` | rules, design notes, measured results |

## The oracle

`oracle/trapdoor.py` implements the rules and nothing else. It is slow and
written to be easy to check. Every C component gets compared against it.
`oracle/test_trapdoor.py` checks it with standard perft numbers, with a
second implementation built on python-chess that has to agree move for move
through the drop, and with every rule observed on chess.com's analysis
board. Both files were copied unchanged from the Pygin repository, so their
docstrings still give the paths they had there (`TrapDoor/...`).

## Building and testing

Needs a C11 compiler (clang or gcc; `make pgo` needs clang), Python 3.11 or newer and python-chess:

```bash
python3 -m pip install -r requirements.txt
```

```bash
make test
```

`make test` runs every correctness suite and must pass before each commit.
At the moment it runs the oracle suite, which takes about 3.5 s on an Apple
M5 Pro (`make test-full`, about 8 s).

Build targets. Until `src/` holds the engine, each of them stops with
"no C sources in src/ yet".

| Target | Output |
|--------|--------|
| `make release` | `build/trapdoor`, tuned for this machine |
| `make portable` | `build/trapdoor-portable`, no CPU-specific flags |
| `make debug` | `build/trapdoor-debug`, asserts on |
| `make sanitize` | `build/trapdoor-sanitize`, address and undefined-behaviour sanitizers |
| `make pgo` | `build/trapdoor-pgo`, profile-guided, trained on `bench` |

## Results

Every measured result goes into `docs/results.md`, with the date, the
machine, the instrument and the numbers.
