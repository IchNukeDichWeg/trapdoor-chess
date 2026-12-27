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
worker count does not change the result). The binary is build/trapdoor. Its bench
signature (default options, and with the net if the campaign has one) and the
hashes of the binary, the openings and the net go into the state, and a resume
with another one stops, because results from two binaries cannot be pooled. The
bench alone does not see every change, for example in time management.
A state from before the hashes gets those of the files that are there now.
--accept-engine lets another binary with the same bench go on, for the same
source built by another compiler; a half-played test then starts again. The
matches use copies of all three files (runs/STATE.engine, .epd and .nnue), so a
`make` or a new file during the campaign changes nothing.

The M8 round (--campaign m8, 21.12.2026) uses the same rules on top of the
engine's defaults, with the net on both sides and a node clock instead of
fixed nodes: --clock 2+0.02 --nodes-time 1000, so time management plays its
part and the result does not depend on the load of the machine. A node clock
does not see a change in speed: a feature that costs NPS looks free here.
At most 3,000 pairs per test. State: campaigns/m8_search.json.

The M9 round (--campaign m9, 22.12.2026) changed the instrument once: openings
without a decided side (openings/trapdoor_2-6_seed3_bal200.epd), at most 10,000 pairs
per test and the exact SPRT formula. Its Elo is not comparable with older rows. State:
campaigns/m9_search.json.

The M10 round (--campaign m10) uses the instrument of M9 for the tests that round did not
reach (M9 stopped early, because its confirmed options became the defaults and that is
another engine), for RepRoot and for five ideas from other engines (LMRCut and after). "both" in an instrument names options that one test sets
on both sides. State: campaigns/m10_search.json.

The null-move round (--campaign null) uses the instrument of M10 with the net and the openings
of v1.4 (nets/b2n_f7bba62ca0b1.nnue, openings/trapdoor_2-6_seed4_b2n150.epd). State:
campaigns/null_search.json. The round after it (--campaign six) has the same instrument and three
more options that act after the drop. State: campaigns/six_search.json. The round --campaign order
has the same instrument with the net r100rold, for the move ordering and the reductions. State:
campaigns/order_search.json.

A test whose options already are the engine's defaults is SKIPPED: both sides
would be the same engine. A match with an engine failure, an illegal move or a
missing node count is not recorded and stops the campaign, because a crash in one
option reads as an ordinary loss of Elo.

