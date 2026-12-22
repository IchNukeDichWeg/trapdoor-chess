"""tests/test_tactics.py -- the drop tactics suite (gate 4.5).

    python3 tests/test_tactics.py build/trapdoor [--nodes N] [--opt Name=Value ...] [--may-miss N]

Every position in tests/fixtures/tactics.json has one answer the oracle
proved by searching every line to the drop (tools/gen_tactics.py). The
engine must play it from a fresh game within NODES nodes, in all of them.
The fixture records the oracle's SHA-256; a changed oracle means the
fixture must be generated again.

--may-miss is for the run with a net: it answers 210 of 212 at 20,000 nodes, and which
two come late moves with every change of the search. Without the EvalFile it
names the run is skipped, because only the net in use is in git.
"""

import argparse
import hashlib
import json
import os
import sys
import time

from engine import ROOT, Engine

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "tactics.json")
NODES = 20000   # the gate budget; the slowest position needs far fewer (docs/results.md)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("engine")
    ap.add_argument("--nodes", type=int, default=NODES)
    ap.add_argument("--opt", action="append", default=[], help="Name=Value, a UCI option")
    ap.add_argument("--may-miss", type=int, default=0, help="pass with this many unsolved")
    a = ap.parse_args()
    for o in a.opt:
        if o.startswith("EvalFile=") and not os.path.exists(o[9:]):
            print(f"tactics: skipped, there is no {o[9:]}")
            return
    data = json.load(open(FIXTURE))
    sha = hashlib.sha256(open(os.path.join(ROOT, "oracle", "trapdoor.py"), "rb").read()).hexdigest()
    if data["oracle_sha256"] != sha:
        sys.exit("tactics: the oracle changed since the fixture was made; run tools/gen_tactics.py")
    eng = Engine(a.engine)
    for o in a.opt:
        name, _, value = o.partition("=")
        eng.send(f"setoption name {name} value {value}")
    fails = []
    t0 = time.time()
    for r in data["positions"]:
        eng.send("ucinewgame")
        eng.position(r["fen"])
        eng.send(f"go nodes {a.nodes}")
        got = eng.until("bestmove")[-1].split()[1]
        if got != r["bm"]:
            fails.append(f"{r['fen']}: played {got}, answer {r['bm']} ({r['kind']}, {', '.join(r['tags'])})")
    eng.close()
    for f in fails[:10]:
        print(("  FAIL " if len(fails) > a.may_miss else "  late ") + f)
    n = len(data["positions"])
    opts = f" with {' '.join(a.opt)}" if a.opt else ""
    print(f"tactics: {n - len(fails)}/{n} solved at {a.nodes:,} nodes{opts} ({time.time() - t0:.1f} s)")
    sys.exit(1 if len(fails) > a.may_miss else 0)


if __name__ == "__main__":
    main()
