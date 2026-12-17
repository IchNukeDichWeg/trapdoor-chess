"""tests/test_divide.py -- divide parity with the oracle around the drop (gate 4.1).

    python3 tests/test_divide.py build/trapdoor
    python3 tests/test_divide.py build/trapdoor-debug --quick

Compares the engine's perft divide with tests/fixtures/divide.json, which
gen_divide_fixtures.py computed with the oracle. --quick lowers every depth
by two for the debug and sanitize builds and compares totals against the
oracle live (cheap at that depth). The suite refuses a fixture made by a
different oracle.
"""

import hashlib
import json
import os
import sys
import time

from engine import ROOT, Engine
import trapdoor as td

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "divide.json")
ORACLE = os.path.join(ROOT, "oracle", "trapdoor.py")


def main():
    path = sys.argv[1]
    quick = "--quick" in sys.argv
    data = json.load(open(FIXTURE))
    sha = hashlib.sha256(open(ORACLE, "rb").read()).hexdigest()
    if data["oracle_sha256"] != sha:
        print("FAIL fixture was made by a different oracle; "
              "rerun tests/gen_divide_fixtures.py")
        sys.exit(1)
    eng = Engine(path)
    fails = 0
    t0 = time.time()
    for i, rec in enumerate(data["positions"]):
        if quick:
            depth = rec["depth"] - 2
            want = {td.move_uci(m): td.perft(c, depth - 1)
                    for m, c in td.Position(rec["fen"]).legal_children()}
        else:
            depth, want = rec["depth"], rec["divide"]
        try:
            eng.position(rec["fen"])
            got = eng.divide(depth)
        except RuntimeError as e:
            got = {"<error>": str(e)}
            if "exited" in str(e) or "hung" in str(e):
                eng = Engine(path)
        if got != want:
            fails += 1
            diff = {k: (got.get(k), want.get(k)) for k in set(got) | set(want)
                    if got.get(k) != want.get(k)}
            print(f"  FAIL #{i} d{depth} {rec['fen']}\n"
                  f"       engine/oracle: {dict(sorted(diff.items())[:8])}")
    eng.close()
    n = len(data["positions"])
    print(f"divide: {n - fails}/{n} positions match the oracle"
          f"{' (quick)' if quick else ''} ({time.time() - t0:.1f} s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
