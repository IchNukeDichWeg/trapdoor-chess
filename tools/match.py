"""tools/match.py -- engine-vs-engine matches refereed by the oracle.

    python3 tools/match.py ENGINE_A ENGINE_B --openings OPENINGS.epd \\
        --pairs 1000 --go "go nodes 5000" --workers 0 [--sprt 0 4] [--json out.json] \\
        [--a-opt Name=Value] [--b-opt Name=Value] [--state FILE]

Every opening is played twice with colours swapped (a pair). The referee is
the oracle's Game (oracle/trapdoor.py), so no result can come from engine
code: the engines only propose moves. A move the oracle does not accept, a
crash, or no reply within --timeout seconds loses the game for that engine.

Adjudication on top of the oracle's rules (the drop, mate, stalemate,
threefold, 50-move): after the drop, bare kings or king and one minor piece
against a bare king is a draw ("Insufficient material"; chess.com's rule is
unverified, the private plan of the project says to score it as a draw). Before the drop it is not,
because a king can still fall. A game longer than --max-plies is a draw.

Scoring: W/D/L from A's side, the pentanomial count of the pairs (LL, LD,
DD+WL, WD, WW), Elo with a 95 % margin from the pair scores, and with
--sprt the GSPRT of tools/sprt.py, which stops the match at a bound.
With --clock BASE+INC (seconds, for example 5+0.05) each side has a clock
instead of the --go command. The runner measures the time from the go to the
bestmove; a side whose clock runs out loses ("Time forfeit"), whatever the
other side has left. On a busy machine the clock also counts the waiting.
With --nodes-time N as well, the clock counts nodes instead: both engines get
the option NodesTime N (N nodes per millisecond), and a move costs the nodes
of the engine's last "info nodes" line divided by N. Then the games do not
depend on the load of the machine.

--json writes every game (opening, moves, result, termination, with a clock
also the milliseconds of every move) so a test can replay them through the
oracle.

--state FILE saves every pair as it is counted, in opening order. The same
command with the same FILE goes on after the last saved pair, so a match
survives Ctrl-C, a crash or a restart. Played again are only the pairs in play
and the finished ones that still waited for an earlier pair. The
file also holds the engines, options, openings and time control (files by
their hash), and a run with other ones is refused, because its games do not
belong in the same count. --pairs may grow. A second run on a file in use is
refused. With a real clock the workers must stay the same too: they are part of the
instrument.

Ctrl-C stops the match and prints the result so far (exit code 130).

Every pair starts its engines anew, so the match plays temporary copies of both
engines, and of the files their options name: a `make` during the match would
otherwise mix two versions in one result.
"""

import argparse
import collections
import contextlib
import fcntl
import hashlib
import json
import math
import multiprocessing as mp
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import trapdoor as td  # noqa: E402
import sprt  # noqa: E402
from cores import cpu_limit  # noqa: E402

MINORS = (td.KNIGHT, td.BISHOP)
LOG_EVERY = 60      # seconds between progress lines in a log file


def insufficient(pos):
    """After the drop: K v K, or K + one minor v K."""
    if not pos.dropped:
        return False
    rest = []
    for c in (td.WHITE, td.BLACK):
        for pt in range(5):
            n = bin(pos.bb[c][pt]).count("1")
            rest += [pt] * n
    return len(rest) == 0 or (len(rest) == 1 and rest[0] in MINORS)


class Watchdog:
    """One thread per process that kills an engine whose time is over. A timer for
    every line an engine prints was a new thread each, 6.5 % of the work of a match
    on the node clock against 1.8 % (S-16 in docs/hunt.md)."""
    TICK = 0.25     # an engine that hangs lives this much longer at most

    def __init__(self):
        self.pid, self.lock, self.due = None, None, {}

    def watch(self, proc, seconds):
        if self.pid != os.getpid():     # a forked worker has no thread yet
            self.pid, self.lock, self.due = os.getpid(), threading.Lock(), {}
            threading.Thread(target=self.run, daemon=True).start()
        with self.lock:
            self.due[proc] = time.monotonic() + seconds

    def rest(self, proc):
        """False if the engine was killed for its time"""
        with self.lock:
            return self.due.pop(proc, None) is not None

    def run(self):
        while True:
            time.sleep(self.TICK)
            now = time.monotonic()
            with self.lock:
                for proc in [p for p, end in self.due.items() if now >= end]:
                    del self.due[proc]
                    proc.kill()


DOG = Watchdog()


