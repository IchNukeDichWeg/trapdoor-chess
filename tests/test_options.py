"""tests/test_options.py -- every UCI option at its other values.

    python3 tests/test_options.py build/trapdoor-debug [more builds ...]

The other suites run the defaults only, so the code behind an option that is
off is never executed. Here each check option is flipped and each number goes
to both ends of its range: a short symtest (asserts, colour symmetry of the
search) must pass, and back at the default the bench must be the pinned one. All
of it runs twice, with the hand-written eval and with the built-in net.
"""
import os
import subprocess
import sys

from engine import HAND, ROOT

NOT_SEARCH = {"UCI_Variant", "Hash", "Threads", "Player", "RandomSeed", "EvalFile", "NodesTime"}


def main():
    fails = 0
    runs = [(path, *ev) for path in sys.argv[1:]
            for ev in (("hand", HAND, "bench_hand_signature.txt"), ("net", "", "bench_signature.txt"))]
    for path, ev, first, sig in runs:
        want = open(os.path.join(ROOT, "tests", sig)).read().split()[0]
        out = subprocess.run([path, "uci"], capture_output=True, text=True, timeout=60).stdout
        names, script, what = [], [first], []
        for w in (l.split() for l in out.splitlines() if l.startswith("option name")):
            names.append(w[2])
            if w[2] in NOT_SEARCH:
                continue
            default = w[w.index("default") + 1]
            others = [{"true": "false", "false": "true"}[default]] if w[4] == "check" else \
                [v for v in (w[w.index("min") + 1], w[w.index("max") + 1]) if v != default]
            for v in others:
                script += [f"setoption name {w[2]} value {v}"]
                if w[2] == "ContHist4":   # the short searches of symtest never fill this table
                    script += ["position startpos", "go depth 13"]
                script += ["symtest 25 1", "bench"]
                what.append(f"{w[2]}={v}")
            script += [f"setoption name {w[2]} value {default}"]
        script += ["symtest 25 1", "bench"]
        what.append("all back at the defaults")
        r = subprocess.run([path], input="\n".join(script + [""]), capture_output=True, text=True, timeout=600)
        lines = r.stdout.splitlines()
        sym = [l for l in lines if l.startswith("symtest")]
        bench = [l.split()[-1] for l in lines if l.startswith("Nodes searched")]
        bad = [w for w, s in zip(what, sym) if not s.endswith(" 0 failures")]
        errors = [l for l in lines if l.startswith("info string error")]
        dead = what[len(bench)] if len(bench) < len(what) else ""
        same = [w for w, b in zip(what[:-1], bench) if b == want]
        ok = NOT_SEARCH <= set(names) and not bad and not errors and not dead and bench[-1] == want
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {os.path.basename(path)}, {ev}: {len(what) - 1} settings; asymmetric "
              f"{bad}, crash at {dead or 'none'}, errors {errors[:1]}, bench at the end {bench[-1:]}")
        print(f"       same bench as the defaults: {', '.join(same)}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
