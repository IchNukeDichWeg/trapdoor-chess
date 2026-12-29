# Correctness gates

`make test` builds release, debug (asserts on), sanitize (address and
undefined-behaviour sanitizers), race (thread sanitizer), plain (no vector code) and the
two tools in C, and runs every suite below. It must pass
before every commit. With the suites side by side it took 2 min 12 s on an Apple M5
Pro (18 cores, 22.12.2026, builds included). `make
test-full` runs everything in `make test`, plus the oracle's `--full` mode,
full-depth perft and divide on the debug build, and 50,000 fuzz games.

The engine starts with its built-in net. `test_bench`, `test_options` and
`test_tactics` run with the net and with the hand-written eval. The suites that
play matches or make data use the net, or set the eval they need. The other
suites that search set the hand-written eval (`HAND` in `tests/engine.py`), because their
positions and planted bugs were chosen with it.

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
| `tests/test_match.py` | M2 | a 1,000-pair match between two random movers: all 2,000 games replayed in the oracle give the recorded result and termination, W/D/L and the pentanomial follow from the per-game scores, every ending type occurs (one king falls, both fall, mate, stalemate, threefold, 50-move, insufficient material); an engine that plays an illegal move, sends a bare `bestmove`, crashes or does not answer loses with either colour; insufficient material on 8 hand positions and the Elo formula on fixed values; a match stopped by Ctrl-C and resumed with `--state` has the games of an unbroken one, and a state file of another match, a broken one or one in use is refused | 1 min |
| `tests/test_bench.py` | 4.6 | `bench` (search, depth 7) and `perftbench` print the same node counts on every build, equal to `tests/bench_signature.txt` (built-in net), `tests/bench_hand_signature.txt` (hand-written eval) and `tests/perft_signature.txt`; 600 small positions at depth 6 give the hashes in `tests/search_signature.txt` and `tests/search_hand_signature.txt` | 6 s |
| `tests/test_symmetry.py` | 4.4 | `symtest`: seeded random games inside the engine; at every ply the colour-flipped position (built directly, so also Black to move at an even countdown) is consistent, has the same eval from the side to move and the mirrored move list; 943,162 positions on release, 188,492 on debug and sanitize | 3 s |
| `tests/test_tactics.py` | 4.5 | the 212 drop tactics in `tests/fixtures/tactics.json`, each with one answer the oracle proved by searching every line to the drop (`tools/gen_tactics.py`); the engine must play every answer within 20,000 nodes, except one known position; release and sanitize. With the net up to 3 may come late | 3 s |
| `tests/test_nnue.py` | 6.1, 6.3 | three nets with random weights: `eval` equals a second implementation with its own feature numbers on 642 positions, and stays within 8 cp of the same net in floating point; kept sums and vector code equal plain C from scratch at every ply of random games; same bench on every build; a second net leaves nothing of the first behind; doomed kings; 17 damaged, foreign or overflowing files are refused, and the largest sums that fit are accepted; every build starts with the net of the Makefile | 4 s |
| `tests/test_traindata.py` | 6.3 | 80 self-play games, the same games behind other opening moves (copies) and with other scores (not copies): kept positions, counts, split by game and start position, features, countdown, stack and target equal a second implementation, and a net scores a sample as the engine scores the position, countdown rows without data are filled; `pack --td` equals a second implementation; `compare --results`; `join` keeps the scores of both halves; `tools/relabel.c` and `tools/relabel.py`: labels equal the engine's own searches, `--before` gives only positions before the drop, a stopped run goes on, other settings and damaged files are refused | 5 s |
| `tests/test_records.py` | data | the move, depth and score of 648 training records equal `go` on the same moves in a fresh engine | 1 s |
| `tests/test_netfile.py` | 6.3 | random float weights through `write_net`: the engine's `eval` stays within 4 cp on average; the learning rate rises and falls as planned | 1 s |
| `tests/test_runner.py` | M2 | each side hears its own clock, the Elo margin fits the spread of 2,000 samples, the SPRT accepts and rejects at its error rates, pairs count in the order of the openings | 15 s |
| `make test-avx2` | 6.1 | the AVX2 build under Rosetta gives the same evals and the same bench; skipped on other machines | 20 s |
| `tests/test_threads.py` | M7 | one thread searches the same tree after the number went up and down; with 6 threads the helpers search, depth, node and time limits hold, all drop tactics are solved except the known one of `test_tactics.py`; 20 positions on the debug build and under the thread sanitizer, with and without a net | 10 s |
| `tests/test_go.py` | M7 | `stop`, `isready` and `quit` act during a search, `go infinite` answers only after `stop`, other commands wait, the clock is kept, the end of the input; release, debug and the thread sanitizer | 5 s |
| `tests/test_mate.py` | rules | exact distance to mate of king and queen or rook against king (own retrograde table): no shorter mate claimed in 350 positions, the PV ends in mate; 200 positions around the 50-move limit, and one where only quiescence reaches it; 80 where only a third repetition saves the game; the drop tactics after a game that had the position once | 15 s |
| `tests/test_endings.py` | rules | `WrongBishop`: 12 drawn positions of king, bishop and pawns against a bare king score 0, 16 near misses do not; both colours, both edge files | 3 s |
| `tests/test_exact.py` | search | 259 positions: alpha-beta with hash table and aspiration, everything that prunes off, gives the score of plain minimax | 5 s |
| `tests/test_clock.py` | M7 | on the node clock 42 moves use between one and two times their plan, for both sides, increments, `movestogo` and the drop | 5 s |
| `tests/test_options.py` | options | every search option at its other values: a short `symtest` and `bench` on the debug build, and the pinned bench at the end, with the hand-written eval and with the net | 60 s |
| `tests/test_play.py` | browser pages | the server of `tools/play.py` without a browser: games to PGN and back; clocks, increments, time odds, pause, take back and time forfeit; the levels, their limits and random errors; engines that crash, hang or answer nonsense; live analysis and review, also where only one move is legal; a simulation whose PGN gives the same results in the oracle, its random first moves (none that loses, one search for each position, handicaps, the same ones from the same seed), which games count as different, the moves before it, moves that are compared (equal games for each, and six equal ones seldom told apart), its explorer and the list of the last ones; 4,238 requests with bad values; which files are served and who may ask; a busy port; no process is left after the end. The pages themselves (`tools/web`) have no suite | 22 s |
| `tests/test_pgn.py` | browser pages | `tools/pgn.py`: 4,250 moves written and read as the oracle has them, promotions in place among them; trees with variations, comments, marks and clock times to PGN and back; broken files and 3,000 random texts; import and export of the server | 6 s |
| `tests/test_wdl.py` | `UCI_ShowWDL` | off by default and the same search; the three numbers add up to 1000, a mate is a sure win or loss, a better score never has worse chances, the colour flip has the same numbers | 5 s |
| `tests/test_multipv.py` | MultiPV | 1 changes nothing in the output; more lists the best moves at every depth, in order and each once, and the answer is the first; with the pruning off each line has the score of its move searched alone; a search cut short, 3 threads, the clock; release, debug, sanitizer and the thread sanitizer | 60 s |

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
timeout counts as caught. Nothing in the repository changes. About 12
minutes. Result on 17.12.2026, all 27 caught:

