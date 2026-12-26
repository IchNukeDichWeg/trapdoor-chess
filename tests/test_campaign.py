"""tests/test_campaign.py -- the campaign runner (tools/campaign.py).

    python3 tests/test_campaign.py build/trapdoor

1. With a stand-in for match.py whose pair counts are fixed: the options of both
   sides, the verdicts, what is skipped and why, and what is not recorded
   (Ctrl-C, a failed match, games that ended with a broken engine).
2. The engine, the openings and the net must be those the campaign started with,
   and the matches use copies of them.
3. One test with the real match.py: a test that is not recorded yet goes on from its
   saved pairs.
4. tools/gen_openings.py does not overwrite a file.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import campaign  # noqa: E402
from test_nnue import Net, write  # noqa: E402

WIN, LOSE, FLAT = [20, 40, 200, 160, 180], [180, 160, 200, 40, 20], [5, 10, 50, 10, 5]
# TTHist, SingNeg, Razor, TTEval and NullR are off in the engine; FutDepth is on
TESTS = [("Win", {"TTHist": "true"}, []), ("Lose", {"SingNeg": "true"}, []),
         ("Flat", {"NullMinCD": "3"}, []), ("Default", {"FutDepth": "true"}, []),
         ("NeedsLost", {"Razor": "true"}, ["SingNeg"]),
         ("NeedsMet", {"TTEval": "true"}, ["TTHist", ("SingNeg", "FutDepth")])]
PLAYS = {"TTHist": WIN, "SingNeg": LOSE, "NullMinCD": FLAT, "TTEval": WIN}
REAL_PLAY = campaign.play
fails = 0


def check(what, ok, detail=""):
    global fails
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} {what}{': ' + str(detail) if detail and not ok else ''}")


def main():
    real = os.path.abspath(sys.argv[1])
    tmp = tempfile.mkdtemp()
    engine, net = os.path.join(tmp, "engine"), os.path.join(tmp, "a.nnue")
    openings = os.path.join(tmp, "o.epd")
    shutil.copy(real, engine)
    write(net, Net(32, 7).body(), 32)
    shutil.copy(os.path.join(ROOT, "openings", "trapdoor_2-6_seed1.epd"), openings)
    fixed = {"go": "go nodes 100", "openings": openings, "sprt": [0.0, 4.0], "max_pairs": 1000}

    def run(state, *extra, ins=fixed, tests=TESTS, rc=0, end="Checkmate", hook=None):
        """one campaign run: the options of both sides of every match, the
        commands, what the run printed and why it stopped"""
        sides, cmds, out = [], [], io.StringIO()

        def stand_in(cmd):
            cmds.append(cmd)
            a, b = (dict(cmd[i + 1].split("=", 1) for i, w in enumerate(cmd) if w == s)
                    for s in ("--a-opt", "--b-opt"))
            sides.append((a, b))
            if hook:
                hook()
            new = next(o for o in PLAYS if o in a and o not in b)
            with open(cmd[cmd.index("--json") + 1], "w") as f:
                json.dump({"ptnml": PLAYS[new], "games": [{"termination": end},
                                                         {"termination": "Checkmate"}]}, f)
            return rc

        campaign.play = stand_in if rc is not None else REAL_PLAY
        campaign.CAMPAIGNS["m4"] = (os.path.join(tmp, state), ins, tests)
        old, sys.argv = sys.argv, ["campaign.py", "--engine", engine, *extra]
        why = ""
        try:
            with contextlib.redirect_stdout(out):
                campaign.main()
        except SystemExit as e:
            why = str(e.code)
        finally:
            sys.argv = old
        return sides, cmds, out.getvalue(), why

    def results(state):
        return json.load(open(os.path.join(tmp, state)))["results"]

    sides, cmds, _, why = run("s.json")
    got = {r["test"]: r["verdict"] for r in results("s.json")}
    check("verdicts", why == "" and got == {
        "Win": "CONFIRMED", "Lose": "REJECTED", "Flat": "NULL", "Default": "SKIPPED",
        "NeedsLost": "SKIPPED", "NeedsMet": "CONFIRMED"}, f"{got} {why}")
    on = {"TTHist": "true"}
    check("both sides get the base, only A the test", [tuple({k: v for k, v in s.items() if k != "EvalFile"} for s in pair) for pair in sides] == [
        (on, {}), ({**on, "SingNeg": "true"}, on), ({**on, "NullMinCD": "3"}, on),
        ({**on, "TTEval": "true"}, on)], sides)
    miss = campaign.missing
    check("an option that a test turned off meets no need",
          [miss(["A"], b, {"A": "true"}) for b in ({"A": "false"}, {"A": "3"}, {})] == ["A", "", ""]
          and miss(["A"], {}, {"A": "false"}) == "A")
    reasons = {r["test"]: r["reason"] for r in results("s.json") if "reason" in r}
    check("without a net both sides play the hand-written eval",
          all(s["EvalFile"] == "<empty>" for pair in sides for s in pair))
    check("reasons of the skipped tests", reasons == {
        "Default": "already the default", "NeedsLost": "needs SingNeg"}, reasons)
    sides, _, _, why = run("both.json", ins={**fixed, "both": {"Lose": {"Hash": "1"}}}, tests=TESTS[:3])
    out = run("both.json", "--report")[2]
    check("an option for both sides of one test", why == "" and [
        tuple(s.get("Hash") for s in pair) for pair in sides] == [(None, None), ("1", "1"), (None, None)]
        and [r.get("both") for r in results("both.json")] == [None, {"Hash": "1"}, None]
        and out.count("(both sides Hash=1)") == 1, f"{sides} {why}")
    check("a finished campaign plays nothing", run("s.json")[0] == [])
    check("the instrument of a state does not change",
          "NEW state" in run("s.json", "--max-pairs", "5")[3])
    out = run("new.json", "--plan")[2]
    check("--plan names the test that is the default, and writes no state",
          [l.split()[0] for l in out.splitlines() if "SKIPPED" in l] == ["Default"]
          and not os.path.exists(os.path.join(tmp, "new.json")), out)

    sides, _, _, why = run("only.json", "--only", "Win,Lost")
    check("a wrong name in --only is refused", not sides and "no test named Lost" in why, why)
    here = os.getcwd()
    os.chdir(tmp)
    _, _, _, why = run("only.json", "--only", "Win", "--state", "bare.json")
    os.chdir(here)
    check("a state file without a folder", why == "" and len(results("bare.json")) == 1, why)

    # what must not be recorded
    for what, kw, word in (("Ctrl-C", {"rc": 130}, "goes on from there"),
                           ("a failed match", {"rc": 1}, "exit 1"),
                           ("an engine failure", {"end": "Engine failure (no reply)"}, "Engine failure"),
                           ("an illegal move", {"end": "Illegal move a1a1"}, "Illegal move"),
                           ("a missing node count", {"end": "No node count"}, "No node count")):
        sides, _, _, why = run("bad.json", **kw)
        check(f"{what} stops the campaign and records nothing",
              len(sides) == 1 and word in why and results("bad.json") == [], why)
    run("bad.json", end="Time forfeit")
    check("the endings are recorded", results("bad.json")[0]["ends"] ==
          {"Time forfeit": 1, "Checkmate": 1}, results("bad.json")[0])

    # the same engine, openings and net
    with_net = {**fixed, "net": net}
    first = [TESTS[0]]
    sides, cmds, _, why = run("n.json", ins=with_net, tests=first)
    check("the net plays on both sides", why == "" and all(
        s.get("EvalFile") == os.path.join(tmp, "n.nnue") for s in sides[0]), why)
    st = json.load(open(os.path.join(tmp, "n.json")))
    check("the state has the hashes and both bench numbers", set(st["sha256"]) == {"engine", "openings", "net"}
          and st["bench"] != st["bench_net"], st)
    before = open(os.path.join(tmp, "n.json"), "rb").read()

    def refused(state, path, data, *extra):
        """the campaign's answer while path holds data"""
        good = open(path, "rb").read()
        with open(path, "wb") as f:
            f.write(data)
        try:
            sides, _, _, why = run(state, *extra, ins=with_net)
        finally:
            with open(path, "wb") as f:
                f.write(good)
        return why if not sides else "it played"

    script = f'#!/bin/sh\nexec "{real}" "$@"\n'.encode()    # other bytes, the same engine
    why = refused("n.json", engine, script)
    check("another engine with the same bench is refused", "--accept-engine" in why, why)
    bench = f'#!/bin/sh\nsed "s/^bench/setoption name TTHist value true\\nbench/" | "{real}"\n'.encode()
    why = refused("n.json", engine, bench, "--accept-engine")
    check("another bench is refused, also with --accept-engine", "has bench" in why, why)
    why = refused("n.json", openings, open(openings, "rb").read() + b"\n")
    check("changed openings are refused", "the openings file" in why, why)
    write(net + "2", Net(32, 8).body(), 32)
    why = refused("n.json", net, open(net + "2", "rb").read())
    check("another net is refused", "bench_net" in why, why)
    check("a refused run leaves the state alone", open(os.path.join(tmp, "n.json"), "rb").read() == before)
    why = refused("n.json", engine, script, "--accept-engine", "--only", "Win")
    check("--accept-engine lets the same bench go on", why == "", why)
    old = {k: v for k, v in st.items() if k not in ("sha256", "bench_net")}
    with open(os.path.join(tmp, "old.json"), "w") as f:
        json.dump(old, f)
    run("old.json", ins=with_net, tests=first)
    check("a state from before the hashes gets them", json.load(open(os.path.join(tmp, "old.json"))) == st)

    # all three files replaced during the first match: the others must not see it
    good = {p: open(p, "rb").read() for p in (engine, openings, net)}
    used = []

    def replace_all():
        for p in good:
            with open(p, "wb") as f:
                f.write(b"something else")
        used.append([open(os.path.join(tmp, "copy" + e), "rb").read()
                     for e in (".engine", ".epd", ".nnue")])
    sides, cmds, _, why = run("copy.json", ins=with_net, hook=replace_all)
    copy = os.path.join(tmp, "copy")
    check("the matches use copies of the engine, the openings and the net",
          why == "" and used == [list(good.values())] * 4 and
          all(c[2] == c[3] == copy + ".engine" and c[c.index("--openings") + 1] == copy + ".epd"
              for c in cmds) and
          all(s["EvalFile"] == copy + ".nnue" for pair in sides for s in pair), why)
    for p, data in good.items():
        with open(p, "wb") as f:
            f.write(data)

    second = []
    run("twice.json", tests=first, hook=lambda: second.append(subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "campaign.py"), "--engine", engine,
         "--state", os.path.join(tmp, "twice.json")], capture_output=True, text=True, timeout=60)))
    check("a second run on the same state is refused",
          second[0].returncode == 1 and "another run" in second[0].stderr, second)

    # the real match.py
    short = {**fixed, "max_pairs": 4}
    _, _, _, why = run("r.json", ins=short, tests=first, rc=None)
    one = results("r.json")
    check("a test with the real match.py", why == "" and len(one) == 1 and sum(one[0]["ptnml"]) == 4, why)
    pairs = os.path.join(tmp, "r.Win.pairs.jsonl")
    lines = open(pairs).read().splitlines(True)
    with open(pairs, "w") as f:     # as if stopped after two pairs
        f.writelines(lines[:3])
    st = json.load(open(os.path.join(tmp, "r.json")))
    with open(os.path.join(tmp, "r.json"), "w") as f:
        json.dump({**st, "results": []}, f)
    inode = os.stat(pairs).st_ino
    _, _, _, why = run("r.json", ins=short, tests=first, rc=None)
    again = results("r.json")
    check("a stopped test goes on from its saved pairs", why == "" and len(again) == 1 and
          again[0]["ptnml"] == one[0]["ptnml"] and os.stat(pairs).st_ino == inode and
          open(pairs).read().splitlines(True) == lines, why)

    # a half-played test and another binary with the same bench
    def half():
        with open(pairs, "w") as f:
            f.writelines(lines[:3])
        with open(os.path.join(tmp, "r.json"), "w") as f:
            json.dump({**st, "results": []}, f)
    half()
    with open(engine, "wb") as f:
        f.write(script)
    _, _, _, why = run("r.json", ins=short, tests=first, rc=None)
    ok = "--accept-engine" in why and open(pairs).read().splitlines(True) == lines[:3]
    _, _, out, why = run("r.json", "--accept-engine", ins=short, tests=first, rc=None)
    kept = [f for f in os.listdir(tmp) if f.startswith("r.Win.pairs.jsonl.")]
    check("--accept-engine starts a half-played test again and keeps the old pairs",
          ok and why == "" and "starts again" in out and len(kept) == 1 and
          open(os.path.join(tmp, kept[0])).read().splitlines(True) == lines[:3] and
          results("r.json")[0]["ptnml"] == one[0]["ptnml"], why)

    gen = [sys.executable, os.path.join(ROOT, "tools", "gen_openings.py"), openings, "--count", "3"]
    before = open(openings).read()
    r = subprocess.run(gen, capture_output=True, text=True)
    kept = r.returncode == 1 and "--force" in r.stderr and open(openings).read() == before
    r = subprocess.run(gen + ["--force"], capture_output=True, text=True)
    check("gen_openings.py overwrites only with --force",
          kept and r.returncode == 0 and len(open(openings).read().split("\n")) == 4, r.stderr)

    shutil.rmtree(tmp)
    print(f"campaign: {'FAILED ' + str(fails) if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
