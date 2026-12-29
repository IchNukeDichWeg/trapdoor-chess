# Plan for the next net (27.12.2026)

The current net is `r100rold_ce36e5e5f8f8`, the result of this plan. It started when `b2n_f7bba62ca0b1`
was the current net. The rounds of data and training so far:

| Net | Against | Elo |
|---|---|---|
| `v12k200` | the first net | +79.17 +/- 8.35 |
| `b1ft` | `v12k200` | +38.72 +/- 7.31 |
| `b2n` | `b1ft` | +12.86 +/- 6.48 |
| `b3ft` | `b2n` | +2.78 +/- 6.43 |
| `b3n` | `b2n` | -4.17 +/- 6.22 |

The first row was played at 50,000 nodes, the others at 5+0.05 on a real clock (docs/results.md).
Each round repeated the same recipe: two hours of self-play, the same target, the same size of
net. More of the same data is not expected to help.

## What is known about the cause

- The net is trained only on positions of games between two good players. Inside the search it
  also sees positions after bad moves, and there its error is 2.2 times as large. The
  hand-written eval is 1.3 times worse there, so part of the gap looks like missing training data
  (N-104 in docs/hunt2.md).
- A quarter to a half of the training target is the result of the game, which is one noisy number for all
  positions of a game. Against 200,000-node searches the error of today's target is 11.74, and 5.96
  for a target of later scores with 5 % result (N-103).
- The size of the net was never tested. A larger one has to start from zero and needs more good
  positions than one round has (N-118).

The net is not the reason why Trapfish wins more of the slightly better positions. On 27.12.2026
both nets were compared without search, on 600 positions after the drop from the match games and on
600 more after two or three random moves from them. The judge was the mean of a 200,000-node search
by v1.4 and one by Trapfish. Squared error of the win rate x 1000, each net with its best scale:

| Positions | `b2n` | Trapfish's net | Difference |
|---|---|---|---|
| from games | 13.5 | 14.7 | -1.2 +/- 1.3 |
| after random moves | 94.4 | 100.2 | -5.8 +/- 4.8 |

A better net should still gain Elo, but it will not close that gap alone.

## Steps

Times are estimates for an Apple M5 Pro without other load, from the rates in docs/hunt2.md.

| | Step | Time | Goes on when |
|---|---|---|---|
| 1 | Done on 27.12.2026: `compare --results` (N-101), `pack --td` (N-103), `tools/relabel.py tree` (N-104) | no computing | the tests pass |
| 2 | Failed on 27.12.2026. Cleaner target: round 3 again from `b2n`, one net with later scores, one with only a smaller share of the result | 20 min | a net is at least 0.25 better than `b3n` with `--results` |
| 3 | Failed narrowly on 27.12.2026, one of two limits. Positions from the search: 5.7M labels, one net | 45 min | the error on such positions is at least 1.0 lower than that of `b3n`, and the one on game positions is not higher |
| 4 | Passed on 27.12.2026 with `b3t`. A match of the best net against `b2n`, node clock, 10,000 pairs without an early stop | 48 min | the Elo is above 0 |
| 5 | Passed on 27.12.2026, on the node clock and on the real clock. The full round with what worked: 57M labels from the search beside round 3, no new games | 5.2 h for the labels | a match passes, then one on a real clock |
| 6 | Closed on 27.12.2026 before a match: the test from zero passed, the one from the current net failed. A larger net (H 512 before the drop, N-107), from zero on all good data | 25 min for the kill test | its loss is at least 1 % lower |

The commands, with round 3 and the state of `b2n` unpacked first:

```bash
make nnuedata relabel
tar -xf data/box_2312/data/b3.tar.zst -C data
tar -xzf data/box_2312/final_2312.tgz --strip-components 1 trapdoor-chess/runs/b2n/last.pt
```

Step 2. `b3lo` has the smaller share of the result alone, `b3td` the later scores too:

