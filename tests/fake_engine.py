#!/usr/bin/env python3
"""tests/fake_engine.py -- a broken UCI engine for the match-runner test.

Option Mode: "illegal" answers every go with a1a1, "empty" with a bare
"bestmove", "crash" exits on go, "silent" never answers go, "endless" prints
info lines and never a move, "slow" answers after half a second.
"""

import sys
import time

mode = "illegal"
for line in sys.stdin:
    cmd = line.split()
    if not cmd:
        continue
    if cmd[0] == "uci":
        print("id name FakeEngine\noption name Mode type string default illegal\nuciok", flush=True)
    elif cmd[0] == "isready":
        print("readyok", flush=True)
    elif cmd[0] == "setoption" and "Mode" in cmd:
        mode = cmd[-1]
    elif cmd[0] == "go":
        if mode == "crash":
            sys.exit(1)
        if mode == "silent":
            time.sleep(3600)
        while mode == "endless":
            print("info depth 1 nodes 1", flush=True)
            time.sleep(0.2)
        if mode == "slow":
            time.sleep(0.5)
        if mode == "empty":
            print("bestmove", flush=True)
            continue
        print("bestmove a1a1", flush=True)
    elif cmd[0] == "quit":
        break
