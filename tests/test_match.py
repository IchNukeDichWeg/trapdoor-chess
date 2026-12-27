"""tests/test_match.py -- the referee and match runner score correctly (M2 gate).

    python3 tests/test_match.py build/trapdoor

1. A 1,000-pair match between two builds (Player random, different seeds).
   Every game is replayed through the oracle: its moves must be legal and
   end in exactly the recorded result and termination, and W/D/L and the
   pentanomial must follow from the per-game scores. Every ending type must
   occur: one king falls, both kings fall, checkmate, stalemate, threefold,
   50-move rule, insufficient material.
2. Broken engines lose: an illegal move, a bare "bestmove", a crash, no reply
   and endless output without a move each lose the game for that engine, with either colour.
3. --state: a match stopped by Ctrl-C prints its result, leaves no engine
   behind, and after a resume (with a torn last line too) has the games of an
   unbroken match; another match, a broken file or a second run is refused.
4. An engine and a net replaced during a match change nothing.
5. The adjudication and the Elo formula on hand-made cases, so the replay in
   1. does not only check match.py against itself.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import trapdoor as td  # noqa: E402
from match import insufficient, elo_from_pairs  # noqa: E402
from test_nnue import Net, write  # noqa: E402

PY = sys.executable
MATCH = os.path.join(ROOT, "tools", "match.py")
OPENINGS = os.path.join(ROOT, "openings", "trapdoor_2-6_seed1.epd")
FAKE = os.path.join(ROOT, "tests", "fake_engine.py")
ENDINGS = {"King exploded", "Kings exploded", "Checkmate", "Stalemate",
           "Threefold repetition", "50-move rule", "Insufficient material"}


def run_match(a, b, pairs, extra, out):
    cmd = [PY, MATCH, a, b, "--openings", OPENINGS, "--pairs", str(pairs),
           "--json", out] + extra
    if "--clock" not in extra and "--go" not in extra:
        cmd += ["--go", "go"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise RuntimeError(r.stdout + r.stderr)
    return json.load(open(out))


def replay(g):
    """The oracle's own verdict on a recorded game."""
    game = td.Game(g["opening"])
    for u in g["moves"]:
        if game.status() or insufficient(game.pos):
            return None, "moves after the end"
        game.push_uci(u)   # raises on an illegal move
    st = game.status()
    if st:
        return st
    if insufficient(game.pos):
        return "1/2-1/2", "Insufficient material"
    return None, "not finished"