```bash
python3 tools/train.py pack data/b3 data/b3.pack
python3 tools/train.py pack data/b3 data/b3td.pack --td 0.7
python3 tools/train.py run data/b3.pack --name b3lo --factor --init runs/b2n/last.pt --lr 2e-4 --epochs 6 --reach 0.95 --far 0.95
python3 tools/train.py run data/b3td.pack --name b3td --factor --init runs/b2n/last.pt --lr 2e-4 --epochs 6 --reach 0.95 --far 0.95
python3 tools/train.py compare data/b3.pack --results data/box_2312/b3n_bd500d2f4a54.nnue nets/b3lo_HASH.nnue nets/b3td_HASH.nnue
```

Step 3, with the training target of `b3n`, so that only the positions differ:

```bash
python3 tools/relabel.py tree data/b3 data/t3
python3 tools/train.py pack data/t3 data/t3.pack
python3 tools/train.py pack data/b3 data/t3 data/b3t.pack
python3 tools/train.py run data/b3t.pack --name b3t --factor --init runs/b2n/last.pt --lr 2e-4 --epochs 6
python3 tools/train.py compare data/t3.pack data/box_2312/b3n_bd500d2f4a54.nnue nets/b3t_HASH.nnue
python3 tools/train.py compare data/b3.pack --results data/box_2312/b3n_bd500d2f4a54.nnue nets/b3t_HASH.nnue
```

About 1 in 50 of the searched positions comes from a validation game of round 3. They carry scores of
searches and no results, so `--results` stays fair enough for this test.

## Results of steps 2 and 3 (27.12.2026)

Distance from the results of 1,377,475 held-out positions of round 3 x 1000, each net with its best scale
per group (`--results`), and the validation loss x 1000 on 61,468 held-out positions from the search. Lower
is better, the margins are 95 %. The loss was printed without a margin:

| Net | Trained with | Game results | Against `b3n` | Search positions |
|---|---|---|---|---|
| `b3n_bd500d2f4a54` | the control | 42.802 | | 18.676 |
| `b2n_f7bba62ca0b1` | the current net at that time | 43.055 | +0.253 +/- 0.077 | 18.734 |
| `b3ft_97f302bccfd3` | rounds 2 and 3 | 42.698 | -0.104 +/- 0.039 | |
| `b3lo_2a76e214daf1` | 5 % result | 43.424 | +0.623 +/- 0.062 | |
| `b3td_6444165f8115` | 5 % result, later scores | 43.318 | +0.517 +/- 0.060 | |
| `b3t_574529038da0` | round 3 and search positions | 42.843 | +0.041 +/- 0.016 | 17.582 |

Step 2 failed. Both nets had to be 0.25 better than `b3n` and are more than 0.5 worse. The later scores
gained 0.106 over the smaller share alone. The measure is the game result itself, so it may favour a net
that was trained on more of it.

Step 3 passed its first limit and missed the second. On positions from the search `b3t` is 1.094 lower
than `b3n`, and 1.0 was needed. On game positions it is 0.041 higher, and it should not have been higher at
all. 5,695,229 labels were read and 3,074,499 were left for training, 4 % of the data. `b3t` is better
than `b2n` in both columns, but so was `b3n`, and it gained no Elo. The match of `b3t` is in the next section.

## Results of steps 4 and 5 (27.12.2026)

`b3t` missed a limit of step 3, but losses on held-out positions are only a stand-in for Elo, so it got its
match anyway. It won, and the night went into step 5: 57,083,458 labels from the search, of which
30,084,936 were left for training. Together with round 3 that is 99,965,390 positions. Three nets were
trained from `b2n` on the same data, with `--factor --lr 2e-4 --epochs 6`. Only the share of the game
result in the target differs. Positions from the search have no result and always train on the score.
The labels need `--every 60` where step 3 used the default of 600, so ten times as many positions are
searched:

```bash
python3 tools/relabel.py tree data/b3 data/t4 --every 60
python3 tools/train.py pack data/b3 data/t4 data/b4.pack
python3 tools/train.py run data/b4.pack --name r100r0 --factor --init runs/b2n/last.pt --lr 2e-4 --epochs 6 --reach 1 --far 1
python3 tools/train.py run data/b4.pack --name r100r15 --factor --init runs/b2n/last.pt --lr 2e-4 --epochs 6 --reach 0.85 --far 0.85
python3 tools/train.py run data/b4.pack --name r100rold --factor --init runs/b2n/last.pt --lr 2e-4 --epochs 6
```

