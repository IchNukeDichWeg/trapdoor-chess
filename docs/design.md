# Design notes

## Board (M1)

`src/position.h` holds one position: bitboards per colour and piece type, a
mailbox, occupancy, the checkers of the side to move, the repetition key,
side, e.p. square, castling rights, countdown, halfmove clock, fullmove
number and the result.

Moves change a position by copy-make: `pos_make(parent, move, child)`
writes a new position and leaves the parent alone, so unmake is free. The
position is 216 bytes.

**Countdown.** The number of plies until the floor drops: 24 at the start,
1 before Black's 12th move, 0 after the drop. A FEN sets it from the
fullmove number, `(12 - fullmove) * 2 + (2 if White to move else 1)`, and 0
for fullmove 13 and later. After that it is the authority. The fullmove
number is kept only for FEN output.

**FEN input.** `pos_set_fen` refuses what no game can reach: anything but
exactly one king per side before the drop (at most one after it, where a
missing king is a decided game), the side not to move in check, fullmove
outside 1-9999, a halfmove clock outside 0-9999, pawns on rank 1 or 8, more
pieces than promotions can make, an e.p. square that does not follow a
double step, and malformed fields. The engine's invariants rest on this: the
move list without promotions in place stays below `BASE_MOVES` (256; the known maximum for a legal
position is 218) and the countdown stays within 0-24. The oracle accepts
some of these FENs; the engine does not have to agree with it on them.
Castling rights whose king or rook is not on its home square are dropped,
so the same board always has the same repetition key. A refused `position`
command, or one with an illegal move, leaves the previous game in place.
`perft` and `divide` take depths 0-64, and an input line longer than the
64 KiB buffer is refused whole.

**Board mask.** `pos_board_mask` is all 64 squares while the countdown is
above 0 and `INNER` (b2-g7) after the drop. Every target set in the move
generator is ANDed with it. The 6x6 board is convex, so a ray between two
inner squares never leaves it and the 8x8 magic tables need no change.

**The drop.** When `pos_make` takes the countdown from 1 to 0 it removes
every rim piece, clears castling and sets the result if a king fell (both
kings: draw). The repetition key loses the removed pieces and the castling
rights in the same step. Legality of the move that triggers the drop is judged before it, on
the 8x8 board (rule 8), because the generator runs on the parent position.

**Promotion.** The last rank depends on the phase: rank 8 / rank 1 before
the drop, rank 7 / rank 2 after it. A pawn standing on that rank when the
floor drops cannot move, because its targets are on the rim and the mask
removes them. It can promote where it stands, and the new piece then makes
the move of that turn (rules 10 and 15 to 18).

**Promotion in place.** The two parts are one move, so the sides still
alternate and the search, the repetition count and the training data need no
second kind of ply. `Move` has 32 bits: the usual 15, and from bit 16 the
file, piece and colour of the pawn that promotes first. The new piece makes
the move, so the from square is the pawn's. `gen_legal` gives all four pieces,
and the list stays below `MAX_MOVES` (512). The list of the search leaves out
rook and bishop: the queen does all they can, except avoid a stalemate. The
eval counts such a pawn as a
queen. If the opponent could promote and take the king on the next turn, the
search treats the position like a check: no static eval, no pruning, all moves
in the first quiescence ply.

**E.p.** The e.p. square is kept only when an e.p. capture is legal, judged
after any drop. This keeps the repetition key canonical, as chess.com and
FIDE count positions, and the generator never sees a dead square. A rim e.p.
square after the drop (12...a7-a5) is dropped with the pawn that fell.

**Keys.** `rkey` (repetition) covers pieces, side, castling and the
canonical e.p. square. The TT key is `rkey ^ Z_COUNT[countdown]`: the same
pieces at a different countdown are a different game. Zobrist numbers come
from splitmix64 with a fixed seed, so keys are the same on every run and
machine.

**Legal generation.** King moves are tested against attacks with the king
lifted off the board. With two checkers only king moves follow. Otherwise a
check mask (the checker and the squares between) and a pin mask (pinned
pieces move along the line to their king only) cut the targets. E.p. is
tested separately: the captured pawn is taken off a copy of the position and
the king is checked for attackers with both pawns moved, because two pawns
leave the board at once.
Castling needs the countdown above 0, the king on its home square, the rook
in its corner, empty squares between, and no attack on the king's start,
passing or landing square.