def main():
    engine = sys.argv[1]
    fails = 0
    tmp = tempfile.mkdtemp()

    def check(name, ok, detail=""):
        nonlocal fails
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")

    data = run_match(engine, engine, 1000,
                     ["--a-opt", "Player=random", "--a-opt", "RandomSeed=1",
                      "--b-opt", "Player=random", "--b-opt", "RandomSeed=2"],
                     os.path.join(tmp, "m.json"))
    games = data["games"]
    bad = 0
    for g in games:
        try:
            want = replay(g)
        except ValueError as e:
            want = (None, f"illegal: {e}")
        score = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[g["result"]]
        if not g["a_white"]:
            score = 1.0 - score
        if (g["result"], g["termination"]) != tuple(want) or score != g["score_a"]:
            bad += 1
            if bad <= 3:
                print(f"     {g['opening']} {g['moves'][-4:]}: recorded "
                      f"{g['result']} {g['termination']}, oracle {want}")
    check("2,000 games replayed in the oracle", bad == 0, f"{bad} differ" if bad else "")

    wdl = [sum(g["score_a"] == s for g in games) for s in (1.0, 0.5, 0.0)]
    check("W/D/L from per-game scores", wdl == data["wdl"], f"{wdl} vs {data['wdl']}")
    pairs = {}
    for g in games:
        pairs.setdefault(g["opening"], []).append(g["score_a"])
    ptnml = [0] * 5
    for s in pairs.values():
        ptnml[int(round(sum(s) * 2))] += 1
    check("pentanomial from per-game scores", ptnml == data["ptnml"] and
          all(len(s) == 2 for s in pairs.values()), f"{ptnml} vs {data['ptnml']}")
    seen = {g["termination"] for g in games}
    check("every ending type occurs", ENDINGS <= seen, f"missing {sorted(ENDINGS - seen)}")

    # ucinewgame before each game: the same engine on both sides plays the
    # same game twice with colours swapped, so every pair scores exactly 1
    d = run_match(engine, engine, 30, ["--go", "go nodes 2000"], os.path.join(tmp, "mirror.json"))
    check("identical engines play mirror pairs", d["ptnml"] == [0, 0, 30, 0, 0], str(d["ptnml"]))

    # an option the engine refuses stops the match instead of playing two
    # identical engines that would score as a NULL result
    try:
        run_match(engine, engine, 1, ["--a-opt", "NulMove=true"], os.path.join(tmp, "typo.json"))
        typo = "match ran"
    except RuntimeError as e:
        typo = "unknown option NulMove" in str(e) and "stopped"
    check("a misspelt option stops the match", typo == "stopped", str(typo)[-120:])

    for mode, timeout in (("illegal", "60"), ("empty", "60"), ("crash", "60"), ("silent", "2"),
                          ("endless", "2")):
        d = run_match(engine, FAKE, 2, ["--a-opt", "Player=random", "--b-opt", f"Mode={mode}",
                                        "--timeout", timeout],
                      os.path.join(tmp, f"{mode}.json"))
        ok = d["wdl"] == [4, 0, 0] and all(
            g["result"] == ("1-0" if g["a_white"] else "0-1") for g in d["games"]) and (
            mode not in ("silent", "endless") or
            all(g["termination"] == "Engine failure (no reply)" for g in d["games"]))
        check(f"broken engine ({mode}) loses every game", ok,
              ", ".join(sorted({g["termination"] for g in d["games"]})))

    # with a clock: a slow engine loses on time, with either colour, and the
    # times of a normal game stay within the clock
    d = run_match(engine, FAKE, 2, ["--a-opt", "Player=random", "--b-opt", "Mode=slow",
                                    "--clock", "0.3+0.01"], os.path.join(tmp, "slow.json"))
    check("a side without time loses", d["wdl"] == [4, 0, 0] and
          all(g["termination"] == "Time forfeit" and len(g["ms"]) == len(g["moves"]) + 1
              for g in d["games"]), str([(g["termination"], g["ms"]) for g in d["games"]][:2]))
    d = run_match(engine, engine, 8, ["--clock", "1+0.1"], os.path.join(tmp, "clock.json"))
    used = [sum(g["ms"][s::2]) - 100 * len(g["ms"][s::2]) for g in d["games"] for s in (0, 1)]
    bad = [g["termination"] for g in d["games"] if g["termination"] not in ENDINGS]
    check("the engine keeps its clock", not bad and max(used) < 1000 and
          all(len(g["ms"]) == len(g["moves"]) for g in d["games"]),
          f"at most {max(used)} of 1,000 ms used beside the increments {bad}")

    # a clock that counts nodes: the same games every time, each move charged
    # its nodes, and the engine keeps that clock too
    runs = [run_match(engine, engine, 6, ["--clock", "0.5+0.01", "--nodes-time", "200"],
                      os.path.join(tmp, f"nt{i}.json")) for i in (1, 2)]
    same = [g["moves"] for g in runs[0]["games"]] == [g["moves"] for g in runs[1]["games"]] and \
        [g["ms"] for g in runs[0]["games"]] == [g["ms"] for g in runs[1]["games"]]
    ends = {g["termination"] for g in runs[0]["games"]}
    check("--nodes-time gives the same games twice", same and ends <= ENDINGS, str(ends))

    # --state: Ctrl-C (to the whole process group, as a terminal sends it),
    # then resume. The engine has its own name, so that its processes can be counted.
    mine = os.path.join(tmp, f"state_engine_{os.getpid()}")
    shutil.copy(engine, mine)
    st = os.path.join(tmp, "state.jsonl")
    extra = ["--clock", "0.5+0.01", "--nodes-time", "200", "--sprt", "0", "4", "--workers", "4"]
    cmd = [PY, MATCH, mine, mine, "--openings", OPENINGS, "--pairs", "2000", "--state", st] + extra

    def saved():
        return open(st, "rb").read().count(b"\n") - 1 if os.path.exists(st) else -1

    def engines():
        return subprocess.run(["pgrep", "-f", "/" + re.escape(os.path.basename(mine)) + "$"], capture_output=True, text=True).stdout.split()

    # 2,000 pairs: it cannot end before the Ctrl-C, on any machine. A shell script
    # starts its background jobs with Ctrl-C ignored, hence the reset.
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         start_new_session=True,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    end = time.time() + 60
    while saved() < 5 and p.poll() is None and time.time() < end:
        time.sleep(0.01)
    second = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    # the engines alone first: one that dies of Ctrl-C would lose its game, and
    # that pair could still be saved. Five more pairs are past the four in play.
    hit, before = engines(), saved()
    for e in hit:
        try:
            os.kill(int(e), signal.SIGINT)
        except ProcessLookupError:   # its pair ended meanwhile
            pass
    while saved() < before + 5 and p.poll() is None and time.time() < end:
        time.sleep(0.01)
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGINT)
    out = p.communicate(timeout=60)[0]
    n = saved()
    check("a state file in use is refused", second.returncode == 1 and "in use" in second.stderr,
          second.stderr[-120:])
    # it failed once on GitHub with 10 pairs and exit 130, so it says what is wrong
    wrong = [name for name, bad in (("no engine found", not hit), ("exit code", p.returncode != 130),
                                    ("too few pairs", n < 5), ("Traceback", "Traceback" in out),
                                    ("Games line", f"Games:  {2 * n}  " not in out),
                                    ("SPRT line", "SPRT:" not in out)) if bad]
    check("Ctrl-C prints the result", not wrong, f"{n} pairs, exit {p.returncode}"
          + (f", wrong: {wrong}, output: {out[-1500:]}" if wrong else ""))
    end = time.time() + 10
    while engines() and time.time() < end:
        time.sleep(0.1)
    check("Ctrl-C leaves no engine", not engines(), str(engines()))
    with open(st, "a") as f:   # what a kill in the middle of a write leaves
        f.write('{"pair": %d, "games": [{"ope' % n)
    whole = run_match(mine, mine, n + 20, extra, os.path.join(tmp, "whole.json"))
    d = run_match(mine, mine, n + 20, extra + ["--state", st], os.path.join(tmp, "resumed.json"))
    check("a resumed match equals an unbroken one", d == whole and saved() == n + 20 == sum(d["ptnml"]),
          f"{n} pairs, then {saved()}")

    before = open(st, "rb").read()
    refused = []
    for more, word in ((["--a-opt", "FutDepth=false"], "different: a"),
                       (["--max-plies", "500"], "different: max_plies")):
        r = subprocess.run(cmd + more, capture_output=True, text=True, timeout=60)
        refused.append(r.returncode == 1 and word in r.stderr)
    with open(mine, "ab") as f:   # a rebuilt engine
        f.write(b"x")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    refused.append(r.returncode == 1 and "different: a, b" in r.stderr)
    check("another match is refused", all(refused) and open(st, "rb").read() == before, str(refused))
    with open(st, "wb") as f:   # pair 1 is missing
        f.writelines(l for i, l in enumerate(before.splitlines(True)) if i != 2)
    holed = open(st, "rb").read()
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    check("a broken state file is refused", r.returncode == 1 and "not pair 1" in r.stderr
          and open(st, "rb").read() == holed, r.stderr[-120:])

    # the engine and its net replaced while the match runs: every pair starts the
    # engines anew, and must still get the files of the start
    live, net = os.path.join(tmp, "live"), os.path.join(tmp, "live.nnue")
    shutil.copy(engine, live)
    write(net, Net(32, 7).body(), 32)
    st = os.path.join(tmp, "live.jsonl")
    p = subprocess.Popen([PY, MATCH, live, live, "--openings", OPENINGS, "--pairs", "60",
                          "--go", "go nodes 5000", "--workers", "2", "--state", st,
                          "--a-opt", f"EvalFile={net}", "--b-opt", f"EvalFile={net}"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    end = time.time() + 60
    while saved() < 1 and p.poll() is None and time.time() < end:
        time.sleep(0.01)
    shutil.copy(FAKE, live + ".new")
    os.replace(live + ".new", live)
    with open(net, "wb") as f:
        f.write(b"no net")
    at = saved()
    out = p.communicate(timeout=300)[0]
    check("files replaced during a match have no effect",
          p.returncode == 0 and 1 <= at < 50 and "0 / 0 / 60 / 0 / 0" in out,
          f"replaced after {at} pairs; {out[-200:] if p.returncode else ''}")

    # insufficient material: only after the drop, only K v K and K+minor v K
    for fen, want in (("8/2k5/8/8/8/8/3K4/8 w - - 0 20", True),
                      ("8/2k5/8/3N4/8/8/3K4/8 w - - 0 20", True),
                      ("8/2k5/8/3b4/8/8/3K4/8 b - - 0 20", True),
                      ("8/2k5/8/3NN3/8/8/3K4/8 w - - 0 20", False),
                      ("8/2k5/8/3Nb3/8/8/3K4/8 w - - 0 20", False),
                      ("8/2k5/8/3P4/8/8/3K4/8 w - - 0 20", False),
                      ("8/2k5/8/3r4/8/8/3K4/8 w - - 0 20", False),
                      ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", False)):   # a king can still fall
        got = insufficient(td.Position(fen))
        check(f"insufficient {fen.split()[0]} fullmove {fen.split()[-1]}", got == want, str(got))

    # Elo: 30 won pairs and 10 lost pairs score 0.75 -> +190.85; reversed
    # is the negative; no spread gives an infinite margin
    e, m = elo_from_pairs([10, 0, 0, 0, 30])
    e2, m2 = elo_from_pairs([30, 0, 0, 0, 10])
    check("Elo of a 0.75 pair score", abs(e - 190.85) < 0.01 and abs(e2 + e) < 1e-9
          and abs(m - m2) < 1e-9 and 0 < m < 1000, f"{e:+.2f} +/- {m:.2f}")
    check("no margin from identical pairs", elo_from_pairs([0, 0, 0, 0, 2])[1] == float("inf")
          and elo_from_pairs([0, 0, 7, 0, 0]) == (0.0, float("inf")))

    print(f"match: {'FAILED ' + str(fails) if fails else 'all passed'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
