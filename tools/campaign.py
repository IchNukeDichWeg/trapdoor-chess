"""tools/campaign.py -- the M4 search-feature campaign: one SPRT per toggle.

    python3 tools/campaign.py                     # run or resume the campaign
    python3 tools/campaign.py --campaign m8       # the M8 search round (below)
    python3 tools/campaign.py --plan              # what runs next, nothing played
    python3 tools/campaign.py --report            # results as docs/results.md rows

Each test turns one search option on (or sets one value) on top of every
option an earlier test confirmed, and plays it against that base with
tools/match.py: the same binary on both sides, so only the options differ.
A test that reaches ACCEPT H1 is CONFIRMED and joins the base; ACCEPT H0 is
REJECTED; no bound within the opening file is NULL and does not join. A test
whose feature acts only through others (LMRHist through LMR, and scaled
for HistGravity) is SKIPPED while what it needs is not in the base.

The order is fixed below (TESTS). Big, independent features come first, so
the later, smaller ones are measured on a base that looks like the final
engine.

Instrument (fixed per campaign, stored in the state file and checked on
resume): go nodes 50000, openings/trapdoor_2-6_seed2_20k.epd, SPRT [0, 4]
normalized, at most 20,000 pairs, workers = cores - 1 (fixed nodes, so the
worker count does not change the result). The binary is build/trapdoor; its
bench signature (default options) goes into the state, and a resume with a
different binary stops, because results from two binaries cannot be pooled.

The M8 round (--campaign m8, 21.12.2026) uses the same rules on top of the
engine's defaults, with the net on both sides and a node clock instead of
fixed nodes: --clock 2+0.02 --nodes-time 1000, so time management plays its
part and the result does not depend on the load of the machine. A node clock
does not see a change in speed: a feature that costs NPS looks free here.
At most 3,000 pairs per test. State: campaigns/m8_search.json.

State: campaigns/m4_search.json, one entry per finished test. Commit it
after each session. Ctrl-C stops the campaign; the test in progress is not
recorded and starts again from its first pair on the next run.
"""

import argparse
import datetime
import json
import math
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import match  # noqa: E402
import sprt  # noqa: E402

STATE = os.path.join(ROOT, "campaigns", "m4_search.json")
ENGINE = os.path.join(ROOT, "build", "trapdoor")

INSTRUMENT = {
    "go": "go nodes 50000",
    "openings": "openings/trapdoor_2-6_seed2_20k.epd",
    "sprt": [0.0, 4.0],
    "max_pairs": 20000,
}

CAMPAIGNS = {"m4": None, "m8": None}   # filled below

INSTRUMENT_M8 = {
    "clock": "2+0.02",
    "nodes_time": 1000,
    "net": "nets/v12k200_df2c80e038b1.nnue",
    "openings": "openings/trapdoor_2-6_seed2_20k.epd",
    "sprt": [0.0, 4.0],
    "max_pairs": 3000,
}

# name, options it sets, and what it needs in the base: every entry, where a
# tuple is satisfied by any one of its options
TESTS = [
    ("LMR", {"LMR": "true"}, []),
    ("NullMove", {"NullMove": "true"}, []),
    ("RFP", {"RFP": "true"}, []),
    ("Futility", {"Futility": "true"}, []),
    ("LMP", {"LMP": "true"}, []),
    ("Aspiration", {"Aspiration": "true"}, []),
    ("CheckExt", {"CheckExt": "true"}, []),
    ("IIR", {"IIR": "true"}, []),
    ("HistGravity", {"HistGravity": "true"}, []),
    ("LMRHist", {"LMRHist": "true"}, ["LMR", "HistGravity"]),
    ("ContHist", {"ContHist": "true"}, []),
    ("CaptHist", {"CaptHist": "true"}, []),
    ("SEEPrune", {"SEEPrune": "true"}, []),
    ("QsSEE", {"QsSEE": "true"}, []),
    ("Delta", {"Delta": "true"}, []),
    ("Improving", {"Improving": "true"}, [("RFP", "Futility", "LMR")]),
    ("CorrHist", {"CorrHist": "true"}, [("RFP", "Futility", "NullMove", "ProbCut")]),
    ("ProbCut", {"ProbCut": "true"}, []),
    ("Singular", {"Singular": "true"}, []),
    ("NullMinCD=3", {"NullMinCD": "3"}, ["NullMove"]),
    ("PruneGuardCD=1", {"PruneGuardCD": "1"},
     [("RFP", "Futility", "LMP", "SEEPrune", "ProbCut", "QsSEE", "Delta")]),
    ("QsDropAll=false", {"QsDropAll": "false"}, []),
]


