"""tools/pgo_script.py -- the UCI commands `make pgo` trains on.

    python3 tools/pgo_script.py DIR > script

Writes DIR/random.nnue, a net with random weights, and prints commands that
search the bench positions without a net and some openings and endgames with it.
Without a net in the training the compiler takes the net code for never used and
builds it small: such an engine was 30 to 35 % slower with a net (22.12.2026, Apple
M5 Pro). Random weights are enough, because the net code hardly branches on them,
and the build then needs no file that is not in git. The training contains the
bench positions, so judge a PGO build with `tools/speed.py --fens
tests/fixtures/speed_fens.txt`: none of those is in here.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import test_nnue  # noqa: E402

LATE = ["8/2k5/2p1n3/3p4/3P4/2N1B3/3K4/8 w - - 0 20", "8/3k4/2q5/8/5Q2/4K3/8/8 w - - 0 25",
        "8/2kr4/2p5/8/4P3/3R4/3K4/8 b - - 0 30",
        "r3r1k1/1b1nbppp/pq2pn2/1ppp4/3P4/1PNBPN2/PBQ1KPPP/R6R w - - 0 12"]

net = os.path.join(sys.argv[1], "random.nnue")
test_nnue.write(net, test_nnue.Net(256, 1).body(), 256)
openings = open(os.path.join(ROOT, "openings", "trapdoor_2-6_seed2_20k.epd")).read().split("\n")
print(f"bench\nsetoption name EvalFile value {net}\nsetoption name Hash value 16")
for fen in openings[:20000:2500] + LATE:
    print(f"ucinewgame\nposition fen {fen}\ngo nodes 60000")
