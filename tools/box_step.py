"""tools/box_step.py -- the small decisions between the jobs of tools/box_queue.py.

    python3 tools/box_step.py best-net OUT.nnue BASE.nnue MATCH.json=NET.nnue ...
    python3 tools/box_step.py options CAMPAIGN.json [SPSA.json]
    python3 tools/box_step.py passed MATCH.json FILE
    python3 tools/box_step.py verdict MATCH.json ...

best-net copies a net to OUT.nnue. Every MATCH.json is a match of that net (side A)
against BASE.nnue. Only a net whose Elo less its error margin is above 0 can replace
the base, and of those the one with the most Elo does. A match that is missing counts
as not played. The rule is fixed here, before any result is known.
options prints the options a campaign confirmed, and the values a tuning found, as
--a-opt words for tools/match.py. A file that does not exist adds nothing.
passed prints FILE if the match is a clear gain by the same rule, and else nothing.
verdict prints one line per match, as for docs/results.md.
"""

import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import match  # noqa: E402
import sprt  # noqa: E402

MIN_PAIRS = 200     # a shorter match has no useful error margin


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def broken(result):
    """games that ended because an engine failed: such a match decides nothing"""
    bad = ("Engine failure", "Illegal move", "No node count")
    return sum(g["termination"].startswith(bad) for g in result["games"])


def gain(path):
    """(Elo, error margin) of a match, None if it cannot decide anything"""
    r = load(path)
    if r is None or sum(r["ptnml"]) < MIN_PAIRS or broken(r):
        return None
    return match.elo_from_pairs(r["ptnml"])


def best_net(out, base, pairs):
    best, best_elo = base, 0.0
    for item in pairs:
        path, _, net = item.partition("=")
        got = gain(path) if os.path.exists(net) else None
        if got is None:
            print(f"  {os.path.basename(net) or item}: no usable match in {os.path.basename(path)}")
            continue
        elo, err = got
        good = elo - err > 0
        print(f"  {os.path.basename(net)}: {elo:+.2f} +/- {err:.2f} against the base"
              f"{'' if good else ', not a clear gain'}")
        if good and elo > best_elo:
            best, best_elo = net, elo
    shutil.copy2(best, out + ".part")
    os.replace(out + ".part", out)
    print(f"{os.path.basename(out)} is {os.path.basename(best)}")


def options(paths):
    opts = {}
    for path in paths:
        st = load(path)
        if st is None:
            continue
        for r in st.get("results", []):         # a campaign
            if r["verdict"] == "CONFIRMED":
                opts.update(r["options"])
        if "theta" in st:                       # a tuning
            opts.update({p["name"]: str(round(t)) for p, t in zip(st["head"]["params"], st["theta"])})
    print(" ".join(f"--a-opt {k}={v}" for k, v in opts.items()))


def verdict(paths):
    for path in paths:
        r = load(path)
        if r is None:
            print(f"| {os.path.basename(path)} | not played |")
            continue
        s, p = r["settings"], r["ptnml"]
        elo, err = match.elo_from_pairs(p)
        text = f"clock {s['clock'][0]:g}+{s['clock'][1]:g}" if s["clock"] else s["go"]
        text += f", {s['nodes_time']} nodes/ms" if s["nodes_time"] else ""
        llr = f"[{s['sprt'][0]:g}, {s['sprt'][1]:g}] LLR {sprt.evaluate(p, *s['sprt'])['llr']:+.3f}" if s["sprt"] else "fixed"
        print(f"| {os.path.basename(path)[:-5]} | {text}, {s['workers']} workers | {sum(p):,} of {s['pairs']:,} pairs | "
              f"{' / '.join(f'{x:,}' for x in r['wdl'])} | {elo:+.2f} +/- {err:.2f} | {llr} | "
              f"{' / '.join(map(str, p))} |" + (f" {broken(r)} BROKEN GAMES" if broken(r) else ""))


def main():
    a = sys.argv[1:]
    if a[:1] == ["best-net"] and len(a) >= 3:
        best_net(a[1], a[2], a[3:])
    elif a[:1] == ["options"]:
        options(a[1:])
    elif a[:1] == ["passed"] and len(a) == 3:
        got = gain(a[1])
        if got and got[0] - got[1] > 0:
            print(a[2])
    elif a[:1] == ["verdict"]:
        verdict(a[1:])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
