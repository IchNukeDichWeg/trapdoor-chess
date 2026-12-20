# Plan after the v2 data (19.12.2026)

`data/v2` was generated until 20.12.2026 14:00 with net
`v1k200_f6b03b6ffed0` at 10,000 nodes per move. Times are estimates from rates
measured on the Apple M5 Pro: training 0.91M positions per second, matches at
50,000 nodes about 5 minutes per 1,000 pairs when the two sides are close.

## What was measured for this plan

150 shards each of v1 and v2. Shares are of all records.

| v2 records | Share | Search time lost? |
|---|---|---|
| used for training or validation | 60.6 % | |
| move is a capture or promotion | 16.1 % | yes |
| random opening move | 9.5 % | no, it is not searched |
| in check | 8.4 % | yes |
| mate within 10 plies | 5.3 % | yes |

So 67 % of the searched positions are used. Less is probably lost than that
says, because neighbouring positions of a game are much alike and most of them
stay. Three other problems looked bigger:

- Only 23 % of the used positions are before the drop. That is where the net
  is worst: its validation loss (x 1000) is 21-25 there and 5 after the drop.
- After the drop, 78 % of the games reach 1,000 cp for 6 plies in a row. Then
  another 20.0 % of all searched positions follow, and the result differs from
  the one expected in 0.05 % of the games.
- No search in the data starts with a countdown above 20, because the random
  opening uses those plies. The net's inputs for countdown 21-24 are still
  zero. Two plies into a game its static eval is 180 cp away from its own
  50,000-node search, the hand-written eval 37 cp (60 random openings). With
  the rows of countdown 19 and 20 copied up, side to move kept, it is 28 cp.
  A match of 1,500 pairs then showed no gain (-1.16 +/- 2.44 Elo), so this one
  costs accuracy of the shown score and no strength.

## Steps

| | Step | Time | Goes on when |
|---|---|---|---|
| 1 | Trainer: copy the last trained countdown rows up. Patch the current net the same way and play it against the old one | done 20.12.2026 | the early error is as low as above, and the match is not a loss |
| 2 | Check v2: replay a sample of games through the oracle, share per countdown, copies | done 20.12.2026 | no bad record |
| 3 | Pack v2 alone, and v1 and v2 together | done 20.12.2026 | |
| 4 | Train both with K 200, 20 epochs | done 20.12.2026 | |
| 5 | Both against the current net at equal nodes, 1,000 pairs each, then the better one against it with an SPRT | done 20.12.2026 | the SPRT accepts; else the current net stays |
| 6 | The winner against m5b at 100 ms per move, 1,000 pairs | done 20.12.2026 | the SPRT accepts: M6 gate |
| 7 | Data experiments on the same positions, one net each (below) | about 1-1.5 h each | |
| 8 | M6b, speed of the net | done 20.12.2026 | pinned NPS gain and a timed SPRT win |
| 9 | Generator changes (below), then v3 data | overnight | |
| 10 | Train on v3 and repeat 5 and 6. M6 ends when a round brings less than 20 Elo | | |
| 11 | Ship the net with the engine and make it the default, train the PGO build with it (+3.27 % in M6b), then M7 | | |

M6b comes before the v3 data because a faster net makes more games in the same
night. At the start of M6b the engine ran at about half the nodes per second
with a net, after it at about 70 %.

## The v2 data (20.12.2026)

19.2 hours on an Apple M5 Pro, 3,755 positions per second on average.

| | v1 | v2 | v1 and v2 |
|---|---|---|---|
| games | 1,429,000 | 3,073,800 | 4,502,800 |
| copied games | 292,712 (20.5 %) | 45,830 (1.5 %) | 338,801 (7.5 %) |
| records | 125,107,385 | 259,100,045 | 384,207,430 |
| training positions | 60,519,374 | 151,591,285 | 212,110,659 |
| validation positions | 1,234,682 | 3,082,944 | 4,317,626 |
| training positions before the drop | 23.2 % | 23.2 % | 23.2 % |

Check: 27,070 random games of v2 (2,282,722 records, 12 processes, 45
seconds) were replayed through the oracle, none with an error. All 15,369
shards have a whole number of records.

## More useful positions

Data experiments (step 7), no new games needed. Each one is trained against
the same control and judged by a match, because validation loss on changed
data cannot be compared.

1. Weight positions before the drop twice as much.
2. Keep captures and promotions, with the position at the end of the
   quiescence search in place of the one on the board. This would use up to
   16 % more of the records. Their neighbours are in the set already, so the
   gain may be small.

Generator changes (step 9), each behind its own option:

1. End a game when both sides see 1,000 cp for the same side 6 plies in a row
   after the drop, and play one game in five to the end so the net still learns
   to win won games. Saves about 16 % of the searches.
2. End a game at a mate score within 10 plies, where the position would be
   dropped anyway. This is mostly covered by the first one.
3. Search the random opening positions in one game in four and train them on
   their score only. This gives real data for countdown 19 and 20. At 21-24
   only 7,602, 400, 20 and 1 different positions exist, so the copied rows
   stay. Positions of the first plies repeat often and need a copy check per
   position. (The first
   idea was to spread the random moves over the first 24 plies. That would take
   the result away from most positions before the drop.)

1 and 3 are written since 20.12.2026: `--stop-decided` and `--score-openings`.

Positions in check stay out: the search never asks for a static eval there.