Each net played `b2n` in 10,000 pairs of fixed size. The rule was set before the run: a net passes when
its Elo minus the margin is above 0, and the best one goes on to a real clock. The settings of
the matches are in docs/results.md.

| Net | Positions | Share of the result | Elo against `b2n` |
|---|---|---|---|
| `b3t_574529038da0` | 73.0M | 25 %, or 50 % when the search did not see past the drop | +5.19 +/- 2.30 |
| `r100r0_d7a6eb9c3769` | 100.0M | 0 % | +8.84 +/- 2.33 |
| `r100r15_e9c8e1b50db9` | 100.0M | 15 % | +9.57 +/- 2.32 |
| `r100rold_ce36e5e5f8f8` | 100.0M | as `b3t` | +11.68 +/- 2.33 |

All of them pass, and `r100rold` goes on to a real clock. The three shares are too close to call: the
best and the worst are 2.84 apart, with a margin of about 3.3. The best of three is also likely to be a
bit lucky. Against `b3t`, with the same target, ten times as many positions from the search gave about
+6.5 +/- 3.3.

On a real clock (5+0.05, 2,500 pairs) `r100rold` won against `b2n` by +7.71 +/- 3.77 Elo, so it is the
built-in net now.

The win, draw and loss model was fitted again for the new net the same day (`tools/wdl.py`, docs/results.md).

## Kill test of step 6, a wider net before the drop (27.12.2026)

Two nets from zero on the 22,335,661 positions of `data/b4.pack` before the drop, 5.6 and 10.5 minutes:

```bash
python3 tools/train.py run data/b4.pack --name p256 --phase before --factor --hidden 256 --epochs 12
python3 tools/train.py run data/b4.pack --name p512 --phase before --factor --hidden 512 --epochs 12
```

Validation loss x 1000 before the drop, on held-out positions:

| Net | All before the drop | Countdown 24-13 | 12-5 | 4-1 |
|---|---|---|---|---|
| `p256_ce8babca9ee3` | 29.153 | 26.708 | 27.118 | 35.944 |
| `p512_99d1aa15cb43` | 28.153 | 26.058 | 26.035 | 34.624 |
| `r100rold_ce36e5e5f8f8`, the current net | 27.065 | 25.409 | 25.071 | 32.649 |

The wider net is 3.4 % lower, and 1 % was the limit. But it is still behind the current net, which had more
training on more data. So 12 epochs from zero are not enough for a net to play with. The next step starts
from `r100rold`, widened to H 512 (`--init` takes a net file), against the same training with H 256.
A lower loss is not Elo: the wider half also makes the engine slower before the drop.

### From the current net

Both runs start from `r100rold`, 5.6 and 10.5 minutes:

```bash
python3 tools/train.py run data/b4.pack --name w256 --phase before --factor --hidden 256 --init nets/r100rold_ce36e5e5f8f8.nnue --lr 2e-4 --epochs 12
python3 tools/train.py run data/b4.pack --name w512 --phase before --factor --hidden 512 --init nets/r100rold_ce36e5e5f8f8.nnue --lr 2e-4 --epochs 12
```

The limit was set after the first epoch of `w256`: the wider net had to be 1 % lower than the better one of
`w256` and `r100rold`. Loss x 1000 before the drop:

| Net | Training | Held-out positions |
|---|---|---|
| `r100rold_ce36e5e5f8f8`, the start | | 27.065 |
| `w256_cd858accb72c` | 24.613 | 27.196 |
| `w512_902401439d2f` | 23.775 | 27.113 |

It failed: `w512` is 0.2 % higher than the net it started from. It learned the training positions 3.4 % better
than `w256`, and only 0.3 % of that arrived on the held-out ones. That points to too few positions before the drop
for a wider net, not to a net that is too narrow. No engine code was built and no match was played. It is worth
another test when there are clearly more than 22M positions before the drop.

## Step 7: more positions before the drop (28.12.2026)

Of the 100M positions behind `r100rold` only 22.3M are before the drop, and most of those come from games.
The games of rounds 1 and 2 are still there, so new labels need no new games. `--before` keeps only
positions before the drop, as roots and as samples. In a test on six shards 46 % of the labels were left
for training, so about 60M labels would more than double the positions before the drop.