**Debug build.** `pos_verify` runs after every `pos_make` and compares the
incremental state with a recomputation (`assert`). The debug `perft` makes
every leaf instead of counting them in bulk, and the debug `state` command
makes every legal move, so the fuzz checks every child position too.

## Search (M3)

`src/search.c`: iterative deepening, PVS alpha-beta, quiescence, a TT
keyed with the countdown (16-byte entries; another position always replaces
the one in its slot, the same position only with an exact score or from the same or a greater depth; mate
scores stored relative to the node), mate-distance pruning, and move
ordering by TT move, MVV-LVA, killers, history and a rescue bonus.
M3 had no pruning and no reductions. M4 added them one toggle at a time, each with
its own SPRT (next section). "PROMPT" and its section numbers, here and in the
source, mean the project's private specification, which is not in this repository.

How the search handles the drop:

- A king that fell is terminal at that ply, checked before mate and
  stalemate, in the same order as the rules. Both kings falling is a draw.
- With `QsDropAll` quiescence searches every move, not just captures, when the
  next move triggers the drop (countdown 1). M3 did that; the option lost its
  match and is off.
- Before the drop, a quiet move from a rim square to an inner square gets an
  ordering bonus that grows as the countdown shrinks.
- Repetition uses the repetition key, which leaves out the countdown, as
  the rules do. A position seen once before in the line or the game counts
  as a draw only at the same countdown, which after the drop is always the
  case. Before the drop it takes two earlier occurrences, a real threefold,
  because the same position at countdown 6 and at countdown 2 are different
  games.
- Ties in the ordering score are broken by the move's squares as the mover
  sees them (Black's mirrored), so a position and its colour flip search
  the same tree. With pruning on, generation order broke the symmetry gate.

The moves come in stages since 20.12.2026: the TT move without a list, then
captures and promotions, then the quiet moves. Counted at depth 13, 49 % of
the nodes that reach the move loop cut before the first quiet move. A TT move
is taken as legal because the key holds the whole position; the debug build
asserts it. Where late-move or futility pruning is about to drop the quiet
moves, only the ones that give check are scored. The order is the one of the
full list, except that each stage reads the history tables when it starts.

Time: `movetime`, or with a clock `time / movestogo (22) + 0.75 * inc` as the
plan for the move and 4x that (at most half the clock less 50 ms) as the hard
limit, at which the search stops. Before the drop (countdown 1-10) the plan is
30 % larger, and before that (countdown 12 and more) 100 % larger. After each depth a new depth starts only if less than 60 % of the
plan, times a factor, is used up (with `movetime` the factor is 1). The factor grows when the best move took a
small part of the depth's nodes (1.75 - 1.15 x its part), when the best move
changed lately (1.3 - 0.07 per depth it stayed, at most 8), and when the score
fell over the last three depths (up to 1.6 for 80 cp). When the hard limit cuts
a depth, the best move found in it so far is played if it differs from the
last finished depth's (`PartialIter`, main thread only; no info line shows
that move, and the four promotions of a pawn share one node count). Each of these has its option
(`TimeNodes`, `TimeStable`, `TimeScore`, `TimeDrop`, `TimeEarly`, `TimeMoves`, `TimeHard`,
`TimeNext`, `PartialIter`).

## Search features (M4)

Every feature from PROMPT 5.2 has its own UCI option (`uci` lists them).
The defaults follow the campaign of 18.12.2026 (docs/results.md): on
unless REJECTED or NULL. CheckExt, Improving and ProbCut are off,
NullMinCD stays 5, PruneGuardCD is 1, and QsDropAll is off. With every
option off (`TunedEval` too), QsDropAll on and PruneGuardCD 2, the search was the
M3 core node for node up to m6b (`bench` 4,231,203). The staged move list made it
4,231,923. Starting values come from Pygin's
`csearch.c` and are not tuned here. The engine answers an option name it
does not know with `info string error unknown option`, and the match runner
stops on that, because a misspelt name would leave two identical engines
playing and the test would read as NULL.