| Planted bug | fen | perft | divide | fuzz | asserts | bench | symmetry | tactics |
|---|---|---|---|---|---|---|---|---|
| promotion stays on rank 8/1 after the drop | - | - | caught | caught | - | caught | - | - |
| knights may land on dropped squares | - | - | caught | caught | caught | caught | caught | - |
| rank-7 pawn may step onto the rim | - | - | caught | caught | - | - | caught | - |
| no double step after the drop | - | - | caught | caught | - | caught | - | - |
| pinned bishop/queen moves off the pin line | - | caught | caught | caught | caught | caught | caught | - |
| double check allows non-king moves | - | caught | caught | caught | - | caught | caught | - |
| board mask applied on Black's 12th move (rule 8) | - | - | caught | caught | - | caught | - | caught |
| floor drops one ply early | - | - | caught | caught | caught | caught | caught | caught |
| one fallen king is not a loss | - | - | caught | caught | caught | caught | caught | caught |
| no e.p. across the drop | - | - | caught | caught | - | caught | - | - |
| rook captured at home keeps its castling right | - | - | - | caught | - | caught | - | - |
| incremental key misses the castling change | - | - | - | caught | caught | caught | caught | - |
| raw e.p. square kept (key and FEN) | - | - | caught | caught | caught | caught | caught | - |
| countdown missing from the TT key | - | - | - | caught | - | caught | - | - |
| stalemate scored as a loss | - | - | - | caught | - | - | - | - |
| threefold counted at two | - | - | - | caught | - | - | - | - |
| 50-move rule one ply late | - | - | - | caught | - | - | - | - |
| FEN with the side not to move in check accepted | caught | - | - | - | - | - | - | - |
| FEN material limit removed (move-list overflow) | caught | - | - | - | - | - | - | - |
| FEN e.p. square not checked | caught | - | - | - | - | - | - | - |
| FEN pawn on rank 1/8 accepted | caught | - | - | - | - | - | - | - |
| perft depth not capped | caught | - | - | - | - | - | - | - |
| eval: pawn advance counted from White's side for Black too | - | - | - | - | - | caught | caught | - |
| search: the side whose king fell is scored as the winner | - | - | - | - | - | caught | - | caught |
| search: both kings falling scored as a loss | - | - | - | - | - | caught | - | caught |
| qsearch: mate scored as a draw | - | - | - | - | - | caught | - | caught |
| search: stalemate scored as a loss | - | - | - | - | - | caught | - | - |

