# TrapDoorEngine: a Trap Door Chess engine

TrapDoorEngine is a free, open-source UCI chess engine for **Trap Door Chess**, the
chess.com variant with a shrinking board. In the browser it plays against you, analyses
your games and plays hundreds of games from any position. It evaluates with a neural net
(NNUE) trained on its own games.

![The Analyse page: a reviewed game after the drop, with only the inner 6x6 board left](docs/play.png)

## What is Trap Door Chess?

Trap Door Chess is normal chess until Black's 12th move. Right after that move the 28
squares on the rim drop out with every piece on them, and play goes on on the
6x6 board from b2 to g7. A king that falls loses. If both kings fall, the game is a draw.
[docs/rules.md](docs/rules.md) has the full rules and the positions each one was
checked on.

## Features

- Alpha-beta search that knows about the drop: it counts the moves left and
  treats a piece on the rim differently when its time runs out
- An NNUE evaluation trained only on the engine's own games, built into the
  binary, with fast code for Apple Silicon (NEON) and x86 (AVX2)
- Multi-threaded search (Lazy SMP), analysis with several lines (MultiPV), and
  time management
- Pages in the browser to play against it, to analyse games (FEN and PGN) and to try out
  positions in many quick games
- Rules checked against a second, slow implementation in Python, and search
  features tested in matches before they are turned on

## Download and install

The macOS build is on the
[releases page](https://github.com/IchNukeDichWeg/trapdoor-chess/releases). It
has one engine file for Apple Silicon and Intel Macs with AVX2, with the net inside, and the
browser pages. The engine
is not signed by Apple, so macOS blocks it after a download in the browser. This
command in the unpacked folder allows it:

```bash
xattr -d com.apple.quarantine trapdoor
```

On any other system, build it from source.

### Build from source

You need `make` and a C11 compiler (clang or gcc).

```bash
git clone https://github.com/IchNukeDichWeg/trapdoor-chess.git
cd trapdoor-chess
make release
```

The engine is then `build/trapdoor`, tuned for your CPU. It is developed and
tested on macOS with Apple Silicon. On Linux it played its test matches on Ubuntu 26.04
with an Intel Xeon. There is no Windows build.

## Play and analyse in the browser

The pages need Python 3.11 or newer, nothing else. Run this in the unpacked download, or in
the source folder after `make release`:

```bash
python3 tools/play.py
```

This starts a small server and opens http://127.0.0.1:8765 in your browser. If that port is
busy, the server takes the next free one and prints the address. Ctrl-C stops it. `--port 9000`
asks for a certain port, and `--no-open` leaves the browser alone. Everything runs on your
computer, and only this computer can open the pages.

- **Play**: a game against the engine, with a clock, or without one and a fixed time for each
  engine move. You can make the engine weaker with fewer positions per move, less depth, less
  time or no neural net. You can take moves back, pause the clock and start from any FEN.
- **Analyse**: paste a FEN or a PGN, open a file with many games, or set up a position on the
  board. The engine shows up to 10 lines at once. You can play variations, add marks and
  comments, and save the game as PGN. A review checks every move of a game, draws White's
  chances and marks the moves that gave away the most.
- **Simulate**: the engine plays up to 20,000 quick games against itself from one position. You
  see how often each side wins, how the games end and how each move scored, and you can open
  every game in Analyse. The last simulations stay in a list, so you can compare two openings.
  The two sides can also differ, for example the engine with its net against the engine without.

The settings have a light and a dark theme, 8 boards, 5 piece sets and a switch for the sounds.
Drag with the right mouse button to draw arrows on the board. Help explains the rules, the keys
and the words on the pages.

## Analyse positions over UCI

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
commands. [docs/design.md](docs/design.md) describes the whole protocol.

The engine is for analysis and for games between engines. chess.com's fair-play
rules forbid engine help in rated games, so there is no connection to live games.

## Strength

There is no rating list for this variant, so the engine is measured against its
own older versions. Some of the steps:

| Change | Elo | Limit |
|--------|-----|-------|
| the net against the hand-written eval | +234.12 +/- 13.38 | 100 ms per move |
| faster net code | +25.58 +/- 5.99 | 100 ms per move |
| two more rounds of training and `LMRDeep`, on a Xeon | +40.70 +/- 3.15 | 5 s + 0.05 s per move |
| the speed patches and search changes of the second audit, on a Xeon | +23.70 +/- 2.92 | 5 s + 0.05 s per move |
| 4 threads against 1 | +71.95 +/- 22.48 | 50 ms per move |

[docs/results.md](docs/results.md) has every match with its settings, also the
ideas that failed. [docs/milestones.md](docs/milestones.md) is the short version.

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
| `docs/` | [rules](docs/rules.md), [design](docs/design.md), [tests](docs/testing.md), [results](docs/results.md), [milestones](docs/milestones.md), [releases](docs/releasing.md), [rented box](docs/box.md), [audit](docs/hunt.md) |

## Development

The tests need Python 3.11 or newer, python-chess and numpy:

```bash
python3 -m pip install -r requirements.txt
make test
```

`make test` builds the engine in several variants, one of them with memory checks and
one with a thread checker, and compares it with the reference rules in 10,000
random games. [docs/testing.md](docs/testing.md) lists what each suite checks and
which planted bugs it catches. The comment at the top of the `Makefile` lists the
other build targets.

A change to the search counts only after a match:

```bash
python3 tools/match.py build/new build/old --openings openings/trapdoor_2-6_seed4_b2n150.epd --clock 5+0.05 --pairs 3000 --sprt 0 4
```

### Training an NNUE net

This needs PyTorch too. The engine plays against itself, and the trainer learns
from the scores and results of those games:

```bash
python3 tools/datagen.py data/v3 --net nets/b2n_f7bba62ca0b1.nnue --nodes 10000 --until 07:00
make nnuedata
python3 tools/train.py pack data/v3 data/v3.pack
python3 tools/train.py run data/v3.pack --name v3
```

The new net lands in `nets/` with its hash in the name. `EvalFile` loads it for a
match. To build it in, change `NET` in the `Makefile`.

## License

MIT, see [LICENSE](LICENSE). It covers the code and the net.
