# Correctness gates

`make test` builds release, debug (asserts on) and sanitize (address and
undefined-behaviour sanitizers) and runs every suite below. It must pass
before every commit. About 65 s on an Apple M5 Pro (18 cores). `make
test-full` runs everything in `make test`, plus the oracle's `--full` mode,
full-depth perft and divide on the debug build, and 50,000 fuzz games.

Every suite takes the engine binary as its argument, so `plant_bugs.py` can
point the same suite at a broken build.

| Suite | Gate | What it checks | Time |
|-------|------|----------------|------|
| `oracle/test_trapdoor.py` | M0 | the oracle itself: standard perft, a second implementation on python-chess, the 14 chess.com rules | 3.5 s |
| `tools/sprt.py --selftest` | M2 | the GSPRT statistics (copied from Pygin): Wald bounds, sign and scale against a normal approximation, monotonicity | 0.1 s |
| `tests/test_fen.py` | input | 11 good FENs load (e.p. before and after the drop for both colours), 17 bad ones are refused (each once crashed the engine or split it from the oracle), bad `perft`/`divide` depths are refused, stale castling rights do not change the repetition key, 5 bad `position` commands keep the previous game, and `go` returns a legal, reproducible move; all three builds | 1 s |
| `tests/test_perft.py` | 4.1 | published perft numbers before the drop: start d6, kiwipete d5, positions 3-6 (debug and sanitize at shallow depth) | 1.4 s |
| `tests/test_divide.py` | 4.1 | perft divide equal to the oracle's on 266 positions: 200 from random games at fullmove 10-13, 50 that survived the drop, 16 hand-written (the oracle suite's move-11/12 positions and the chess.com rule positions given as FENs); 169 at depth 5, the rest at depth 4. A repeated root move or a total that is not the sum also fails | 0.8 s (+4 s each for debug and sanitize at depth - 2) |
| `tests/fuzz.py` | 4.2, 4.3 | 10,000 seeded random games through the oracle and all three builds side by side: legal move set, game status, countdown and FEN at every ply; both keys as one-to-one maps to the oracle's keys. Half the games start from the fixture FENs and resend `position fen ... moves ...` every ply | 45 s |
| debug build asserts | 4.3 | `pos_verify` after every `pos_make`: occupancy, mailbox, repetition key from scratch, checkers, canonical e.p., no rim pieces and no castling after the drop, the result matches the kings | inside the other suites |
| `tests/test_match.py` | M2 | a 1,000-pair match between two random movers: all 2,000 games replayed in the oracle give the recorded result and termination, W/D/L and the pentanomial follow from the per-game scores, every ending type occurs (one king falls, both fall, mate, stalemate, threefold, 50-move, insufficient material); an engine that plays an illegal move, sends a bare `bestmove`, crashes or does not answer loses with either colour; insufficient material on 8 hand positions and the Elo formula on fixed values | 15 s |
| `tests/test_bench.py` | 4.6 | `bench` prints the same node count on every build, equal to `tests/bench_signature.txt` | 2 s |

`tests/fixtures/divide.json` holds the oracle's divides. The oracle is too
slow to recompute them on every run, so `tests/gen_divide_fixtures.py`
computes them once (about 1 minute) and the file records the oracle's
SHA-256. `test_divide.py` refuses a fixture made by a different oracle.

The engine refuses FENs that no game can reach (two kings of one colour,
the side not to move in check, fullmove 0, more pieces than promotions can
make, malformed fields). The oracle accepts some of them. One position from
the oracle's own suite, `8/3k4/2P5/8/8/8/3K4/8 w - - 0 12`, has Black in
check with White to move, so it is left out of the fixtures.

The fuzz picks 80 % of its moves among those landing on b2-g7, as the
oracle's own suite does, so that games survive the drop. Of 10,000 games
(599,727 plies), 2,576 survive it. Game ends: one king fell 4,239, both
kings fell 3,168, 50-move rule 815, threefold repetition 687, checkmate
403, cut at 300 plies 362, stalemate 326.

The test driver (`tests/engine.py`) kills an engine that sends nothing for
120 s, reads every reply to its end even after an error line, and waits for
`readyok` after each `position` command, so one refused input cannot shift
the replies of later commands.

## Planted bugs (gate 4.7)

`python3 tests/plant_bugs.py <scratch dir>` first builds the unmodified
source in the scratch folder and requires every suite to pass there (the
control run), so a suite that fails for an unrelated reason cannot score
every bug as caught. Then it copies `src/` once per bug, makes a one-line
change, builds, and runs the suites against that build. A hang past the
timeout counts as caught. Nothing in the repository changes. About 9
minutes. Result on 17.12.2026, all 22 caught:

| Planted bug | fen | perft | divide | fuzz | asserts | bench |
|---|---|---|---|---|---|---|
| promotion stays on rank 8/1 after the drop | - | - | caught | caught | - | caught |
| knights may land on dropped squares | - | - | caught | caught | caught | caught |
| frozen rank-7 pawn may step onto the rim | - | - | caught | caught | - | - |
| no double step after the drop | - | - | caught | caught | - | caught |
| pinned bishop/queen moves off the pin line | - | caught | caught | caught | - | caught |
| double check allows non-king moves | - | caught | caught | caught | - | - |
| board mask applied on Black's 12th move (rule 8) | - | - | caught | caught | - | caught |
| floor drops one ply early | - | - | caught | caught | caught | caught |
| one fallen king is not a loss | - | - | caught | caught | caught | caught |
| no e.p. across the drop | - | - | caught | caught | - | caught |
| rook captured at home keeps its castling right | - | - | - | caught | - | - |
| incremental key misses the castling change | - | - | - | caught | caught | - |
| raw e.p. square kept (key and FEN) | - | - | caught | caught | caught | - |
| countdown missing from the TT key | - | - | - | caught | - | - |
| stalemate scored as a loss | - | - | - | caught | - | - |
| threefold counted at two | - | - | - | caught | - | - |
| 50-move rule one ply late | - | - | - | caught | - | - |
| FEN with the side not to move in check accepted | caught | - | - | - | - | - |
| FEN material limit removed (move-list overflow) | caught | - | - | - | - | - |
| FEN e.p. square not checked | caught | - | - | - | - | - |
| FEN pawn on rank 1/8 accepted | caught | - | - | - | - | - |
| perft depth not capped | caught | - | - | - | - | - |

"asserts" means the debug build's `bench` exited with an error (an assert
aborts it). The fuzz is the only suite that sees the game-level rules
(repetition, the 50-move rule, stalemate scoring) and the TT key, and the
FEN suite is the only one that sees input checks. If a change makes the
fuzz slower or smaller, or drops a FEN case, those rows lose their only
guard.