"asserts" means the debug build's `bench` or `perftbench` exited with an
error (an assert aborts it). The fuzz is the only suite that sees the game-level rules
(repetition, the 50-move rule, stalemate scoring) and the TT key, and the
FEN suite is the only one that sees input checks. If a change makes the
fuzz slower or smaller, or drops a FEN case, those rows lose their only
guard.

Stalemate scored as a loss inside the search is caught only by the bench
signature, which changes for any search change, so that catch says little.
The tactics suite has no position where a stalemate must be avoided. Its
proof can only tell a win, a loss and "anything else" apart, and a
stalemate falls under "anything else", like a game that goes on.

The M5 bugs were run on 19.12.2026 against the suites in this table only;
the eval row ran again because its line of code moved.

| Planted bug | datagen | texel | symmetry | bench |
|---|---|---|---|---|
| eval: pawn advance counted from White's side for Black too | - | - | caught | caught |
| data: the result is White's for both sides | caught | - | - | - |
| data: the check flag is never set | caught | - | - | - |
| data: bare kings play on | caught | - | - | - |
| data: the hash survives into the next game | caught | - | - | - |
| data: the trace of the tempo has one sign | - | caught | - | - |
| data: the trace of lost material ignores the count | - | caught | - | - |

`tests/test_datagen.py` decodes a data file with its own reader and replays
every game through the oracle: position, countdown, check flag, move and
result must all agree. It also runs `tools/datagen.py` with a random net: the
shards must match what the engine writes with that net, and another net, no
net, a damaged net or a changed copy must stop the run. Ten bugs planted in
the script by hand were all caught: net not loaded, hash not recorded, hash
not compared, the original file loaded instead of the copy, copy not checked,
damaged copy, engine error ignored, empty name accepted, crash on a damaged
`meta.json`, data from before `--net` refused.

The options `decided` and `openings` are checked against the same games
without them. A decided game must be the start of the plain game and stop at
the right ply with the right winner. With `openings` only opening records may
differ, and their score must be what `go` gives on the same position. Six bugs
(20.12.2026) were caught by the datagen suite: the plies of both sides counted
together, games stopped before the drop, the win given to the side to move, no
game played to its end, the hash kept after a scored opening, the capture flag
taken from the random move. This run also showed that "bare kings play on" was
no longer caught, because no test game had such an end since the openings got
longer. The suite now replays a second file that has five of them.

