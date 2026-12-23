# Work on a rented box

How a rented Linux machine (x86-64, Ubuntu 24.04) makes the engine stronger until a
deadline. Nothing in this file is a result. All hours are ESTIMATES from the rates of an
Apple M5 Pro until `tools/box_setup.sh` has measured the box.

## Before the start

1. The correction of the pawn rule is on `main`: a pawn on its last inner rank when the
   floor drops. Data and matches from before it follow other rules.
2. `engines/base` is built. It is the opponent of the last match and has the search and
   the net of 1.0 with the corrected rule. The released 1.0 itself cannot play that match,
   because it does not know the new promotion move.

## Start

Inside `tmux new -s box`, in this order. All times are Zurich time.

| Step | Command | Time |
|---|---|---|
| 1 | `git clone https://github.com/IchNukeDichWeg/trapdoor-chess.git && cd trapdoor-chess` | under 1 min |
| 2 | `bash tools/box_setup.sh` | 10 to 25 min, estimated |
| 3 | `sh tools/freeze.sh COMMIT base` (COMMIT is the one with the rule fix and nothing else new) | 1 min |
| 4 | `.venv/bin/python tools/box_dryrun.py ../dry` | 5 to 10 min, estimated |
| 5 | `.venv/bin/python tools/box_plan.py --until "24.12 13:00"` | seconds |
| 6 | `.venv/bin/python tools/box_queue.py run runs/box/queue.json --until "24.12 13:00"` | until the deadline |

Step 2 prints the CPU limit of the container first. If it is far below what the offer
said, give the box back. Step 5 prints the plan with the measured rates.

While it runs, from a second tmux window: `status`, `stop`, `cut NAME`, `retry NAME` and
`collect` of `tools/box_queue.py`. The queue file can be edited at any time and is read
again. The runner stops 25 minutes before the deadline and packs the results into one
file. That time is for the copy.

After a reboot nothing starts by itself. Open tmux again and give the command of step 6.
Finished work is kept, and matches, training and tuning go on from their last saved step.

## Plan

One round is self-play data, two nets from it (H 256 and H 512), a match of 1,000 pairs
for each at 5+0.05 against the net in use, and the choice. A net replaces the old one only
if its Elo less the error margin is above 0. With 14 hours or more there are two rounds.

The table assumes a start at 05:00 on 23.12.2026 and a GPU that trains 2.0 million
positions/s with H 256.

| Hours for | 48 threads, 7.6 h | 96 threads, 7.6 h | 192 threads, 7.6 h | 48 threads, 31.6 h | 96 threads, 31.6 h | 192 threads, 31.6 h |
|---|---|---|---|---|---|---|
| Data, round 1 | 3.3 (55M) | 3.4 (128M) | 3.3 (258M) | 3.5 (59M) | 2.4 (90M) | 1.1 (90M) |
| Two nets | 0.3 | 0.6 | 1.1 | 0.3 | 0.4 | 0.4 |
| Two net matches | 0.6 | 0.3 | 0.1 | 0.6 | 0.3 | 0.1 |
| Data, round 2 | | | | 13.7 (230M) | 9.6 (360M) | 4.6 (360M) |
| Two nets | | | | 1.3 | 2.1 | 2.1 |
| Two net matches | | | | 0.6 | 0.3 | 0.1 |
| Search tests | 1.2 | 1.3 | 1.5 | 6.3 | 12.2 | 19.2 |
| Tuning and its match | 1.2 | 1.0 | 0.9 | 2.5 | 2.2 | 2.1 |
| Last match | 0.8 (2,500 pairs) | 0.7 (5,000 pairs) | 0.3 (5,000 pairs) | 1.6 (5,000 pairs) | 0.7 (5,000 pairs) | 0.3 (5,000 pairs) |

Numbers in brackets are searched positions, about 60 % of which are used for training.
While a net trains on the GPU, the CPUs play the search campaign. More self-play data
fills any other gap.

The order follows the expected gain per hour:

1. A net from data with the corrected rule. The second round of data gave +72 to +79 Elo
   at a fixed node count in the past.
2. Speed on x86. On the M5 Pro 45 % more speed gave +25.58 +/- 5.99 Elo. This work needs
   almost no time on the box.
3. The search tests of round M10 (`tools/campaign.py --campaign m10`).
4. Tuning with `tools/spsa.py`.

### Where the net trains

On the GPU of the box. Without one, two nets from 200 million positions take about 11
hours on 96 threads, and nothing else can run in that time. The GPU rate has not been
measured either.

### The data

A sample of 12,000 games from data v2 has 11,668 games that reach the drop. In 11 of them
(0.09 %) a pawn stands on its last inner rank right after it. The old net has hardly seen
the situation that the rule fix changes, and it learned that such a pawn is frozen. The
first round of data therefore uses the old net and the corrected rule, and the second round
uses the winner of the first.

More data alone may not help. The net from v1 and v2 together (212 million training
positions) was no better than the one from v2 alone (152 million). That is why the plan
stops at 450 million searched positions and tries a larger net.

## What to expect

+200 Elo by the deadline is unlikely. My guess, with nothing measured behind the sum, is +50 to
+120 with about 32 hours and +30 to +70 with about 8. The part from the net is the largest
and the least certain. The search tests of M10 are ideas that earlier rounds left over, and
several of them will probably fail. The last match gives the number, with its error margin.
