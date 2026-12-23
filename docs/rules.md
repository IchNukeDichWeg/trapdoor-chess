# Trap Door Chess: the rules (the specification)

The official text is one sentence: standard chess, except that after
Black's 12th move the outer ring of squares drops out of the board, taking
every piece on it, and a king that falls loses. In chess.com's analysis
board the variant's rule string is `prm/p8$qrbn snk/12`: normal promotion
plus the "Shrinking Board" rule with parameter 12. No other rule is on, and
stalemate is a draw.

Every row below was played on chess.com's own Trap Door analysis board, rows
1 to 14 on 17.12.2026 and rows 10 and 15 to 18 on 23.12.2026, and every row is a test in the oracle's test suite
(`oracle/test_trapdoor.py`).

| # | Question | Answer | Test position / moves |
|---|----------|--------|-----------------------|
| 1 | When does the floor drop? | Right after Black's move number 12, tied to the fullmove number (a FEN at `b ... 0 12` drops after one ply) | `8/6k1/8/8/8/8/8/K7 b - - 0 12`, 12...Kf6 |
| 2 | Which squares? | The 28 rim squares (files a/h, ranks 1/8). The board left is b2-g7, 6x6 | |
| 3 | Both kings fall | Draw, "Kings exploded" | 12 pawn moves each, kings on e1/e8 |
| 4 | One king falls | That side loses, "King exploded", even if it was its own move | 12.Ke2 d5 gives 1-0 |
| 5 | Black mates on move 12 with its own king on the rim | Black loses. The king loss is decided before the mate | `r1r4k/8/8/8/8/3q4/1K6/8 b - - 0 12`, 12...Qc2 gives 1-0 |
| 6 | Is mate judged on 8x8 or 6x6? | 6x6. An 8x8 mate whose guard falls is only check | `r1r5/6k1/8/8/8/3q4/1K6/8 b - - 0 12`, 12...Qc2+ 13.Kxc2 |
| 7 | Stalemate created by the drop | Draw | `8/6k1/8/8/2q5/8/1K6/8 b - - 0 12`, 12...Qd3 |
| 8 | May Black's 12th move ignore a check from a rim piece that will fall? | No. Legality is normal 8x8 chess | `8/8/R2k4/8/8/8/3K4/8 b - - 0 12`: 12...Ke6 illegal, 12...Kc5 legal |
| 9 | Promotion after the drop | On the new last rank (rank 7 for White, rank 2 for Black), mandatory, to Q/R/B/N | c6-c7 illegal, c6-c7=Q legal |
| 10 | A pawn already on the new last rank when the floor drops | It cannot move, but it can promote on its own square, on its owner's turn, and the new piece then makes the move of that turn. No other piece can: after 13.c7=Q the king, the knight and the second pawn have no moves. It may wait for a later turn | `8/2P1P3/3k4/8/3R4/1K1N4/6P1/8 b - - 0 12`, 12...Ke6 13.c7=Q Qc3 |
| 11 | Double step after the drop | Still allowed from rank 2 / rank 7 | 13.d2-d4 legal |
| 12 | En passant across the drop | Allowed | 12...d7-d5 13.exd6 |
| 13 | Castling | Normal before the drop, impossible after it | 4.O-O legal |
| 14 | Threefold repetition before the drop | A draw. The countdown is not part of the position, and the start position counts | Nf3 Nf6 Ng1 Ng8 twice: draw after 4...Ng8 |
| 15 | How many pawns can promote in place in one turn? | One | c7 and e7: after c7=Q the queen must move |
| 16 | The new piece attacks the enemy king | It may take the king at once, and that wins ("King captured"). The owner's own king may not be left in check by it | 13...b2=Q, Qxe2 |
| 17 | Promotion in place while in check | Allowed, if the new piece itself ends the check. Otherwise the promotion is not offered | `8/2P5/5k2/6r1/8/8/3K4/8 b - - 0 12`, 12...Rg2+: only king moves |
| 18 | Mate and stalemate | Judged with such a promotion: a check that the new piece can answer is not mate, and a side whose new piece can move is not stalemated | `8/2P5/8/8/1k6/8/1K4r1/8 w - - 0 14`: c7=Q, then Qc2 |

Until 23.12.2026 row 10 said that such a pawn stays frozen for good. That was
wrong: the first test did not offer the promotion a move of its own. A game won
by 13...b2=Q and Qxe2 showed it. Engine version 1.0 has the old rule. From 03:20 to
the afternoon of that day this file let any piece move after the promotion, which was
wrong too: no test had tried another piece.

A promotion in place and the move of the new piece are one move here and in the
engine's UCI: `b2b2qb2e2`. It sets the halfmove clock to 0 before the move.

Not verified (the analysis board does not decide them): insufficient
material (score it as a draw), whether the drop resets the 50-move clock
(leave it unchanged; it is at most 24 at the drop), and whether a post-drop
position can repeat a pre-drop one (close to impossible in a real game).

The old "Trapdoor Chess" on chessvariants.org is a different game.

## What the rules imply for play (reasoning, not measured)

- The first 24 plies are a race: every piece on the rim at the drop is lost.
  Capturing a rim piece the opponent would lose anyway wastes a tempo.
- Minimum moves to leave the rim, ignoring blockers: king, knights, bishops
  and the queen 1; rooks in the corners 2 (every square on their lines is
  rim); a- and h-pawns only by capturing toward the centre. Pawns on b-g
  start safe.
- Castling is pointless: the castled king still sits on the rim.
- After the drop it is chess on 6x6: promotion is two or three steps away,
  and a pawn left on that rank by the drop already moves like a queen.
- Repetition before the drop is a legal draw, so the side losing the race
  will try to repeat or give perpetual check until the clock runs out.

## State the engine must carry

- `countdown` = plies until the drop: 24 at the start, 1 before Black's 12th
  move, 0 after. The FEN fullmove number determines it; no FEN extension.
- Two keys. The repetition key (pieces, side, castling, e.p. only if an
  e.p. capture is legal) has no countdown, because chess.com ignores it. The
  TT key adds the countdown, because a rook on a4 at countdown 9 is safe and
  at countdown 1 it is lost.
