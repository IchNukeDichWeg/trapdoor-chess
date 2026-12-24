# Trap Door Chess engine and analysis board

Play **Trap Door Chess** against the computer and analyse your games. TrapDoorEngine is
free and open source, made for the chess.com variant with the shrinking board, and runs on
your own computer.

**[Download for macOS](https://github.com/IchNukeDichWeg/trapdoor-chess/releases/latest)** ·
[Rules](docs/rules.md) · [Match results](docs/results.md)

![Trap Door Chess analysis board with engine lines and a game review after the rim has dropped](docs/play.png)

## What is Trap Door Chess?

Normal chess until Black's 12th move. Then the rim of the board drops with every piece on it,
and the game continues on the 6x6 board in the middle. A king that falls loses. If both
fall, it is a draw.

## What you can do

- **Play** against the engine with a clock, at full strength or weaker
- **Analyse** a FEN or PGN with up to 10 engine lines, variations and a full game review
- **Simulate** up to 20,000 quick games from any position to compare openings
- Use it as a **UCI engine** with several threads and MultiPV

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

### Linux, or from source

You also need `make` and clang or gcc. There is no Windows build.

```bash
git clone https://github.com/IchNukeDichWeg/trapdoor-chess.git
cd trapdoor-chess
make release
python3 tools/play.py
```

## The engine

- Written in C, with an alpha-beta search that counts the moves until the drop
- NNUE neural net trained only on its own games, built into the engine
- Every search change is tested in matches: v1.2 is +23.70 +/- 2.92 Elo stronger than v1.1

There is no rating list for this variant. [All results](docs/results.md) are against older
versions of the engine.

chess.com forbids engine help in rated games, so there is no connection to live games.

## More

[UCI options, tests and training](docs/development.md) · [Design](docs/design.md) ·
[Milestones](docs/milestones.md) · [MIT license](LICENSE)