| Option | What it does | Value |
|---|---|---|
| `Aspiration` | root window around the last score from depth 4, doubled on a fail | 25 cp |
| `CheckExt` | a move that gives check searches one ply deeper | |
| `NullMove` | null move at non-PV nodes with eval >= beta and a piece | R = 2 + depth / 6 |
| `NullMinCD` | no null move while the countdown is 1 to this minus 1 | 5 |
| `NullSix` | null move also after the drop; off = none on the 6x6 board (off since 26.12.2026) | |
| `NullVerify` | after the drop a null-move cut needs a second search of the node, in which the side has to move (off, acts only with `NullSix`, no match) | depth - 1 - R, at least 1 |
| `NullStrict` | after the drop null move runs only at expected cut nodes with the eval well above beta (off, acts only with `NullSix`, no match) | 100 - 5 x depth |
| `PawnPush` | after the drop a quiet pawn move to the rank before promotion is not skipped or reduced (NULL, off) | |
| `RFPSix` | RFP margin after the drop, in percent of the one before it (150 was NULL) | 100 |
| `LMPSix` | after the drop the counts of `LMP` times this many percent (200 was REJECTED) | 100 |
| `RFP` | reverse futility: return the eval when it beats beta by margin x depth | 80 cp, depth <= 6 |
| `Futility` | skip quiet moves at depth 1 when eval + margin <= alpha | 150 cp |
| `LMP` | at depth 1-3, stop trying quiets after 6 / 10 / 14 of them | |
| `LMR` | reduce late quiet moves by 0.75 + ln(depth) ln(move) / 1.70 | |
| `HistGravity` | history bounded at +-16384 with a malus for quiets that did not cut | |
| `LMRHist` | reduce one ply less (or more) by history / 4096; scaled for `HistGravity` | |
| `SEEPrune` | skip moves that lose material by SEE at depth <= 6 | 100 x depth, 50 x depth^2 for quiets |
| `QsSEE` | quiescence skips captures that lose material by SEE | |
| `Delta` | quiescence skips captures that cannot lift the score to alpha | 200 cp |
| `IIR` | one ply less when there is no TT move, from depth 4 | |
| `Improving` | eval above its value two plies ago: RFP prunes more and futility less; LMR reduces more when not | |
| `CaptHist` | capture history (piece, target, victim) in capture ordering | |
| `ContHist` | continuation history, one and two plies back, in quiet ordering | |
| `PawnHist` | quiet history by the pawns on the board (piece and target square), in quiet ordering (NULL in the second audit, off) | 1,024 rows |
| `ContHist4` | continuation history four plies back, in quiet ordering (off, no match) | |
| `LMRSum` | LMR follows the sum of all quiet histories in fractions of a ply, in place of `LMRHist` and `LMRStat` (off, no match) | 8,192 a ply, at most 2 |
| `CorrHist` | correction history on the pruning eval, bucketed by pawns and countdown | +-64 cp |
| `ProbCut` | a capture that beats beta + margin at depth - 4 cuts the node (no TT store, as Pygin) | 200 cp, depth >= 5 |
| `Singular` | extend the TT move when every other move fails below TT score - 2 x depth; multicut | depth >= 6 |
| `PruneGuardCD` | no RFP, futility, LMP, SEE pruning, ProbCut, delta or QsSEE while the countdown is 1 to this | 1 (started at 2) |
| `QsDropAll` | quiescence searches every move at countdown 1 (the M3 behaviour) | off since the campaign |

Round M9 adds these (`tools/campaign.py`, TESTS_M9, numbers in docs/results.md).
The ones marked (on) passed; `LMRCapt` and `ClockEval` were NULL. `CorrKing`,
`TTBucket` and `RepRoot` played in M10: `CorrKing` was NULL, `RepRoot` was rejected, and
`TTBucket` passed with a 1 MB hash but gained nothing with 64 MB, so it is off:

