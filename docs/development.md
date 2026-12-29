# Developing TrapDoorEngine

## The UCI protocol

```
./build/trapdoor
position startpos moves e2e4 e7e5
go movetime 1000
```

A chess program that only knows the normal rules can use the engine up to Black's
12th move. After the drop it shows the wrong board and rejects legal moves.

A pawn that stands on the new last rank when the floor drops can promote on its own
square, and the new piece then makes the move of that turn. The engine writes both
parts as one move: `b2b2qb2e2` is b2=Q followed by Qb2-e2. Version 1.0 does not know
this rule.

| Option | Default | What it does |
|--------|---------|--------------|
| `Hash` | 64 | size of the hash table in MB, 1 to 4096 |
| `Threads` | 1 | threads to search with, up to 128 |
| `MultiPV` | 1 | how many best moves to show, up to 256 |
| `UCI_ShowWDL` | `false` | shows the chances of a win, a draw and a loss, in permille |
| `EvalFile` | `<builtin>` | the net: the built-in one, the path of another, or `<empty>` for the hand-written eval |

The other options switch parts of the search on and off for matches. With one
thread and a fixed depth or number of nodes the engine gives the same answer every time.

`bench`, `perft N`, `divide N`, `d` (shows the board) and `eval` work as extra
commands. [design.md](design.md) describes the whole protocol.

## How the engine works

The engine is plain C11 without dependencies. The position keeps a countdown to
the drop, and one mask cuts the 8x8 board down to 6x6, so move generation is the same
code before and after. The search is alpha-beta with a shared hash table and
the usual pruning, which holds back when the drop is close. The net has one input for the
countdown and separate king buckets for the two phases, because a rook in the
corner is worth something else when the corner is about to go.

| Path | Contents |
|------|----------|
| `src/` | the engine |
| `nets/` | the net that gets built in |
| `oracle/` | the reference rules in pure Python |
| `tests/` | the test suites |
| `tools/` | match runner, SPRT, data generation, trainer, browser page |
| `openings/`, `campaigns/` | openings and results of the matches |
| `docs/` | [rules](rules.md), [design](design.md), [tests](testing.md), [results](results.md), [milestones](milestones.md), [releases](releasing.md), [rented box](box.md), [audit](hunt.md) |

## Tests and matches

The tests need Python 3.11 or newer, python-chess and numpy:

```bash
python3 -m pip install -r requirements.txt
make test
```

`make test` builds the engine in several variants, one of them with memory checks and
one with a thread checker, and compares it with the reference rules in 10,000
random games. [testing.md](testing.md) lists what each suite checks and
which planted bugs it catches. The comment at the top of the `Makefile` lists the
other build targets.

A change to the search counts only after a match:

```bash
python3 tools/match.py build/new build/old --openings openings/trapdoor_2-6_seed4_b2n150.epd --clock 5+0.05 --pairs 3000 --sprt 0 4
```

## Training an NNUE net

This needs PyTorch too. The engine plays against itself, and the trainer learns
from the scores and results of those games:

```bash
python3 tools/datagen.py data/v3 --net nets/r100rold_ce36e5e5f8f8.nnue --nodes 10000 --until 07:00
make nnuedata
python3 tools/train.py pack data/v3 data/v3.pack
python3 tools/train.py run data/v3.pack --name v3
```

`pack --td` mixes the later scores of a game into each score, and `tools/relabel.py` makes
training positions from inside the search, with `--before` only those before the drop. `run --phase
before --init NET.nnue` then trains only that half of the net and leaves the other one as it was. `join BEFORE.nnue AFTER.nnue --name NAME`
puts the halves of two nets into one file, also with different widths. [plan_net.md](plan_net.md) has the commands.

The new net lands in `nets/` with its hash in the name. `EvalFile` loads it for a
match. To build it in, change `NET` in the `Makefile`.