# M8: ideas the M4 list did not have, then the M4 rejects again, because the
# net replaced the hand eval they were measured with. Each runs on the
# engine's defaults plus what this round confirmed.
TESTS_M8 = [
    ("QsTT", {"QsTT": "true"}, []),
    ("TTEval", {"TTEval": "true"}, []),
    ("NullR", {"NullR": "true"}, []),
    ("LMRStat", {"LMRStat": "true"}, []),
    ("LMPDepth", {"LMPDepth": "true"}, []),
    ("FutDepth", {"FutDepth": "true"}, []),
    ("SingNeg", {"SingNeg": "true"}, []),
    ("SingDouble", {"SingDouble": "true"}, []),
    ("Razor", {"Razor": "true"}, []),
    ("HistPrune", {"HistPrune": "true"}, []),
    ("TTHist", {"TTHist": "true"}, []),
    ("Improving", {"Improving": "true"}, []),
    ("ProbCut", {"ProbCut": "true"}, []),
    ("CheckExt", {"CheckExt": "true"}, []),
]

CAMPAIGNS["m4"] = (STATE, INSTRUMENT, TESTS)
CAMPAIGNS["m8"] = (os.path.join(ROOT, "campaigns", "m8_search.json"), INSTRUMENT_M8, TESTS_M8)


def needs_text(needs):
    return " and ".join(" or ".join(n) if isinstance(n, tuple) else n for n in needs)


def missing(needs, base):
    """the unmet part of needs, '' when every entry is met"""
    miss = [n for n in needs
            if not (any(o in base for o in n) if isinstance(n, tuple) else n in base)]
    return needs_text(miss)