| Option | What it does |
|---|---|
| `ThreatHist` | quiet history split by whether the enemy attacks the from and the to square (on) |
| `DeadDraw` | king and minor piece against king scores 0 after the drop, and two knights get a leaf score of 0 (on) |
| `WrongBishop` | king, bishop and one or two pawns on the b- or g-file against a bare king on the promotion square or beside it scores 0 when the bishop cannot attack that square; not with a pawn already on the promotion rank (off, not measured) |
| `BadCaptLast` | captures that lose material by SEE come after the quiet moves (on) |
| `LMRCapt` | late captures are reduced too |
| `QsCorr` | the stand-pat score of quiescence uses the correction history (on) |
| `CorrKing` | a score that means a lost king does not teach the correction history |
| `ClockEval` | the eval shrinks as the 50-move clock runs |
| `MarginPct` | scales the margins of RFP, futility and delta, in percent; the values in the other tables are those at 100 (80) |
| `TTBucket` | four hash table slots per key, entries of older searches go first |
| `RepRoot` | a position from the game before the search counts as a draw only when it comes for the third time; one earlier occurrence is enough inside the search |

How they meet the drop:

- A null move takes a ply off the countdown too. It never runs at countdown
  1, where it would be the move that drops the floor, and by default not at
  1-4 either (`NullMinCD`, PROMPT 5.2). After the drop it is off too (`NullSix`),
  because a side can run out of useful moves there. A null move resets the halfmove
  clock, so no repetition reaches across it.
- Forward pruning trusts the static eval, which prices the drop only
  roughly. `PruneGuardCD` keeps it away from the last plies before the
  drop. With the guard at 0, RFP loses one of the 212 drop tactics even at
  20,000 nodes. The campaign started at 2 and confirmed 1 over it; with 1
  and every confirmed feature on, the tactics stay at 212.
- Singular starts at depth 6. Pygin uses 7, but the campaign's 50,000-node
  searches reach depth 7-8, so at 7 the test would almost never run.
- With `Improving`, futility uses the larger margin on an improving node,
  as Stockfish does. Pygin adds it on the node that is NOT improving, the
  opposite of its own comment; this engine follows the comment.
- Correction history buckets the pawns from the side to move's view, so a
  position and its colour flip share a bucket. A bucket that depends on
  colour would fail the symmetry gate with the feature on.

The campaign that measures them is `tools/campaign.py` (see
docs/testing.md and docs/results.md).

## Search round two (M8, 21.12.2026)

Eleven more options, measured by the M8 campaign
(`tools/campaign.py --campaign m8`, numbers in docs/results.md). `FutDepth`
passed alone. `QsTT`, `SingDouble` and `HistPrune` were NULL alone but passed
together, on the node clock and on a real clock, so all four are on by default.
`Razor` was rejected; the other six were NULL and stay off. The values are first guesses, not tuned.

| Option | What it does | Value |
|---|---|---|
| `QsTT` | quiescence reads the TT (cuts in null windows, orders by its move) and stores its result at depth 0, but only in a slot that holds no deeper entry (on) | |
| `TTEval` | a TT bound on the far side of the eval replaces it for the pruning decisions | |
| `NullR` | null-move reduction 3 + depth / 3 + (eval - beta) / 200, the last part at most 3 | |
| `LMRStat` | LMR adjusts by history plus both continuation tables, / 8192, at most 2 plies either way; replaces `LMRHist` | |
| `LMPDepth` | LMP up to depth 8, limit 4 + depth^2 above depth 3 | |
| `FutDepth` | futility up to depth 6, margin 150 + 100 per ply above 1 (on) | 100 cp per ply |
| `SingNeg` | a TT move that is not singular but beats beta is searched one ply less | |
| `SingDouble` | a TT move far below the singular beta gets two plies, at non-PV nodes in the first half of the line (on) | 20 cp |
| `Razor` | depth 1-2, eval + 250 x depth below alpha: quiescence decides, and a fail low returns | 250 cp |
| `HistPrune` | at depth 1-3, a quiet move without check whose continuation history is below -1500 x depth goes (on) | |
| `TTHist` | a TT cutoff by a quiet move gives that move a history bonus | |

The pruning ones stay out of the countdown guard (`PruneGuardCD`), as in M4.
Each passes the 212 drop tactics alone; all eleven together solve 211.

`ThreatHist` came after that round and is on since M9 (docs/results.md). It
splits the quiet history into four planes: is the square a move leaves attacked
by the other side, and is the square it goes to. The attack map is made once
per node, and only where the quiet history is read or written.