State: campaigns/m4_search.json, one entry per finished test. Commit it
after each session. Ctrl-C stops the campaign, and the same command goes on from the
last saved pair of the test in progress. Its pairs and games are in runs/
(STATE.TEST.pairs.jsonl and .json), or beside a state file given by --state.
"""

import argparse
import collections
import datetime
import fcntl
import json
import math
import os
import re
import shutil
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

CAMPAIGNS = {"m4": None, "m8": None, "m9": None, "m10": None, "null": None, "six": None,
             "order": None}   # filled below

INSTRUMENT_M8 = {
    "clock": "2+0.02",
    "nodes_time": 1000,
    "net": "nets/v12k200_df2c80e038b1.nnue",
    "openings": "openings/trapdoor_2-6_seed2_20k.epd",
    "sprt": [0.0, 4.0],
    "max_pairs": 3000,
}

INSTRUMENT_M9 = {
    **INSTRUMENT_M8,
    "openings": "openings/trapdoor_2-6_seed3_bal200.epd",
    "max_pairs": 10000,
}

# At 64 MB the table hardly fills in these games, so TTBucket would show nothing. With
# 1 MB it does, on both sides (I-07 in docs/hunt.md).
INSTRUMENT_M10 = {**INSTRUMENT_M9, "both": {"TTBucket": {"Hash": "1"}}}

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

# M9: the ideas of the audit (docs/hunt.md) and ThreatHist, then the M8 NULLs that
# leaned upwards at 3,000 pairs. DeadDraw corrects a wrong score, so it becomes
# the default after a NULL too, but only once the round is over: the base of the
# later tests takes CONFIRMED options alone.
TESTS_M9 = [
    ("DeadDraw", {"DeadDraw": "true"}, []),
    ("ThreatHist", {"ThreatHist": "true"}, []),
    ("BadCaptLast", {"BadCaptLast": "true"}, []),
    ("LMRCapt", {"LMRCapt": "true"}, ["LMR"]),
    ("QsCorr", {"QsCorr": "true"}, ["CorrHist"]),
    ("MarginPct=125", {"MarginPct": "125"}, []),
    ("MarginPct=80", {"MarginPct": "80"}, []),     # added 22.12.2026, after 125 was rejected (I-08)
    ("MarginPct=65", {"MarginPct": "65"}, []),     # added after 80 was confirmed, the third and last value
    ("ClockEval", {"ClockEval": "true"}, []),
    ("PruneGuardCD=2", {"PruneGuardCD": "2"}, []),
    ("TTBucket", {"TTBucket": "true"}, []),
    ("CorrKing", {"CorrKing": "true"}, ["CorrHist"]),
    ("LMRStat", {"LMRStat": "true"}, ["LMR"]),
    ("SingNeg", {"SingNeg": "true"}, ["Singular"]),
    ("TTHist", {"TTHist": "true"}, []),
]

# M10: tests M9 did not reach, on top of the defaults it confirmed. Those that
# leaned upwards in M8 come first (LMRStat +2.49, SingNeg +2.32). RepRoot is
# B-05 of docs/hunt.md.
TESTS_M10 = [
    ("LMRStat", {"LMRStat": "true"}, ["LMR"]),
    ("SingNeg", {"SingNeg": "true"}, ["Singular"]),
    ("CorrKing", {"CorrKing": "true"}, ["CorrHist"]),
    ("TTHist", {"TTHist": "true"}, []),
    ("PruneGuardCD=2", {"PruneGuardCD": "2"}, []),
    ("RepRoot", {"RepRoot": "true"}, []),
    ("TTBucket", {"TTBucket": "true"}, []),
    ("LMRCut", {"LMRCut": "true"}, ["LMR"]),
    ("CorrPiece", {"CorrPiece": "true"}, ["CorrHist"]),
    ("CorrCont", {"CorrCont": "true"}, ["CorrHist"]),
    ("LMRTTCapt", {"LMRTTCapt": "true"}, ["LMR"]),
    ("LMRDeep", {"LMRDeep": "true"}, ["LMR"]),
]

INSTRUMENT_NULL = {
    **INSTRUMENT_M9,
    "net": "nets/b2n_f7bba62ca0b1.nnue",
    "openings": "openings/trapdoor_2-6_seed4_b2n150.epd",
}

INSTRUMENT_ORDER = {**INSTRUMENT_NULL, "net": "nets/r100rold_ce36e5e5f8f8.nnue"}

# Null move after the drop (26.12.2026). In lost games against Trapfish it hid moves that win
# because the other side has nothing useful left. On 22 such mistakes the bad move came 43
# times of 88; with NullSix off 30, NullVerify 44, NullStrict 43. NullSix off goes first: if it
# passes, the other two have nothing left to act on and are skipped.
TESTS_NULL = [
    ("NullSix=false", {"NullSix": "false"}, ["NullMove"]),
    ("NullVerify", {"NullVerify": "true"}, ["NullMove", "NullSix"]),
    ("NullStrict", {"NullStrict": "true"}, ["NullMove", "NullSix"]),
]

# Less pruning after the drop (26.12.2026), from the same lost games, with NullSix off. On the 22
# mistakes the bad move came 30 times of 88; with PawnPush 27, LMPSix=200 31, RFPSix=150 34. That
# is no more than chance, so only the matches say something.
TESTS_SIX = [
    ("PawnPush", {"PawnPush": "true"}, []),
    ("LMPSix=200", {"LMPSix": "200"}, ["LMP"]),
    ("RFPSix=150", {"RFPSix": "150"}, ["RFP"]),
]

# Move ordering, then stronger reductions (26.12.2026). PawnHist is not here: it was a NULL in the
# second audit (docs/results.md). At depth 15 neither it nor the first two made the
# tree clearly smaller on two sets of positions (120 from games, tests/fixtures/speed_fens.txt), and
# LMRSum made it 11 % larger on the second one. LMRMore made it smaller on both; it acts on LMR and
# FutLMR, and comes last, to be played on top of what passed. The node clock does not see the speed:
# the first two and PawnHist together cost about 6 % nodes per second (one run on a busy machine).
# Played on 27.12.2026: none passed (docs/results.md).
TESTS_ORDER = [
    ("ContHist4", {"ContHist4": "true"}, ["ContHist"]),
    ("LMRSum", {"LMRSum": "true"}, ["LMR"]),
    ("LMRMore", {"LMRBase": "100", "LMRDiv": "160"}, ["LMR"]),
]

CAMPAIGNS["m4"] = (STATE, INSTRUMENT, TESTS)
CAMPAIGNS["m8"] = (os.path.join(ROOT, "campaigns", "m8_search.json"), INSTRUMENT_M8, TESTS_M8)
CAMPAIGNS["m9"] = (os.path.join(ROOT, "campaigns", "m9_search.json"), INSTRUMENT_M9, TESTS_M9)
CAMPAIGNS["m10"] = (os.path.join(ROOT, "campaigns", "m10_search.json"), INSTRUMENT_M10, TESTS_M10)
CAMPAIGNS["null"] = (os.path.join(ROOT, "campaigns", "null_search.json"), INSTRUMENT_NULL, TESTS_NULL)
CAMPAIGNS["six"] = (os.path.join(ROOT, "campaigns", "six_search.json"), INSTRUMENT_NULL, TESTS_SIX)
CAMPAIGNS["order"] = (os.path.join(ROOT, "campaigns", "order_search.json"), INSTRUMENT_ORDER, TESTS_ORDER)


def needs_text(needs):
    return " and ".join(" or ".join(n) if isinstance(n, tuple) else n for n in needs)


def missing(needs, base, defaults):
    """the unmet part of needs, '' when every entry is met"""
    def there(o):
        return base[o] != "false" if o in base else defaults.get(o) == "true"
    miss = [n for n in needs
            if not (any(map(there, n)) if isinstance(n, tuple) else there(n))]
    return needs_text(miss)


def ask(engine, script):
    return subprocess.run([engine], input=script + "quit\n", capture_output=True, text=True,
                          check=True).stdout


def default_options(engine):
    return dict(re.findall(r"^option name (\S+) type \S+ default (\S+)", ask(engine, "uci\n"), re.M))


def why_skip(opts, needs, base, defaults):
    """the reason not to play a test, '' to play it"""
    now = {**defaults, **base}
    if all(now.get(o) == v for o, v in opts.items()):
        return "already the default"
    miss = missing(needs, base, defaults)
    return f"needs {miss}" if miss else ""


def bench_signature(engine, net=None):
    out = ask(engine, f"setoption name EvalFile value {net or '<empty>'}\nbench\n")
    for line in out.splitlines():
        if line.startswith("info string error"):     # else it benches without the net
            sys.exit(f"campaign: {line}")
        if line.startswith("Nodes searched:"):
            return int(line.split()[-1])
    sys.exit(f"campaign: no bench line from {engine}")


def check_identity(st, files, name, accept_engine):
    """Stop if the engine, the openings or the net are not those of the state.
    A state older than the hashes gets them now."""
    now = {"bench": bench_signature(files["engine"])}
    if "net" in files:
        now["bench_net"] = bench_signature(files["engine"], files["net"])
    for k, v in now.items():
        if st.get(k, v) != v:
            sys.exit(f"campaign: {name} has {k} {v:,}, the campaign was started with "
                     f"{st[k]:,}. Rebuild the campaign's commit, or start a new state file.")
    ids = {k: match.file_id(p).split()[-1] for k, p in files.items()}
    old = st.get("sha256", ids)
    for k in ids:
        if ids[k] != old[k] and not (k == "engine" and accept_engine):
            sys.exit(f"campaign: the {k} file is not the one the campaign was started with. "
                     "Bring it back, or start a new state file."
                     + (" The same source built by another compiler: --accept-engine."
                        if k == "engine" else ""))
    st.update(now, sha256=ids)


BROKEN = ("Engine failure", "Illegal move", "No node count")


def play(cmd):
    """match.py's exit code. After Ctrl-C, which match.py gets too, it may finish
    its summary first."""
    p = subprocess.Popen(cmd)
    try:
        return p.wait()
    except KeyboardInterrupt:
        p.wait()
        return 130


def load(path):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def save(path, st):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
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
        if "both" in r:
            base += " (both sides " + " ".join(f"{k}={v}" for k, v in r["both"].items()) + ")"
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
    ap.add_argument("--accept-engine", action="store_true",
                    help="go on with another binary that has the same bench")
    ap.add_argument("--go", help="a NEW state only: the go command")
    ap.add_argument("--max-pairs", type=int, help="a NEW state only: pairs per test at most")
    ap.add_argument("--workers", type=int, default=0, help="0 = cores - 1")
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
        st = {"instrument": ins, "results": []}
        if a.plan or a.report:
            st["bench"] = 0
    elif a.go or a.max_pairs:
        sys.exit("campaign: --go and --max-pairs only set up a NEW state; the instrument "
                 "of an existing campaign does not change")

    if a.report:
        report(st)
        return
    todo = plan(st, tests)
    if a.only:
        names = set(a.only.split(","))
        wrong = names - {t[0] for t in tests}
        if wrong:
            sys.exit(f"campaign: no test named {', '.join(sorted(wrong))}")
        todo = [t for t in todo if t[0] in names]
    if a.plan:
        base, defaults = base_options(st), default_options(a.engine)
        print(f"base: {base or 'defaults'}")
        for name, opts, needs in todo:
            skip = why_skip(opts, [], base, defaults)
            print(f"  {name:16s} {opts}" + (f"  needs {needs_text(needs)}" if needs else "")
                  + (f"  SKIPPED: {skip}" if skip else ""))
        return

    ins = st["instrument"]
    # campaigns/ is in git, the files of a running match are not
    home = os.path.dirname(os.path.abspath(a.state))
    if home == os.path.join(ROOT, "campaigns"):
        home = os.path.join(ROOT, "runs")
    os.makedirs(home, exist_ok=True)
    stem = os.path.join(home, os.path.splitext(os.path.basename(a.state))[0])
    lock = open(stem + ".lock", "w")    # held until the end of this function
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(f"campaign: another run is using {a.state}")
    source = {"engine": a.engine, "openings": os.path.join(ROOT, ins["openings"])}
    files = {"engine": stem + ".engine", "openings": stem + ".epd"}
    if ins.get("net"):
        source["net"], files["net"] = os.path.join(ROOT, ins["net"]), stem + ".nnue"
    new = {k: p + ".new" for k, p in files.items()}
    before = st.get("sha256", {}).get("engine")
    try:    # the copies are checked, then take their place
        for k in files:
            shutil.copy2(source[k], new[k])
        check_identity(st, new, a.engine, a.accept_engine)
        for k in files:
            os.replace(new[k], files[k])
    except OSError as e:
        sys.exit(f"campaign: {e}")
    finally:
        for p in new.values():
            if os.path.exists(p):
                os.remove(p)

    def games_file(name):
        return f"{stem}.{name.replace('=', '_')}.json"

    def pairs_file(name):
        return f"{stem}.{name.replace('=', '_')}.pairs.jsonl"

    if before and before != st["sha256"]["engine"]:
        # one match must not have pairs of two binaries
        for name, _, _ in plan(st, tests):
            if os.path.exists(pairs_file(name)):
                os.replace(pairs_file(name), pairs_file(name) + "." + before[:12])
                print(f"{name} was played in part by the other binary: it starts again")
    save(a.state, st)
    engine = files["engine"]
    defaults = default_options(engine)
    for k, (name, opts, needs) in enumerate(todo):
        base = base_options(st)
        stamp = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
        skip = why_skip(opts, needs, base, defaults)
        if skip:
            st["results"].append({"test": name, "options": opts, "base": base,
                                  "verdict": "SKIPPED", "date": stamp, "reason": skip})
            save(a.state, st)
            print(f"[{k + 1}/{len(todo)}] {name}: SKIPPED, {skip}")
            continue
        print(f"[{k + 1}/{len(todo)}] {name} {opts} on base {base or 'defaults'}", flush=True)
        out, pairs = games_file(name), pairs_file(name)
        cmd = [sys.executable, os.path.join(ROOT, "tools", "match.py"), engine, engine,
               "--openings", files["openings"], "--pairs", str(ins["max_pairs"]),
               "--workers", str(a.workers),
               "--sprt", str(ins["sprt"][0]), str(ins["sprt"][1]), "--json", out, "--state", pairs]
        if "clock" in ins:
            cmd += ["--clock", ins["clock"], "--nodes-time", str(ins["nodes_time"])]
        else:
            cmd += ["--go", ins["go"]]
        both = ins.get("both", {}).get(name, {})
        net = {"EvalFile": files.get("net", "<empty>"), **both}   # no net: the hand-written eval
        for o, v in {**net, **base, **opts}.items():
            cmd += ["--a-opt", f"{o}={v}"]
        for o, v in {**net, **base}.items():
            cmd += ["--b-opt", f"{o}={v}"]
        t0 = time.time()
        rc = play(cmd)
        if rc == 130:
            sys.exit(f"\ncampaign: stopped during {name}; the same command goes on from there")
        if rc != 0:
            sys.exit(f"campaign: match.py failed (exit {rc}) during {name}; not recorded")
        with open(out) as f:
            result = json.load(f)
        ptnml = result["ptnml"]
        ends = collections.Counter(next((b for b in BROKEN if t.startswith(b)), t)
                                   for t in (g["termination"] for g in result["games"]))
        broken = {b: ends[b] for b in BROKEN if ends[b]}
        if broken:
            sys.exit(f"campaign: {name} is not recorded, games ended with {broken}. Look at {out}; "
                     f"to play the test again, move {pairs} away")
        r = sprt.evaluate(ptnml, ins["sprt"][0], ins["sprt"][1])
        verdict = {"H1": "CONFIRMED", "H0": "REJECTED", "continue": "NULL"}[r["decision"]]
        st["results"].append({"test": name, "options": opts, "base": base, "verdict": verdict,
                              "ptnml": ptnml, "llr": round(r["llr"], 3), "date": stamp,
                              "ends": dict(ends.most_common()), **({"both": both} if both else {}),
                              "seconds": round(time.time() - t0)})
        save(a.state, st)
        e, err = elo_err(ptnml)
        print(f"[{k + 1}/{len(todo)}] {name}: {verdict}, {sum(ptnml):,} pairs, "
              f"Elo {e:+.2f} +/- {err:.2f}, LLR {r['llr']:+.3f}\n", flush=True)
    print(f"campaign: all tests done; commit {os.path.relpath(a.state, ROOT)}")


if __name__ == "__main__":
    main()
