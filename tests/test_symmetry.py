"""tests/test_symmetry.py -- colour symmetry (gate 4.4).

    python3 tests/test_symmetry.py build/trapdoor [more builds ...]

The rules are colour-symmetric given the countdown. `symtest GAMES SEED`
plays seeded random games inside the engine (80 % of moves toward the
centre) and at every ply builds the colour-flipped position directly (a
flipped position with Black to move at an even countdown cannot come from
a FEN). The flip must be consistent, give the same eval from the side to
move's view and the mirrored move list, and every 389th ply the same
depth-4 search score from a clean state. At every ply gen_noisy must also
give exactly the captures and promotions of gen_legal, and has_legal must
say whether there is a move. Release plays 10,000 games, the
slower debug and sanitize builds 2,000. This is the hand-written eval;
tests/test_nnue.py does the same with a net.
"""

import os
import subprocess
import sys

from engine import HAND


def main():
    fails = 0
    for path in sys.argv[1:]:
        games = 10000 if os.path.basename(path) == "trapdoor" else 2000
        out = subprocess.run([path], input=f"{HAND}\nsymtest {games} 1\n", capture_output=True,
                             text=True, timeout=600)
        lines = out.stdout.splitlines()
        last = lines[-1] if lines else ""
        ok = out.returncode == 0 and last.startswith("symtest") and last.endswith(" 0 failures")
        fails += not ok
        for l in lines[:-1][:5]:
            print("     " + l)
        print(f"  {'ok  ' if ok else 'FAIL'} {os.path.basename(path)}: {last or out.stderr[-200:]}")
    print(f"symmetry: {'FAILED' if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