## Second audit (23.12.2026)

These options came from docs/hunt2.md and passed their matches (docs/results.md), so they are on:

| Option | What it does | Value |
|---|---|---|
| `FailLowMove` | a node that fails low stores no best move, so the hash table keeps the one it has | |
| `FutLMR` | a quiet move without check, from the fourth move on, is skipped when futility holds at the depth LMR would leave it | reduced depth <= 4 |
| `QsTTStand` | quiescence stands pat on the score of the hash table when its bound lies on the right side of the eval | |
| `DeltaVal` | delta pruning counts a victim at this many percent of its hand-written value, except on the rim before the drop | 150 |

## Threads (20.12.2026)

`Threads` (1 by default) sets how many threads search. The method is Lazy SMP:
every thread runs the whole iterative deepening on the same position, with its
own history tables, killers and net sums, and what one finds reaches the others
through the hash table. If all went through the same depths they would mostly
repeat each other's work, so the helpers leave out blocks of 1 to 4 depths in
turn. The main thread alone watches the clock. The node limit counts the nodes of
all threads, and each of them stops at it. When the main thread is done the
helpers stop, and the answer comes from the thread that finished the deepest
iteration. The main thread's answer
stays if it is a mate and the deeper one is worse.

The threads share two tables without a lock. A slot of the hash table is two
words, the entry and the key XORed with the entry. If two threads write at once
and the words do not belong together, the key does not match and the slot counts
as empty. Without the XOR the assert on illegal hash moves failed within 30 s at
18 threads and 1 MB. An entry of the net's score table is one word.

One thread gives the same search every time. Several threads do not, because it
depends on who writes first. `bench`, `symtest` and `datagen` therefore always
run with one.

## MultiPV (22.12.2026)

`setoption name MultiPV value N` (1 by default, at most 256) makes `go` report
the N best root moves, each with its score and its line, as
`info depth D multipv K ...`. It is meant for analysis. At every depth the root is
searched N times, and each time it leaves out the moves of the lines before it.
Only the first of these searches writes the root into the hash table. The lines
are sorted by score afterwards, because a later one can come out higher, and
`bestmove` is the first move of line 1.

Every line costs nodes, so with the same time the depth is lower. On a clock
the plan is the one for a single line, but one depth takes longer, so the search
can pass the plan, up to the hard limit. If the search is stopped inside a depth,
the lines that are missing come from an earlier depth and stand at the end, and
their `depth` says so. They are sorted among themselves only. A search stopped
inside depth 1 has fewer lines. With 1 the search and its output are the same as
without the option. `bench`, `symtest` and `datagen` always search one line.

## Win, draw and loss (22.12.2026)

With `UCI_ShowWDL` on, every `info` line has the chances of the side to move in
permille after the score, for example `score cp 158 wdl 542 409 49`. It is off by
default and changes no search. A win is 1 / (1 + exp((a - score) / b)), a loss the
same for the negated score, and a draw the rest, so `a` is the score that wins every
second game. The same score means more after the drop than before it, so `a` and `b` follow
the countdown before the drop and the number of pieces after it. `tools/wdl.py`
fits them on games of the engine against itself (docs/results.md). They belong to the
net in use: after a new net the fit has to run again. The hand-written eval has
another scale, so its numbers are only a rough guide.

## Evaluation (M3, weights in one table since M5)

`src/eval.c`, side to move's view. Every weight sits in one struct,
`EvalWeights`, and the hand-set values are in `src/eval_weights.h`:

| Weight | Count | What |
|---|---|---|
| `psq` | 3 x 6 x 32 | material plus square, per piece, files mirrored. Before the drop it is tapered by the countdown between its first two tables; the third is the 6x6 board |
| `lost` | 2 x 5 | a piece that cannot leave the rim in time, per type, tapered the same way |
| `slack` | 3 | a rim king that can still escape, with 0 / 1 / 2 spare moves |
| `passed` | 6 | passed pawns after the drop, by steps to the last rank |
| `tempo` | 3 | the side to move, 0 by hand |

The hand values are the first guesses of M3: material plus a centre bonus
(d4-e5 is the centre of both boards), and about zero for a pawn left on
its last inner rank by the drop, which the eval now replaces by a queen.

