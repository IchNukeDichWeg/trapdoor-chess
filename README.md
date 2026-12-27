# Trap Door Chess engine and analysis board

Play **Trap Door Chess** against the computer and analyse your games. TrapDoorEngine is
free and open source, made for the chess.com variant with the shrinking board, and runs on
your own computer.

It is one of the strongest open source engines for this variant: in direct matches v1.4 beat
five of the six others we tested, and v1.5 is level with the sixth. [See the matches](#how-strong-is-it).

**[Download for macOS](https://github.com/IchNukeDichWeg/trapdoor-chess/releases/latest)** ·
[Windows](#windows) · [Linux](#linux-or-from-source) ·
[Rules](docs/rules.md) · [Match results](docs/results.md)

![Trap Door Chess analysis board with engine lines and a game review after the rim has dropped](docs/play.png)

## What is Trap Door Chess?

Trap Door Chess is a chess.com variant. It is normal chess until Black's 12th move. Then the
28 squares on the rim of the board drop with every piece on them, and the game continues on
the 6x6 board from b2 to g7. A king that falls loses. If both fall, it is a draw.

That changes how you play: a rook in the corner is lost if it does not get out in time, and a
castled king has to walk back to the middle. Normal chess engines do not know about the drop.
This one does. The [full rules](docs/rules.md) cover the special cases too, such as pawns that
promote when the rim drops.

## What you can do

### Play against the computer

Pick a time control from 1+0 to 15+10, set your own, or play without a clock. The engine has
ten levels, from one for your first games up, and its full strength. The levels vary their moves,
so games rarely repeat. You can also limit its depth or take away its neural net, take moves
back, pause, and start from any position.

### Analyse your games

Paste a FEN or a PGN, or set up a position on the board. The engine shows up to 10 lines with
arrows and the chances of a win, a draw and a loss. The game review checks every move and marks
the mistakes. You can add variations and comments and save everything as PGN.

### Simulate openings

Let the engine play up to 20,000 quick games from one position. You see how often each side
wins, how the games end and how each first move scores, so you can compare openings. Or pick two
to six moves: each one gets the same number of games, and the page tells you if one is really better.

The board comes in 8 colours with 5 piece sets, in a light and a dark theme.

## Install

### macOS (Apple Silicon and Intel)

You need Python 3.11 or newer, and on an Intel Mac a processor with AVX2.
[Download the latest release](https://github.com/IchNukeDichWeg/trapdoor-chess/releases/latest),
unpack it, and run this in the folder:

```bash
xattr -d com.apple.quarantine trapdoor
python3 tools/play.py
```

The first line allows the engine, because Apple has not signed it. The second one opens the
analysis board in your browser.

### Windows

It runs in WSL, the Linux system for Windows. Open PowerShell as administrator and install it:

```powershell
wsl --install
```

Restart Windows if it asks for it, open **Ubuntu** from the Start menu and run:

```bash
sudo apt update && sudo apt install -y git make gcc python3
git clone https://github.com/IchNukeDichWeg/trapdoor-chess.git
cd trapdoor-chess
make release
python3 tools/play.py
```

Then open http://127.0.0.1:8765 in your Windows browser. There is no native `.exe` yet.

### Linux, or from source

You need Python 3.11 or newer, `make` and clang or gcc.

```bash
git clone https://github.com/IchNukeDichWeg/trapdoor-chess.git
cd trapdoor-chess
make release
python3 tools/play.py
```

## The engine

TrapDoorEngine is a UCI engine written in C, with no dependencies.

- **Search:** alpha-beta that counts the moves until the drop, on one or more threads
- **Evaluation:** an NNUE neural net trained only on the engine's own games, built into the engine
- **Analysis:** MultiPV, and win, draw and loss chances
- **Rules:** checked against a second implementation in Python, in 10,000 random games

### How strong is it?

There is no rating list for this variant, so on 26.12.2026 v1.4 played direct matches against the
six other open source engines we could run. Each side had 5 seconds plus 0.05 seconds per move:

| Opponent | Games | Won | Drawn | Lost | Elo of v1.4 against it |
|----------|-------|-----|-------|------|------------------------|
| [trapdoor-stockfish](https://github.com/Pawwz85/trapdoor-stockfish) | 400 | 388 | 12 | 0 | +727 +/- 109 |
| [Trapdoorbot](https://github.com/LouisbasilX/Trapdoorbot) | 400 | 341 | 55 | 4 | +427 +/- 44 |
| [Fairy-Stockfish Trap Door](https://github.com/Spentine/Fairy-Stockfish-Trap-Door) | 400 | 341 | 55 | 4 | +427 +/- 45 |
| [trapdoorchess-engine](https://github.com/ninkhang237-svg/trapdoorchess-engine) | 400 | 337 | 59 | 4 | +416 +/- 45 |
| [awonder676/trapdoor](https://github.com/awonder676/trapdoor) | 400 | 106 | 259 | 35 | +62 +/- 15 |
| [Trapfish](https://github.com/Marinchoo/Trap-Door-Chess-NNUE) | 2,800 | 377 | 1,993 | 430 | -6.6 +/- 5.5 |

On 27.12.2026 v1.5 played Trapfish again, with the same openings and settings:

| Opponent | Games | Won | Drawn | Lost | Elo of v1.5 against it |
|----------|-------|-----|-------|------|------------------------|
| [Trapfish](https://github.com/Marinchoo/Trap-Door-Chess-NNUE) | 2,800 | 390 | 2,041 | 369 | +2.6 +/- 5.3 |

Trapfish was slightly stronger than v1.4. Between it and v1.5 there is no clear difference. The
Trapfish rows are longer matches, from other openings than the rest. The
settings are in the results, for [v1.4](docs/results.md#other-open-source-engines-26122026) and for
[v1.5](docs/results.md#v15-against-trapfish-27122026).

New versions also play against older ones:

| Change | Elo |
|--------|-----|
| neural net instead of the hand-written evaluation | +234.12 +/- 13.38 |
| v1.1 against v1.0 (search and net, same rules) | +40.70 +/- 3.15 |
| v1.2 against v1.1 | +23.70 +/- 2.92 |
| v1.5 against v1.4 (which plays like v1.2) | +10.22 +/- 3.78 |

[All results](docs/results.md) have the settings of each match, also for the ideas that failed.

chess.com forbids engine help in rated games, so there is no connection to live games.

## More

[UCI options, tests and training](docs/development.md) · [Design](docs/design.md) ·
[Milestones](docs/milestones.md) · [MIT license](LICENSE)
