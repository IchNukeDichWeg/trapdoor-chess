"""tools/pgo_script.py -- the UCI commands `make pgo` trains on.

    python3 tools/pgo_script.py > script

Prints commands that search the bench positions with the hand-written eval and
with the built-in net, and some openings and endgames with the net. Without a net
in the training the compiler takes the net code for never used and builds it
small: such an engine was 30 to 35 % slower with a net (22.12.2026, Apple M5 Pro).
The training contains the bench positions, so judge a PGO build with
`tools/speed.py --fens tests/fixtures/speed_fens.txt`: none of those is in here.
"""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LATE = ["8/2k5/2p1n3/3p4/3P4/2N1B3/3K4/8 w - - 0 20", "8/3k4/2q5/8/5Q2/4K3/8/8 w - - 0 25",
        "8/2kr4/2p5/8/4P3/3R4/3K4/8 b - - 0 30",
        "r3r1k1/1b1nbppp/pq2pn2/1ppp4/3P4/1PNBPN2/PBQ1KPPP/R6R w - - 0 12"]

openings = open(os.path.join(ROOT, "openings", "trapdoor_2-6_seed2_20k.epd")).read().split("\n")
print("setoption name EvalFile value <empty>\nbench\nsetoption name EvalFile value <builtin>\nbench\n"
      "setoption name Hash value 16")
for fen in openings[:20000:2500] + LATE:
    print(f"ucinewgame\nposition fen {fen}\ngo nodes 60000")