Before the drop comes the doomed-material term from PROMPT 5.3. Each side
has `ceil(countdown / 2)` moves left if it is to move, else
`floor(countdown / 2)`. A rim piece costs 1 move to rescue if it can step
onto a free inner square now, else 2; for the king that square must also
not be attacked. A pawn on file a or h escapes only by capturing inward.
Moves go to the king first, then to the most valuable types, and within a
type to the cheapest rescues. Whatever cannot be saved counts as lost. A
king that cannot escape in time scores +-15000, or 0 if both kings are
doomed. A rim king that can still escape pays the slack penalty, because
with no spare move one check costs the game.

The score is linear in the weights. `eval_trace` runs the same code and also
writes the coefficient of every weight, which is what the tuner fits.
Moving the weights into the table changed no score: 127,121 positions from
the timed M4 match give the same eval as the M4 binary, and the bench
stays 89,757.

Left out on purpose: mobility and king safety after the drop, which PROMPT
5.3 also lists. The net of M6 replaces this eval, so M5 tunes the terms it
has.

Both king terms came from games lost to the gate opponents, and each was
measured against the version before it at `go nodes 5000` over 1,000 pairs:
the slack penalty +61.61 +/- 12.57 Elo, the attacked-square rule
+47.01 +/- 12.71 (docs/results.md).

The colour-symmetry gate found an early version of this term that spent
the moves in square order within a type. A mirrored board could then save a
different number of pieces (72 of 188,492 positions disagreed).

## Training data and the tuner (M5)

`datagen PATH GAMES SEED NODES [decided] [openings] [balanced] [forced]` plays self-play games
into one file: 6-10
random moves from the start position, then a search of NODES nodes per
move. The rules end the game. The one extra is the referee's draw for bare
kings, or king and one minor piece against a bare king, after the drop.
`src/data.h` has the format: a 16-byte header and 40 bytes per position,
with the position, the countdown, the move, the search score and depth, and
the game result. Opening moves are stored with depth 0, so every game can be
replayed from its records. NNUE training (M6) will read the same files.

`tools/datagen.py` runs it on all cores but one, in shards of 200 games with
a seed per shard, so the data does not depend on the number of workers.
`--until HH:MM` stops it at a local time, and it also stops when less than
8 GB of disk are free. That and Ctrl-C lose only the shards in progress, and
the same command goes on. `meta.json` in the data directory holds the bench
signature, the nodes, the seed and the hash of the net, and a run that does
not match it stops.

`--net FILE` makes the engines play with a net. The script copies the file
to `net.nnue` in the data directory and loads the copy, so the data keeps the
net that made it. Measured on 19.12.2026 with 17 workers on an Apple M5 Pro,
3,400 games per row, engine 479c4d8 and net `v1k200_f6b03b6ffed0`:

| Eval | Nodes per move | Positions per second | Median depth | Positions left after packing |
|---|---|---|---|---|
| net | 20,000 | 2,080 | 10 | 61 % |
| net | 10,000 | 3,320 | 9 | 60 % |
| hand-written | 20,000 | 5,330 | 11 | 61 % |

The rates are low, because in such a short run some workers finish early.
With all workers busy to the end, 10,000 nodes with the net gave 4,060
positions per second over 70 seconds. No game was a copy of another one.

Four options are off by default. The first three leave the rest of a game as it is:

- `--stop-decided` (`decided` in the engine) ends a game when both sides have
  seen 1,000 cp or more for the same side over 6 plies in a row after the
  drop. In `data/v2` 78 % of the games get there, 20 % of the searches come
  after it, and the result was another one in 0.05 % of them. One game in five
  still goes to its end, so the data keeps showing how to win a won game.
- `--score-openings` (`openings`) also searches the random opening positions
  in one game in four. The move played stays random. Without it no search
  starts with a countdown above 18; with it there is data for 19 and 20, and a
  few thousand different positions above that. These positions train on their score only:
  random moves follow them, so the result says little about them.