`balanced` may only leave out games that start with more than 300 cp for a side, and
some of those must stay. With `forced` a game is the plain one up to the first
only move out of a check, and such a record has the turned score of the one before.
`tests/test_texel.py` runs the tuner's self-test,
which compares the trace with the eval on every position and has to find
hidden weights again, and feeds it six damaged files, which it must refuse.

The M5b bugs (19.12.2026) ran against symmetry, bench, divide, tactics and
the asserts. The bench suite now also pins 600 small positions
(`tests/search_signature.txt`), which it needs for the stalemate rows: with
the first one planted the bench itself stays 129,793.

| Planted bug | symmetry | bench suite |
|---|---|---|
| gen_noisy leaves out quiet promotions | caught | caught |
| has_legal counts a pawn that is pinned | caught | - |
| has_legal lets the king step into check | caught | caught |
| qsearch: stalemate ignored when the eval is above beta | - | caught |
| qsearch: stalemate ignored without captures | - | caught |
| see_ge: no x-ray behind a rook | - | caught |
| see_ge: an even exchange counts as lost | - | caught |
| search: quiet checks cut with the other quiet moves | - | caught |
| search: discovered checks not seen before the move | - | caught |

The M6 bugs (19.12.2026) ran against the two net suites, symmetry, bench,
divide, tactics and the asserts. Only the net suites see them, because every
other suite runs without a net: a piece that left stays in the kept sum; the
mirrored view shares the kept sum; the countdown is not an input; king
buckets of the full board after the drop; White's half first for both sides;
a doomed king is left to the net; the cached sums survive a new net; the hash
table survives a new net; a damaged file is accepted; copied games kept;
copies told by the opening moves; the same start on both sides of the split;
positions in check kept; White's half first for both sides in the training
data; the two blend weights swapped. All 15 caught, control clean. Four more
on 20.12.2026, all caught: scored openings use the result; opening positions
used again; the random move decides what is noisy; the opening is part of the
game.

The M6b bugs (20.12.2026) ran against the same suites, all caught: a captured
piece stays in the kept sum; the mirrored view uses the parent's sum; a move
into another king bucket uses the parent's sum; the score table forgets the
countdown; the score table survives a new net; the parents' sums survive a new
net; sums that overflow 32 bits are accepted; the second-layer bias or the
last-layer bias is left out of the range check; the piece sums are checked for
30 pieces; negative weights are left out of the range check; a bias that wraps
around is accepted; the largest biases wrap around; no cap on the score.

The bugs for the staged move list (20.12.2026) ran against symmetry, bench and
the asserts, all caught. By symmetry and bench: a piece on the king's line
always counts as a check; quiet moves score without the reply history;
gen_quiet leaves out castling; gen_quiet gives promotions too. By the bench
suite alone: the quiet moves come before the captures; the TT move is searched
twice. `symtest` now compares gen_quiet with gen_legal, and the fast check test
and the fast scores of quiet moves with the long way. The two bugs for the new
row sums (a piece that left stays in the sum, the fourth piece taken away is
forgotten) were caught by the net suites.

The bugs for the threads (20.12.2026) ran against `test_threads.py`, all caught:
no helper starts; the helpers share the main thread's net sums; the node limit
counts the main thread only; the helpers do not stop; they know no game before
the root; a helper's unfinished depth counts.

The eight bugs for the promotion in place (23.12.2026) ran against the short suites
(divide, exact, symmetry, mate, bench and 300 fuzz games), all caught: no such
promotion, another piece that moves after it, the own king left in check,
forgotten in the test for any legal move, a taken king that does not end the game, the hash move without its promotion, a king
in danger that the search does not see (by the bench only), and the pawn that steps
onto the rim.

The six bugs for MultiPV (22.12.2026) ran against `test_multipv.py`, all caught:
a line does not leave out the moves of the others; a later line goes into the
hash table as the root; the lines are not sorted; a stopped search answers with a
move of an unfinished depth; a helper answers with lines of an older depth; the
time plan counts the nodes of all lines. The second one got through until the
check with the lists two moves on was added.

