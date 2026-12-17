# Trap Door Chess: the rules (the specification)

The official text is one sentence: standard chess, except that after
Black's 12th move the outer ring of squares drops out of the board, taking
every piece on it, and a king that falls loses. In chess.com's analysis
board the variant's rule string is `prm/p8$qrbn snk/12`: normal promotion
plus the "Shrinking Board" rule with parameter 12. No other rule is on, and
stalemate is a draw.

Every row below was played on chess.com's own Trap Door analysis board on
17.12.2026, and every row is a test in the oracle's test suite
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
| 10 | A pawn already on rank 7 when the floor drops | Stays a pawn and can never move again | 12.c7 Ke6 13.Kd3 |
| 11 | Double step after the drop | Still allowed from rank 2 / rank 7 | 13.d2-d4 legal |
| 12 | En passant across the drop | Allowed | 12...d7-d5 13.exd6 |
| 13 | Castling | Normal before the drop, impossible after it | 4.O-O legal |
| 14 | Threefold repetition before the drop | A draw. The countdown is not part of the position, and the start position counts | Nf3 Nf6 Ng1 Ng8 twice: draw after 4...Ng8 |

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
  and a pawn frozen on the last rank is a dead blocker.
- Repetition before the drop is a legal draw, so the side losing the race
  will try to repeat or give perpetual check until the clock runs out.

## State the engine must carry

- `countdown` = plies until the drop: 24 at the start, 1 before Black's 12th
  move, 0 after. The FEN fullmove number determines it; no FEN extension.
- Two keys. The repetition key (pieces, side, castling, e.p. only if an
  e.p. capture is legal) has no countdown, because chess.com ignores it. The
  TT key adds the countdown, because a rook on a4 at countdown 9 is safe and
  at countdown 1 it is lost.