- `--balanced` (`balanced`) drops three of four games whose first search sees more
  than 300 cp for one side. In `data/v2` that was 36 % of 12,200 games, and the better
  side scored 97.8 % in them, so they say little about the phase before the
  drop, where the net is weakest. Every fourth stays, because the net must
  know big advantages too.
- `--skip-forced` (`forced`) plays the only legal move out of a check without a search:
  1.2 % of the searches of `data/v2`. Training leaves positions in check out, so no
  sample is lost. The skipped search no longer fills the hash table, so the moves
  after it can differ.

Nobody has trained a net on data from the last two yet (22.12.2026).

`tools/texel.c` (`make texel`) fits the weights to the game results with
Newton's method. The eval is linear in its weights, so the logistic loss has
one minimum and 3-4 steps reach it. Pygin's tuner needs coordinate descent
for the same job. A Gaussian prior around the hand values keeps weights the
data says little about where they were (`--sigma`, 50 cp). The win-rate
scale is fitted on the hand weights first and then held, because the search
margins are in centipawns. One game in ten is held out, always whole games,
and two games with the same random opening (the same game) land on the same
side.

The fit on 120,000 games (6.2M usable positions) is `EVAL_WEIGHTS_TUNED` in
`src/eval_weights.h`. The UCI option `TunedEval` switches between the two
tables. It is on since the SPRT against the hand weights on 19.12.2026, and
a fixed run of 1,000 pairs at 50,000 nodes per move gave +128.95 +/- 12.25
Elo (docs/results.md). The tuner still starts from the hand weights.

The first NNUE data set has 1,429,000 games at 20,000 nodes per move, and
292,712 of them (20.5 %) are exact copies of other games, because two random
openings that reach the same position, also with the moves in another order,
continue as the same game. Training must drop the copies. That set was made
with 4-8 random moves, as PROMPT.md asks; the generator has used 6-10 since.

| Random moves | Games | Copies |
|---|---|---|
| 4 | 285,679 | 76.6 % |
| 5 | 286,012 | 22.3 % |
| 6 | 286,610 | 3.0 % |
| 7 | 285,108 | 0.4 % |
| 8 | 285,591 | 0.1 % |

The tuner tells copies by their opening moves only, so some reordered ones
sat on both sides of its held-out split. Its held-out loss is therefore a
little too good; the gate was the match, which this does not touch.

## The net (M6)

`src/nnue.h` has the shape and the index functions, `src/nnue.c` the loader
and the arithmetic. The net in use is built into the engine: the Makefile names
the file (`NET`), `src/net.S` puts its bytes into the binary, and `main` loads
them at the start through the same checks as a file. That takes a few milliseconds
and adds 4.4 MB. The option `EvalFile` has three kinds of values: `<builtin>`, the
default since 22.12.2026, the path of another net, and `<empty>`, the hand-written
eval. After a file that does not load it is the hand-written eval too, with an error
line. A net scores everything, quiescence
included, with one exception: at countdown 1-3 a king that cannot leave the
rim in time still scores +-15000 from the hand-written rule. At countdown 1
that is a fact. At 2 and 3 the doomed side can often still take the other king down
with it, a draw, when that one stands on the rim too: 106 of 134 such positions
from `data/v2` were not lost, against 2 of 39 with the other king inside. A search that reaches the drop sees the truth.

```
(11 king buckets x 768 -> H) x 2 -> 16 -> 32 -> 1, the last three layers 8 times
```

**Inputs.** Each colour sees the board from its own side, mirrored so that
its king is on files a-d. A feature is king bucket, own or enemy, piece type
and square. The countdown is 25 more inputs, one of them on. It changes on
every move, so its row is added when the net is asked and is not part of the
sums that are kept.

**King buckets.** Four before the drop and seven after it, cut where the
kings in `data/v1` stood. Before the drop 70 % are on d1/e1 and 28 % on rank
2. After it half are on c2-f2 or c3-f3. Separate buckets on the two sides of
the drop also give every piece a second set of weights for the small board.

**Last layers.** One copy for countdown 24-17, 16-9, 8-5 and 4-1, and after
the drop one each for more than 15, 11-15, 7-10 and at most 6 pieces.