class Player:
    def __init__(self, path, options, timeout):
        self.path, self.options, self.timeout = path, options, timeout
        self.proc = None
        self.start()

    @contextlib.contextmanager
    def limit(self, seconds=0):
        """--timeout, or seconds if that is more, for everything inside, however many
        lines the engine prints"""
        DOG.watch(self.proc, max(self.timeout, seconds))
        try:
            yield
        except (RuntimeError, OSError):
            if not DOG.rest(self.proc):
                raise RuntimeError("no reply") from None
            raise
        finally:
            DOG.rest(self.proc)

    def start(self):
        self.proc = subprocess.Popen([self.path], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, bufsize=1)
        with self.limit():
            self.set_up()

    def set_up(self):
        self.send("uci")
        self.wait_for("uciok")
        for k, v in self.options:
            self.send(f"setoption name {k} value {v}")
        self.send("isready")
        # an option the engine refuses (a typo in its name) must stop the
        # match: otherwise two identical engines play and it reads as NULL
        while True:
            line = self.wait_for("")
            if line.startswith("info string error"):
                self.proc.kill()
                raise RuntimeError(f"{os.path.basename(self.path)}: {line}")
            if line.startswith("readyok"):
                break

    def send(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def wait_for(self, prefix):
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("engine exited")
            if line.startswith(prefix):
                return line.strip()

    def new_game(self):
        """ucinewgame before every game: the second game of a pair must not
        start with the hash and history of the first, or two identical
        engines do not play mirror games."""
        with self.limit():
            self.send("ucinewgame")
            self.send("isready")
            self.wait_for("readyok")

    def bestmove(self, opening, moves, go, seconds=0):
        """(move, nodes of the last info line before it, or None); seconds: how long the
        engine may think, if that is more than --timeout"""
        nodes = None
        with self.limit(seconds):
            self.send(f"position fen {opening}" + (" moves " + " ".join(moves) if moves else ""))
            self.send(go)
            while True:
                line = self.wait_for("")
                w = line.split()
                if w[:1] == ["info"] and "nodes" in w[:-1]:
                    nodes = int(w[w.index("nodes") + 1])
                elif w[:1] == ["bestmove"]:
                    return (w[1] if len(w) > 1 else ""), nodes

    def close(self):
        try:
            self.send("quit")
            # on Linux engines before 23.12.2026 do not end while their input is open: exit()
            # waited for the thread that reads it, and every pair took 5 s longer
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()
            self.proc.wait()
        for pipe in (self.proc.stdin, self.proc.stdout):
            try:
                pipe.close()
            except Exception:
                pass

    def restart(self):
        """After a failure. If the engine cannot start again, its next move
        request fails too and loses that game; the match goes on."""
        self.close()
        try:
            self.start()
        except (RuntimeError, OSError):
            pass


def play_game(players, opening, go, max_plies, clock=None, nodes_time=0):
    """players[0] plays White. clock: (base, increment) in seconds, or None;
    nodes_time > 0: a move costs its nodes / nodes_time milliseconds.
    Returns (result, termination, moves, milliseconds of each move)."""
    game = td.Game(opening)
    moves, times = [], []
    left = [clock[0], clock[0]] if clock else None   # indexed by colour, like players
    for p in players:
        try:
            p.new_game()
        except (RuntimeError, OSError):
            p.restart()   # still dead: its first move request loses the game
    while True:
        st = game.status()
        if st:
            return st[0], st[1], moves, times
        if insufficient(game.pos):
            return "1/2-1/2", "Insufficient material", moves, times
        if len(moves) >= max_plies:
            return "1/2-1/2", f"Adjudicated: {max_plies} plies", moves, times
        side = game.pos.turn
        p = players[side]
        loss = "0-1" if side == td.WHITE else "1-0"
        if clock:
            w, b = (max(1, int(left[c] * 1000)) for c in (td.WHITE, td.BLACK))
            inc = int(clock[1] * 1000)
            go = f"go wtime {w} btime {b} winc {inc} binc {inc}"
        t0 = time.perf_counter()
        try:
            # with increments the clock can grow past the time it started with
            u, nodes = p.bestmove(opening, moves, go, left[side] + 10 if clock and not nodes_time else 0)
        except (RuntimeError, OSError) as e:
            p.restart()
            return loss, f"Engine failure ({e})", moves, times
        if clock:
            used = time.perf_counter() - t0
            if nodes_time:
                if nodes is None:
                    return loss, "No node count", moves, times
                used = nodes / nodes_time / 1000
            times.append(round(used * 1000))
            left[side] -= used
            if left[side] < 0:
                return loss, "Time forfeit", moves, times
            left[side] += clock[1]
        # the oracle's push_uci reads only the first 5 characters, so the
        # length is checked here: "e7e8qZZ" is an illegal move, not e7e8q
        try:
            if len(u) not in (4, 5):
                raise ValueError(u)
            game.push_uci(u)
        except (ValueError, IndexError):
            return loss, f"Illegal move {u or '(none)'}", moves, times
        moves.append(u)


def play_pair(args):
    a_path, a_opts, b_path, b_opts, opening, go, max_plies, timeout, clock, nodes_time = args
    # an engine that cannot start at all is a setup error: it stops the match
    a = b = None
    try:
        a = Player(a_path, a_opts, timeout)
        b = Player(b_path, b_opts, timeout)
        games = []
        for a_white in (True, False):
            players = (a, b) if a_white else (b, a)
            res, term, moves, times = play_game(players, opening, go, max_plies, clock, nodes_time)
            score_a = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[res]
            if not a_white:
                score_a = 1.0 - score_a
            games.append({"opening": opening, "a_white": a_white, "moves": moves,
                          "result": res, "termination": term, "score_a": score_a, **({"ms": times} if clock else {})})
        return games
    finally:
        for p in (a, b):
            if p:
                p.close()


def elo_from_pairs(ptnml):
    """Elo of A with a 95 % margin, from the per-pair score distribution.
    The margin is inf while it cannot be estimated (under 2 pairs, or every
    pair scored the same)."""
    n = sum(ptnml)
    if n == 0:
        return 0.0, math.inf
    vals = (0.0, 0.25, 0.5, 0.75, 1.0)
    mean = sum(v * c for v, c in zip(vals, ptnml)) / n
    if n < 2 or max(ptnml) == n:
        return _elo(mean), math.inf
    var = sum(c * (v - mean) ** 2 for v, c in zip(vals, ptnml)) / (n - 1)
    se = math.sqrt(var / n)
    lo, hi = _elo(mean - 1.96 * se), _elo(mean + 1.96 * se)
    return _elo(mean), (hi - lo) / 2


def _elo(s):
    s = min(max(s, 1e-6), 1 - 1e-6)
    return -400 * math.log10(1 / s - 1)


def parse_opts(items):
    out = []
    for it in items or []:
        k, _, v = it.partition("=")
        out.append((k, v))
    return out


def parse_clock(text):
    base, _, inc = text.partition("+")
    base, inc = float(base), float(inc or 0)
    if not (0 < base < 1e5 and 0 <= inc < 1e5):
        raise argparse.ArgumentTypeError(f"{text}: BASE+INC in seconds, for example 5+0.05")
    return base, inc


def file_id(path):
    """Base name and hash: a rebuilt engine or another net is another player,
    and a full path would put the home directory into the file."""
    with open(path, "rb") as f:
        return f"{os.path.basename(path)} sha256 {hashlib.sha256(f.read()).hexdigest()}"


def state_header(a, workers):
    """What must be equal for two runs to be one match, as JSON gives it back."""
    def side(engine, opts):
        return {"engine": file_id(engine),
                "options": [[k, file_id(v) if os.path.isfile(v) else v] for k, v in parse_opts(opts)]}
    head = {"a": side(a.engine_a, a.a_opt), "b": side(a.engine_b, a.b_opt),
            "openings": file_id(a.openings), "go": None if a.clock else a.go, "clock": a.clock,
            "nodes_time": a.nodes_time, "max_plies": a.max_plies, "timeout": a.timeout,
            "sprt": a.sprt,
            "real_clock_workers": [workers, cpu_limit()] if real_time(a) else None}
    return json.loads(json.dumps(head))


def open_state(path, head, openings):
    """The saved pairs of path and the file, open to append the next ones."""
    pairs = []
    f = open(path, "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(f"{path} is in use by another run")
    with open(path, "rb") as r:
        data = r.read()
    if data:
        # a kill during a write leaves a last line without its newline: drop it
        whole = data[:data.rfind(b"\n") + 1]
        try:
            lines = [json.loads(l) for l in whole.splitlines()]
            if not lines:
                raise ValueError("no complete line")
            for i, l in enumerate(lines[1:]):
                if l["pair"] != i or len(l["games"]) != 2 or i >= len(openings) or \
                        any(g["opening"] != openings[i] for g in l["games"]):
                    raise ValueError(f"line {i + 2} is not pair {i}")
                pairs.append(l["games"])
            old = lines[0]["match"]
        except (ValueError, KeyError, TypeError) as e:
            sys.exit(f"{path} is not a state file of this tool ({e}); nothing was changed")
        if old != head:
            diff = [k for k in head if old.get(k) != head[k]]
            sys.exit(f"{path} belongs to another match, different: {', '.join(diff)}. "
                     "Use another --state file.")
        if len(whole) < len(data):
            os.truncate(path, len(whole))
    else:
        save_line(f, {"match": head})
    return pairs, f


def save_line(f, obj):
    f.write(json.dumps(obj) + "\n")
    f.flush()
    os.fsync(f.fileno())


def real_time(a):
    """the speed of the machine is part of the result"""
    return bool(a.clock and not a.nodes_time) or (not a.clock and "movetime" in a.go)


def shown(opts):
    """options for the record: a file by its name, not by its path"""
    return [f"{k}={os.path.basename(v) if os.sep in v else v}" for k, v in parse_opts(opts)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("engine_a")
    ap.add_argument("engine_b")
    ap.add_argument("--openings", required=True)
    ap.add_argument("--pairs", type=int, default=100)
    ap.add_argument("--go", help="the go command of every move (go nodes 5000)")
    ap.add_argument("--clock", type=parse_clock, metavar="BASE+INC",
                    help="a clock in seconds, instead of --go")
    ap.add_argument("--nodes-time", type=int, default=0, metavar="N",
                    help="with --clock: the clock counts N nodes per millisecond")
    ap.add_argument("--a-opt", action="append", help="Name=Value for engine A")
    ap.add_argument("--b-opt", action="append", help="Name=Value for engine B")
    ap.add_argument("--workers", type=int, default=0, help="0 = cores - 1, or half the cores on a real clock")
    ap.add_argument("--max-plies", type=int, default=1000)
    ap.add_argument("--timeout", type=float, default=60.0,
                    help="seconds for one move; more with a clock or movetime that allows more")
    ap.add_argument("--sprt", type=float, nargs=2, metavar=("ELO0", "ELO1"))
    ap.add_argument("--json")
    ap.add_argument("--state", metavar="FILE", help="save every pair; the same command resumes")
    a = ap.parse_args()
    if a.clock and a.go:
        ap.error("--clock and --go exclude each other")
    a.go = a.go or "go nodes 5000"
    if a.nodes_time:
        if not a.clock or a.nodes_time < 1:
            ap.error("--nodes-time needs --clock and a count of 1 or more")
        for side in ("a_opt", "b_opt"):
            setattr(a, side, (getattr(a, side) or []) + [f"NodesTime={a.nodes_time}"])
    if a.clock:   # a long think is no hang; the clock decides first
        a.timeout = max(a.timeout, a.clock[0] + 10)
    think = re.search(r"\bmovetime (\d+)", a.go)
    if think and not a.clock:
        a.timeout = max(a.timeout, int(think[1]) / 1000 + 10)

    # deleted when this process ends; `tmp` must live until then
    tmp = tempfile.TemporaryDirectory(prefix="trapdoor_match_")

    def frozen(path):   # the base name stays: it is part of the --state header
        try:
            return shutil.copy2(path, tempfile.mkdtemp(dir=tmp.name))
        except OSError as e:
            sys.exit(f"match: {e}")

    a.engine_a, a.engine_b = frozen(a.engine_a), frozen(a.engine_b)
    for side in ("a_opt", "b_opt"):
        setattr(a, side, [f"{k}={frozen(v) if os.path.isfile(v) else v}"
                          for k, v in parse_opts(getattr(a, side))])

    openings = [l.strip() for l in open(a.openings) if l.strip()]
    if a.pairs > len(openings):
        sys.exit(f"{a.pairs} pairs need {a.pairs} openings, the file has {len(openings)}")
    # on a real clock the speed is part of the strength: one core per engine
    workers = a.workers or max(1, cpu_limit() // 2 if real_time(a) else cpu_limit() - 1)
    settings = {"clock": a.clock, "go": None if a.clock else a.go, "nodes_time": a.nodes_time,
                "workers": workers, "openings": os.path.basename(a.openings), "pairs": a.pairs,
                "sprt": a.sprt, "max_plies": a.max_plies,
                "a": [os.path.basename(a.engine_a)] + shown(a.a_opt),
                "b": [os.path.basename(a.engine_b)] + shown(a.b_opt)}
    print("match: " + ", ".join(f"{k} {v}" for k, v in settings.items() if v), flush=True)
    jobs = [(a.engine_a, parse_opts(a.a_opt), a.engine_b, parse_opts(a.b_opt),
             openings[i], a.go, a.max_plies, a.timeout, a.clock, a.nodes_time) for i in range(a.pairs)]

    saved, state = open_state(a.state, state_header(a, workers), openings) if a.state else ([], None)
    ptnml = [0] * 5
    wdl = [0, 0, 0]
    terms = collections.Counter()
    games = []
    decision = None
    interrupted = False

    def count(pair):
        nonlocal decision
        games.extend(pair)
        ptnml[int(round(sum(g["score_a"] for g in pair) * 2))] += 1
        for g in pair:
            wdl[0 if g["score_a"] == 1 else 1 if g["score_a"] == 0.5 else 2] += 1
            terms[g["termination"]] += 1
        if a.sprt:
            r = sprt.evaluate(ptnml, a.sprt[0], a.sprt[1])
            decision = r if r["decision"] != "continue" else None
            return f", LLR {r['llr']:+.2f}"
        return ""

    for pair in saved:
        count(pair)
    if saved:
        print(f"resumed after {len(saved)} saved pairs", flush=True)
    if len(saved) > a.pairs:
        sys.exit(f"{a.state} already has {len(saved)} pairs, more than --pairs {a.pairs}")
    t0 = shown_at = time.time()
    if not decision and len(saved) < a.pairs:
        # Ctrl-C goes to the whole process group. The workers ignore it and so
        # do the engines they start; the main process ends the workers, and an
        # engine quits when its input closes. Ignored here while the workers
        # start, because they inherit that; the initializer is for a worker
        # that the pool replaces later.
        old = signal.signal(signal.SIGINT, signal.SIG_IGN)
        with mp.Pool(workers, signal.signal, (signal.SIGINT, signal.SIG_IGN)) as pool:
            try:
                signal.signal(signal.SIGINT, old)
                # imap, not imap_unordered: the SPRT must see pairs in opening order.
                # In completion order short games (fallen kings) arrive first and a
                # stop would judge a sample biased toward them.
                for i, pair in enumerate(pool.imap(play_pair, jobs[len(saved):]), len(saved)):
                    # Ctrl-C waits, so that the file and the counts agree
                    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
                    if state:
                        save_line(state, {"pair": i, "games": pair})
                    llr = count(pair)
                    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT})
                    done = i + 1
                    new = done - len(saved)   # the rate is this run's only
                    el = time.time() - t0
                    elo, err = elo_from_pairs(ptnml)
                    msg = (f"{done}/{a.pairs} pairs ({100 * done / a.pairs:.0f}%), "
                           f"{2 * new / el:.1f} games/s, {el:.0f} s, ETA "
                           f"{el / new * (a.pairs - done):.0f} s, Elo {elo:+.1f} +/- {err:.1f}{llr}")
                    if sys.stdout.isatty():
                        print("\r  " + msg, end="", flush=True)
                    elif done % max(1, a.pairs // 20) == 0 or done == a.pairs or \
                            time.time() - shown_at >= LOG_EVERY:
                        shown_at = time.time()
                        print("  " + msg, flush=True)
                    if decision:
                        break
            except KeyboardInterrupt:
                interrupted = True
            pool.terminate()
    if sys.stdout.isatty():
        print()
    n = sum(ptnml)
    elo, err = elo_from_pairs(ptnml)
    print(f"Games:  {2 * n:,}  (A {os.path.basename(a.engine_a)} vs B {os.path.basename(a.engine_b)})")
    print(f"Wins:   {wdl[0]:,}  Draws: {wdl[1]:,}  Losses: {wdl[2]:,}  (A's side)")
    print(f"Elo:    {elo:+.2f} +/- {err:.2f}")
    print(f"Ptnml:  {' / '.join(map(str, ptnml))}")
    if a.sprt:
        r = sprt.evaluate(ptnml, a.sprt[0], a.sprt[1])
        print(f"SPRT:   [{a.sprt[0]:g},{a.sprt[1]:g}] LLR {r['llr']:+.3f} -> "
              f"{ {'H1': 'ACCEPT H1', 'H0': 'ACCEPT H0', 'continue': 'no decision'}[r['decision']] }"
              + (" (stopped early)" if decision else ""))
    print("Ends:   " + ", ".join(f"{k} {v}" for k, v in terms.most_common()))
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"settings": settings, "ptnml": ptnml, "wdl": wdl, "games": games}, f)
    if interrupted:
        print("Stopped by Ctrl-C. " + ("The same command goes on from here." if a.state
              else "Without --state the next run starts at pair 1."))
        sys.exit(130)


if __name__ == "__main__":
    main()