def bench_signature(engine):
    out = subprocess.run([engine, "bench"], capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("Nodes searched:"):
            return int(line.split()[-1])
    sys.exit(f"campaign: no bench line from {engine}")


def load(path):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def save(path, st):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def base_options(st):
    opts = {}
    for r in st["results"]:
        if r["verdict"] == "CONFIRMED":
            opts.update(r["options"])
    return opts


def elo_err(ptnml):
    """Elo and its margin, the same numbers match.py prints."""
    return match.elo_from_pairs(ptnml)


def nelo(ptnml):
    n = sum(ptnml)
    v = [0, 0.25, 0.5, 0.75, 1]
    m = sum(a * b for a, b in zip(v, ptnml)) / n
    var = sum(c * (x - m) ** 2 for x, c in zip(v, ptnml)) / n
    return 0.0 if var <= 0 else (m - 0.5) / math.sqrt(2 * var) * 800 / math.log(10)


def plan(st, tests):
    done = {r["test"] for r in st["results"]}
    return [t for t in tests if t[0] not in done]


def report(st):
    ins = st["instrument"]
    print(f"Instrument: {ins.get('go') or 'clock ' + ins['clock']}, {ins['openings']}, SPRT [{ins['sprt'][0]:g}, "
          f"{ins['sprt'][1]:g}] normalized, bench {st['bench']:,}")
    print("| Test | Base | Verdict | Pairs | Elo | nElo | LLR | Ptnml |")
    print("|---|---|---|---|---|---|---|---|")
    for r in st["results"]:
        base = " ".join(f"{k}={v}" for k, v in r["base"].items()) or "defaults"
        if r["verdict"] == "SKIPPED":
            print(f"| {r['test']} | {base} | SKIPPED: {r['reason']} | | | | | |")
            continue
        p = r["ptnml"]
        e, err = elo_err(p)
        print(f"| {r['test']} | {base} | {r['verdict']} | {sum(p):,} | {e:+.2f} +/- {err:.2f} | "
              f"{nelo(p):+.2f} | {r['llr']:+.3f} | {' / '.join(map(str, p))} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true", help="show what runs next and stop")
    ap.add_argument("--report", action="store_true", help="print the results as table rows")
    ap.add_argument("--campaign", choices=sorted(CAMPAIGNS), default="m4")
    ap.add_argument("--state", help="state file (a scratch path for smoke tests)")
    ap.add_argument("--engine", default=ENGINE)
    ap.add_argument("--go", help="a NEW state only: the go command")
    ap.add_argument("--max-pairs", type=int, help="a NEW state only: pairs per test at most")
    ap.add_argument("--only", help="comma list of test names: run these, in TESTS order")
    a = ap.parse_args()
    state_path, instrument, tests = CAMPAIGNS[a.campaign]
    a.state = a.state or state_path
    if a.go and "clock" in instrument:
        sys.exit("campaign: this campaign plays with a clock, not --go")

    st = load(a.state)
    if st is None:
        ins = dict(instrument)
        if a.go:
            ins["go"] = a.go
        if a.max_pairs:
            ins["max_pairs"] = a.max_pairs
        if a.plan or a.report:
            st = {"instrument": ins, "bench": 0, "results": []}
        else:
            st = {"instrument": ins, "bench": bench_signature(a.engine), "results": []}
            save(a.state, st)
    elif a.go or a.max_pairs:
        sys.exit("campaign: --go and --max-pairs only set up a NEW state; the instrument "
                 "of an existing campaign does not change")

    if a.report:
        report(st)
        return
    todo = plan(st, tests)
    if a.only:
        names = set(a.only.split(","))
        todo = [t for t in todo if t[0] in names]
    if a.plan:
        print(f"base: {base_options(st) or 'defaults'}")
        for name, opts, needs in todo:
            print(f"  {name:16s} {opts}" + (f"  needs {needs_text(needs)}" if needs else ""))
        return

    bench = bench_signature(a.engine)
    if bench != st["bench"]:
        sys.exit(f"campaign: {a.engine} has bench {bench:,}, the campaign was started with "
                 f"{st['bench']:,}. Rebuild the campaign's commit, or start a new state file.")
    ins = st["instrument"]
    os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
    for k, (name, opts, needs) in enumerate(todo):
        base = base_options(st)
        stamp = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
        miss = missing(needs, base)
        if miss:
            st["results"].append({"test": name, "options": opts, "base": base,
                                  "verdict": "SKIPPED", "date": stamp, "reason": f"needs {miss}"})
            save(a.state, st)
            print(f"[{k + 1}/{len(todo)}] {name}: SKIPPED, needs {miss}")
            continue
        print(f"[{k + 1}/{len(todo)}] {name} {opts} on base {base or 'defaults'}", flush=True)
        out = os.path.join(ROOT, "runs", f"campaign_{a.campaign}_{name.replace('=', '_')}.json")
        cmd = [sys.executable, os.path.join(ROOT, "tools", "match.py"), a.engine, a.engine,
               "--openings", os.path.join(ROOT, ins["openings"]), "--pairs", str(ins["max_pairs"]),
               "--workers", "0",
               "--sprt", str(ins["sprt"][0]), str(ins["sprt"][1]), "--json", out]
        if "clock" in ins:
            cmd += ["--clock", ins["clock"], "--nodes-time", str(ins["nodes_time"])]
        else:
            cmd += ["--go", ins["go"]]
        net = {"EvalFile": os.path.join(ROOT, ins["net"])} if ins.get("net") else {}
        for o, v in {**net, **base, **opts}.items():
            cmd += ["--a-opt", f"{o}={v}"]
        for o, v in {**net, **base}.items():
            cmd += ["--b-opt", f"{o}={v}"]
        t0 = time.time()
        try:
            rc = subprocess.run(cmd).returncode
        except KeyboardInterrupt:
            sys.exit(f"\ncampaign: stopped during {name}; it was not recorded")
        if rc != 0:
            sys.exit(f"campaign: match.py failed (exit {rc}) during {name}; not recorded")
        with open(out) as f:
            ptnml = json.load(f)["ptnml"]
        r = sprt.evaluate(ptnml, ins["sprt"][0], ins["sprt"][1])
        verdict = {"H1": "CONFIRMED", "H0": "REJECTED", "continue": "NULL"}[r["decision"]]
        st["results"].append({"test": name, "options": opts, "base": base, "verdict": verdict,
                              "ptnml": ptnml, "llr": round(r["llr"], 3), "date": stamp,
                              "seconds": round(time.time() - t0)})
        save(a.state, st)
        e, err = elo_err(ptnml)
        print(f"[{k + 1}/{len(todo)}] {name}: {verdict}, {sum(ptnml):,} pairs, "
              f"Elo {e:+.2f} +/- {err:.2f}, LLR {r['llr']:+.3f}\n", flush=True)
    print(f"campaign: all tests done; commit {os.path.relpath(a.state, ROOT)}")


if __name__ == "__main__":
    main()