**Kept sums.** The first layer is a sum of one row per piece. The engine
keeps the sums of the last position evaluated at every ply, with the board
they belong to. An evaluation compares its board with the one a ply up, which
is usually the parent, and with the last one at its own ply, and adds or
subtracts the pieces that differ from the closer one. If the king has changed
its bucket, or both boards are more than 6 squares away, it starts from a
second store with one sum per colour, king bucket and mirroring. The search
only passes the ply, and the drop needs no special case. A wrong starting
point costs time, never the score.

**Kept scores.** A table of 2^18 entries (2 MB) holds finished scores by
position and countdown. With `v12k200_df2c80e038b1` it answers 18 % of the
evaluations in the searches of `tools/speed.py`. The search prefetches the
entry as soon as a move is made. The 18 % is from before `QsTT`; since then the
audit of 22.12.2026 counted 17 % there and 33 to 40 % on 60 game positions. Storing the
eval in the hash table too, or making this table larger, does not pay
(docs/results.md, 21.12.2026).

**Integers.** First-layer weights are 16 bits at 255 per 1.0, its output is
clamped, squared and scaled to 0-127, the next weights are 8 bits at 64, and
the two small layers use 16 bits at 512, where precision is nearly free.
NEON, AVX2 and plain C give the same score. The loader refuses a file with
another shape, a wrong size or hash, or weights whose sum could leave 16
bits.

**Training.** `tools/train.py`, with the positions prepared by
`tools/nnuedata.c`, which uses the engine's own index functions. It drops
copied games, the opening moves, positions in check, positions whose move is
a capture or promotion, mates within 10 plies, and doomed kings. 125.1M
positions of `data/v1` leave 60.5M to train on and 1.2M to validate, split by
whole games. Games from the same start position stay on one side. A scored
opening position is used once, since many games share the first plies.

A countdown with fewer than 10,000 training positions (or 1 in 6,000 of them,
if that is fewer) gets no row of its own: the trainer copies the row two
plies later, which has the same side to move. For `data/v1` these are 21-24
(`docs/plan_m6.md` has the error they caused).

The loss compares win rates.
The target mixes the search score and the game result, 75 % score when the
search saw past the drop and 50 % when it could not (PROMPT 6.2). These
shares and the width of the sigmoid are starting values, not measured ones.
`--calibrate` fits one width per phase to the game results: in `data/v2` a score
of 200 before the drop wins about as often as 500 with four pieces.

The trainer rounds the weights as the file will. Without that, the 8-bit
layer moved scores by 11 cp on average in a first test; with it the
engine and the float model differ by 1.2 cp. `train.py` repeats this check
on 20,000 positions for every net it writes and fails above 4 cp.

**No teacher.** Fairy-Stockfish cannot label positions for us. None of the
rule options in its `variants.ini` (read 19.12.2026) removes squares after a
fixed move: walls appear only when a move places them or a capture leaves
one. The labels are our own searches.

## Protocol

UCI plus test commands: `perft N`, `divide N`, `moves`, `push MOVE` (play
one move on the current game), `state` (one line for the fuzz driver),
`d` (board, FEN, keys), `eval`, `symtest GAMES SEED`, `datagen`, `bench`
and `perftbench`. `UCI_Variant` accepts only `trapdoor`. Options: `Hash` (MB),
`Threads`, `MultiPV`, `Player`, `RandomSeed` and `EvalFile` (`<builtin>`, the path of a net or `<empty>`). `go` takes `depth`, `nodes`, `movetime` and
`wtime`/`btime`/`winc`/`binc`/`movestogo`. With `infinite` it searches
until `stop`. While the main thread searches, a second thread reads the
input: `stop` and `quit` act at once, `isready` is answered once the commands
before it are done (a running `go` does not count), every other command waits
for the end of the search. The last line before `bestmove` is `info nodes N time T`, the total
of the search, also of a depth that was cut short.

`Player` is `search` by default. `random` plays a random legal move and
`greedy` plays the move with the best material one ply ahead. Both choose
from the TT key, the game length and `RandomSeed`, so the same seed and game
always give the same move. They are the M3 gate opponents and the match
runner's test players.

`bench` searches twelve positions (before and after the drop) to depth 7 and
prints the node count, the bench signature. `perftbench` is the M1 perft
bench, still pinned, because there the debug build makes and checks every
leaf.
