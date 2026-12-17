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
move list stays far below `MAX_MOVES` (512; the known maximum for a legal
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
kings: draw). The repetition key is then recomputed from scratch, once per
line. Legality of the move that triggers the drop is judged before it, on
the 8x8 board (rule 8), because the generator runs on the parent position.

**Promotion.** The last rank depends on the phase: rank 8 / rank 1 before
the drop, rank 7 / rank 2 after it. A pawn standing on that rank when the
floor drops has nowhere to go, because its targets are on the rim and the
mask removes them. It is frozen without any special case.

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

## Protocol

UCI plus test commands: `perft N`, `divide N`, `moves`, `push MOVE` (play
one move on the current game), `state` (one line for the fuzz driver),
`d` (board, FEN, keys) and `bench`. `UCI_Variant` accepts only `trapdoor`.
Until the search lands in M3, `go` answers with a random legal move, chosen
from the TT key, the game length and the `RandomSeed` option, so the same
seed and game always give the same move. It exists only so the match runner
has engines to play.

`bench` is a perft over nine positions on both sides of the drop until the
search exists. Its node count is the bench signature.