```bash
python3 tools/relabel.py tree data/b1 data/early1 --before --every 30
python3 tools/relabel.py tree data/b2 data/early2 --before --every 30
python3 tools/train.py pack data/b3 data/t4 data/early1 data/early2 data/b5.pack
python3 tools/train.py run data/b5.pack --name e256 --phase before --factor --hidden 256 --init nets/r100rold_ce36e5e5f8f8.nnue --lr 2e-4 --epochs 12
python3 tools/train.py run data/b5.pack --name e512 --phase before --factor --hidden 512 --init nets/r100rold_ce36e5e5f8f8.nnue --lr 2e-4 --epochs 12
```

The limits, set before the run:

- `e256` keeps the half after the drop of `r100rold`, so it can play. It meets `r100rold` in 10,000 pairs on
  the node clock and passes when its Elo minus the margin is above 0. Then it goes to a real clock.
- `e512` cannot play yet. It passes when its loss on held-out positions before the drop (`compare` on `data/b5.pack`) is at least 1 % below
  that of `e256` and of `r100rold`. Then the engine gets a net with two widths.

### Results

The labels took 6 h 4 min on 16 cores of the Apple M5 Pro and stopped at the time limit, with 7,200 of the
7,551 shards of each round done. They add 37.1M training positions before the drop, 59.5M in all.

Loss x 1000 before the drop on held-out positions, of the new pack and of the pack behind `r100rold`:

| Net | `b5.pack` | `b4.pack` |
|---|---|---|
| `r100rold_ce36e5e5f8f8`, the start | 23.850 | 27.081 |
| `e256_551f1909755e` | 21.516 | 27.309 |
| `e512_e551a708b4e7` | 20.890 | 26.796 |

`e256` against `r100rold`, 10,000 pairs, fixed size, 16 workers, 2+0.02 on a node clock (1,000 nodes per ms),
openings `trapdoor_2-6_seed4_b2n150.epd`:

| W / D / L | Elo | Ptnml |
|---|---|---|
| 3,363 / 13,168 / 3,469 | -1.84 +/- 2.24 | 99 / 1856 / 6162 / 1818 / 65 |

`e256` failed, so `r100rold` stays the built-in net. `e512` passed its limit: its loss on `b5.pack` is 2.9 % below
that of `e256` and 12.4 % below that of `r100rold`. The limit was a poor one, though. `e256` has 9.8 % less loss than
`r100rold` on the same pack and gained no Elo. On `b4.pack` `e512` is only 1.1 % better than `r100rold`.

### A match without new engine code

The limits above say that `e512` cannot play before the engine has a net with two widths. That is wrong: the
engine loads any H up to 1024, and the half after the drop can be filled up with neurons that count for nothing.

```bash
python3 tools/train.py join nets/e512_e551a708b4e7.nnue nets/r100rold_ce36e5e5f8f8.nnue --name j512
```

`j512_5186d81e6ed7` has the loss of `e512` before the drop and that of `r100rold` after it, to the last digit. It is
about 22 % slower than `r100rold` on the Mac (60 positions from games, 200,000 nodes, three runs: 21 to 25 %).
Two widths in the engine would leave that cost only before the drop. A node clock does not charge for it, so the
match says what the wider half is worth at the same number of nodes.

The limit, set before the match (10,000 pairs, fixed size, the settings of `e256`): the Elo is at least +5 and
stays above 0 with the margin taken off. Then the engine gets the two widths and a match on a real clock decides.
Otherwise the wider net is closed.

`j512` against `r100rold` on 29.12.2026, 16 workers, 50 min on the Apple M5 Pro:

| W / D / L | Elo | Ptnml |
|---|---|---|
| 3,433 / 13,281 / 3,286 | +2.55 +/- 2.21 | 66 / 1758 / 6214 / 1887 / 75 |

It failed. The Elo stays above 0 with the margin taken off, but it is below +5, and the node clock left out the
cost in speed. For two widths N-107 in [hunt2.md](hunt2.md) estimates that cost at 5 to 10 % over a game. The
wider net is closed, and `r100rold` stays the built-in net.