No suite notices when a kept sum or score is never used again, because the
scores stay right and only the speed is lost. `tools/speed.py` is the check
for that.

`make test` runs the net code of this machine's vector unit and the plain C
loops (`make plain`). The AVX2 code ran through `test_nnue.py` as an x86-64
build under Rosetta on the M5 Pro (20.12.2026, all passed).

## The drop tactics suite (gate 4.5)

`tools/gen_tactics.py` takes positions 1-4 plies before the drop from 300
seeded random games, plus 4 hand positions. For each, the oracle searches
every line to the drop and keeps the position only when exactly one move
wins by force by the drop (`only-win`), or exactly one move avoids a forced
loss (`only-save`). 1,200 candidates gave 212 positions in 102 s on the
M5 Pro. A plain negamax and the alpha-beta proof give the same 212. Further
from the drop the Python proof is too slow: 60 games of positions 5-6 plies
out proved nothing within 200,000 oracle nodes each.

| Kind or tag | Positions |
|---|---|
| only-win | 115 |
| only-save | 97 |
| king-escape (the mover's king on the rim) | 186 |
| king-trap (the other king on the rim) | 132 |
| last-rank-pawn (a pawn on its last inner rank) | 4 |
| drop-mate (the answer mates on 6x6) | 2 |
| drop-stalemate (the only escape stalemates) | 2 |
| mate-fails (another move mates on 8x8 but is not the answer) | 2 |

The four hand positions cover the themes random games miss: the 12th-move
mate that loses (`r1r4k/8/8/8/8/3q4/1K6/8 b - - 0 12`, 12...Qc2 mates on
8x8 but Kh8 falls), the guard that falls (`r1r5/6k1/8/8/8/3q4/1K6/8 b - - 0
12`, 12...Qc2 is only check, 12...Rc2 mates), the stalemate made by the
drop, and a mate on the 6x6 board.

Solved within 20,000 nodes (the gate budget): the search 212, Player
greedy 106, Player random 9. The search already solves all 212 at 5,000
nodes. The drop-aware parts (qsearch at countdown 1, doomed material, the
king-lost score, the rescue bonus) do not change the count at any budget
from 1,500 to 4,000 nodes: with the drop at most 4 plies away, full-width
search reaches it anyway. So the suite checks that drop outcomes are
scored right. Whether the heuristics gain Elo needs an SPRT.

`--opt Name=Value` sets a UCI option first. Every M4 feature, alone and all
together, keeps 212/212 at 20,000 nodes; only RFP with the drop guard off
(`PruneGuardCD=0`) loses one.

## The search-feature campaign (M4)

`tools/campaign.py` runs one SPRT per feature, in a fixed order, each on top
of the features confirmed before it, with the same binary on both sides.
The instrument is fixed per campaign and stored in `campaigns/m4_search.json`
with the binary's bench signature and the SHA-256 of the binary, the openings
and the net. A resume with another one of these stops; `--accept-engine` allows
another binary with the same bench, for the same source built by another
compiler. A state file from before 22.12.2026 has no hashes and gets those of
the files that are there now, so for it only the bench is compared. `--plan` shows what runs next, `--report` prints the results as table
rows. After Ctrl-C the same command goes on from the last saved pair.

A test whose options are already the engine's defaults is skipped, because both
sides would be the same engine. If a game ends with an engine failure, an
illegal move or a missing node count, the campaign stops and records nothing
for that test. `tests/test_campaign.py` checks all of this.

`match.py`, `campaign.py` and `datagen.py` play copies of the engine and the net
made at the start, and a campaign also copies its openings. Every pair and every data shard starts the engine again, so
before 22.12.2026 a `make` during a run mixed two engines in one result.

`--campaign m8` is the second round (M8 options and the M4 rejects again).
It starts from the engine's defaults, puts the net on both sides and plays
with a node clock (`--clock 2+0.02 --nodes-time 1000`), at most 3,000 pairs
per test, state in `campaigns/m8_search.json`. The node clock keeps the
result free of the machine's load, but it does not see speed: a feature
that costs NPS looks free there.

The match runner sends `ucinewgame` before every game, so the same engine on
both sides plays the same game twice with colours swapped. `test_match.py`
checks that every pair then scores exactly 1. A test whose option changes
nothing therefore has all its pairs in the middle bucket.

## Frozen engines and timed runs

`tools/freeze.sh COMMIT NAME` builds a committed version into
`engines/NAME/trapdoor` and writes `engines/NAME/INFO` with the commit and
the bench signature. The source comes from `git archive`, so local edits do
not leak in. The script stops without writing anything when the bench fails
or differs from that commit's `tests/bench_signature.txt`. `engines/` is not
committed, because `make release` builds for this CPU, so the table below is
the committed record of the frozen builds.

| Name | Commit | Bench |
|---|---|---|
| m3 | 4d3b52d (M3 done) | 4,769,054 |
| m4 | 53f2243 (M4 done) | 89,757 |
| m5 | e506227 (M5 done) | 129,793 |
| m5b | 64051c9 (M5b done) | 129,793 |
| m6net | 479c4d8 (first engine that can load a net) | 129,793 |
| m6b | e6a6b5a (M6b done) | 129,793 |
| m6c | 2759fea (move list in stages) | 122,079 |
| v1.0 | 5c8bde4 (first release, starts with its net) | 78,928 |
| v1.1 | 87dda5d (promotion in place, net b2n, LMRDeep) | 58,667 |
| v1.2 | e7f757a (five search changes and the speed patches of the second audit) | 52,087 |
| v1.3 | f970201 (the browser pages, the same search as v1.2) | 52,087 |
| v1.3.1 | a614026 (the pages start with an ad blocker too) | 52,087 |
| v1.3.2 | 248990f (Simulate picks its random first moves from a real search) | 52,087 |
| v1.3.3 | 37ee6a3 (about 30 fixes in the browser pages) | 52,087 |
| v1.4 | 9e7b827 (compare moves, ten levels on the Play page) | 52,087 |
| v1.5 | 68b6515 (net r100rold, no null move after the drop) | 48,517 |

The engines before v1.0 start with the hand-written eval, v1.0 and later ones with
their built-in net. To compare only the search, give both sides the same net with
`--a-opt EvalFile=...` and `--b-opt EvalFile=...` (`--opt` in `tools/speed.py`). m3 to
m5b have no such option.

Speed changes are measured at a fixed time per move (`go movetime 100`),
with half the cores as workers (`--workers` defaults to all cores but one).
No clock runs in such a match, so the time management plays no part. For that
there is `--clock BASE+INC` in seconds, for example `--clock 5+0.05`: the runner
measures every move, and a side whose clock runs out loses. With
`--nodes-time N` the clock counts nodes instead, N per millisecond (engine option
`NodesTime`), so a match gives the same games on an idle and on a busy machine.
On the M5 Pro, M4 against M3 ran at 1.6 games/s with 9 workers:

    python3 tools/match.py engines/m4/trapdoor engines/m3/trapdoor \
        --openings openings/trapdoor_2-6_seed2_20k.epd --pairs 1000 \
        --go "go movetime 100" --workers $(($(sysctl -n hw.ncpu)/2))

On Linux, `nproc` replaces `sysctl -n hw.ncpu`.

For a long match, add `--state FILE`. Every pair is saved there, and the same
command continues after the last saved pair. Ctrl-C prints the result so far.
A file that belongs to other engines, options, openings or another time control
is refused; with a real clock the number of workers must match too.

`tools/speed.py ENGINE_A ENGINE_B` compares the speed of two engines on the
same fixed-depth searches. It alternates them on one core and counts nodes
per CPU second, and it says when the node counts differ. The same engine
against itself measures within 0.3 % on the idle M5 Pro (19.12.2026, depth
10 to 13). It takes about 45 s with the defaults.

The 11 bench positions spend nearly all their nodes on full boards before the
drop. `--fens tests/fixtures/speed_fens.txt --nodes 50000` searches 60 positions
from self-play games instead, 47 of them after the drop. A change that helps
the second part of the game shows only there. The two results are not
comparable with each other.
