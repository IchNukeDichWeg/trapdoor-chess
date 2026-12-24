"""tools/play.py -- play against the engine, analyse and simulate in a browser, on this machine.

    python3 tools/play.py [--port 8765] [--engine build/trapdoor]

then open http://127.0.0.1:8765. The pages are in tools/web. The oracle (oracle/trapdoor.py)
referees, as in tools/match.py: a page only proposes moves, and the engine only answers.
The server listens on 127.0.0.1 only, keeps one game, one analysis and one simulation at a
time, and forgets them when it ends.
"""

import argparse
import collections
import glob
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import trapdoor as td  # noqa: E402
import pgn  # noqa: E402
from match import insufficient  # noqa: E402
from simulate import VARY_NODES, Kept, Simulation  # noqa: E402

WEB = os.path.join(ROOT, "tools", "web")
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}
CORES = os.cpu_count() or 1
MAX_HASH = 4096
MAX_BODY = 8 << 20
UNSEEN = 90         # an endless analysis stops when no page asked for it for this many seconds;
                    # browsers let a hidden page ask only once a minute
INFO = re.compile(r"info depth (\d+)(?: multipv (\d+))? score (cp|mate) (-?\d+)(?: wdl (\d+) (\d+) (\d+))?"
                  r" nodes (\d+) nps (\d+) time (\d+) pv (.*)")


def number(value, low, high, default=None, kind=int):
    """value as a number between low and high; default if the page left it empty."""
    if value in (None, ""):
        return default
    try:
        value = kind(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{value!r} is not a number") from None
    if not low <= value <= high:
        raise ValueError(f"{value:g} is not between {low:g} and {high:g}")
    return value


# ---- the engine -------------------------------------------------------------------------

class Engine:
    """One UCI process. search() blocks; stop() ends it from another thread."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()        # one search at a time
        self.gate = threading.Lock()        # go and stop must not cross
        self.proc, self.set, self.going = None, {}, False

    def start(self):
        self.proc = subprocess.Popen([self.path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     text=True, bufsize=1, cwd=ROOT)
        self.set = {}
        self.send("uci")
        while self.read() != "uciok":
            pass

    def send(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def read(self):
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("the engine ended")
        return line.strip()

    def sync(self):
        """Wait until the engine did everything; an error line of its becomes a ValueError."""
        self.send("isready")
        error = None
        while (line := self.read()) != "readyok":
            if line.startswith("info string error"):
                error = error or line[len("info string error "):]
        if error:
            raise ValueError(error)

    def ready(self, options, new_game=False):
        if self.proc is None or self.proc.poll() is not None:
            self.close()
            self.start()
        for k, v in options.items():
            if self.set.get(k) != v:
                self.set.pop(k, None)
                self.send(f"setoption name {k} value {v}")
                self.sync()
                self.set[k] = v
        if new_game:
            self.send("ucinewgame")

    def search(self, options, fen, moves, go, on_line=None, cancel=None, new_game=False):
        """The best move, or None if cancel was set before the search began."""
        cancel = cancel or threading.Event()
        with self.lock:
            if cancel.is_set():
                return None
            try:
                self.ready(options, new_game)
                self.position(fen, moves)
            except (OSError, RuntimeError):     # it died since the last search: a new one, once
                self.close()
                self.ready(options, new_game)
                self.position(fen, moves)
            with self.gate:
                if cancel.is_set():
                    return None
                self.send(go)
                self.going = True
            try:
                while True:
                    line = self.read()
                    if line.startswith("bestmove"):
                        return line.split()[1]
                    k = INFO.match(line)
                    if k and on_line:
                        on_line(k)
            finally:
                with self.gate:
                    self.going = False

    def position(self, fen, moves):
        self.send(f"position fen {fen}" + (" moves " + " ".join(moves) if moves else ""))
        self.sync()

    def stop(self, cancel):
        with self.gate:
            cancel.set()
            if self.going:
                try:
                    self.send("stop")
                except OSError:
                    pass

    def close(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            self.proc.stdin.close() if not self.proc.stdin.closed else None
            self.proc.stdout.close()
            self.proc = None


class Lab:
    """What the pages may choose from: engines and nets on this disk, by name, never by path."""

    def __init__(self, engine):
        self.engine = engine
        self.engines = {"this version": engine}
        # frozen releases, for matches between versions; before 1.1 an engine does not know
        # promotion in place, so its games could end with an illegal move
        for path in sorted(glob.glob(os.path.join(ROOT, "engines", "v*", "trapdoor"))):
            name = os.path.basename(os.path.dirname(path))
            k = re.match(r"v(\d+)\.(\d+)", name)
            if k and (int(k[1]), int(k[2])) >= (1, 1):
                self.engines[name] = path
        self.nets = {"built-in net": "<builtin>", "hand-written eval": "<empty>"}
        for path in sorted(glob.glob(os.path.join(ROOT, "nets", "*.nnue"))):
            self.nets[os.path.basename(path)] = path
        p = subprocess.run([engine], input="uci\nquit\n", capture_output=True, text=True, timeout=30)
        self.name = next((l[8:] for l in p.stdout.splitlines() if l.startswith("id name ")), "engine")
        self.checker = Engine(engine)
        self.checked = collections.OrderedDict()
        self.lines = collections.OrderedDict()      # (fen, moves) -> (position, keys, san)
        self.guard = threading.Lock()

    def options(self, req, **more):
        """The UCI options in a request, checked."""
        net = req.get("net") or "built-in net"
        if net not in self.nets:
            raise ValueError(f"no net {net}")
        return {"EvalFile": self.nets[net], "Hash": number(req.get("hash"), 1, MAX_HASH, 64),
                "Threads": number(req.get("threads"), 1, min(128, CORES), 1), **more}

    def fen(self, text):
        """The position in text as the engine takes it; ValueError if no game can reach it."""
        text = " ".join(str(text or td.START_FEN).split())
        if text in self.checked:
            return self.checked[text]
        fields = text.split()
        if len(fields) < 2 or fields[0].count("/") != 7 or fields[1] not in "wb":
            raise ValueError("a FEN has 8 ranks and the side to move")
        # chess.com adds its rules after the move number, and some programs leave the clocks out
        fields = (fields + ["-", "-", "0", "1"][len(fields) - 2:])[:6] if len(fields) < 6 else fields[:6]
        with self.guard:
            with self.checker.lock:
                try:
                    self.checker.ready({})
                    self.checker.position(" ".join(fields), [])
                except (OSError, RuntimeError):
                    self.checker.close()
                    raise ValueError("the engine does not take this position") from None
            try:
                fen = td.Position(" ".join(fields)).fen()
            except (ValueError, IndexError) as e:
                raise ValueError(f"not a position: {e}") from None
            self.checked[text] = fen
            while len(self.checked) > 500:
                self.checked.popitem(last=False)
        return fen

    def walk(self, fen, moves):
        """(position, keys, san) after moves; ValueError at an illegal move."""
        moves = tuple(moves)
        with self.guard:
            k = len(moves)
            while k and (fen, moves[:k]) not in self.lines:
                k -= 1
            at = self.lines.get((fen, moves[:k]))
            if at is None:
                pos = td.Position(fen)
                at = (pos, (pos.rep_key(),), ())
            for i in range(k, len(moves)):
                pos, keys, sans = at
                if self.over(at):
                    raise ValueError("the game is over")
                children = pos.legal_children()
                m = next((mv for mv, _ in children if td.move_uci(mv) == moves[i]), None)
                if m is None:
                    raise ValueError(f"illegal move {moves[i]}")
                child = next(c for mv, c in children if mv == m)
                at = (child, keys + (child.rep_key(),), sans + (pgn.san(pos, m, children),))
                self.lines[fen, moves[:i + 1]] = at
            while len(self.lines) > 5000:
                self.lines.popitem(last=False)
        return at

    @staticmethod
    def over(at):
        pos, keys, _ = at
        game = td.Game.__new__(td.Game)
        game.pos, game.keys = pos, list(keys)
        st = game.status()
        return st or (("1/2-1/2", "Insufficient material") if insufficient(pos) else None)

    def describe(self, fen, moves):
        """Everything a page needs to show the position after moves."""
        at = self.walk(fen, moves)
        pos, _, sans = at
        st = self.over(at)
        board = []
        for s in range(64):
            pc = pos.piece_at(s)
            board.append(None if pc is None else
                         (td.PIECE_CHARS[pc[1]].upper() if pc[0] == td.WHITE else td.PIECE_CHARS[pc[1]]))
        check = td.sq_name(pos.king_sq(pos.turn)) if not st and pos.in_check() else None
        return {"board": board, "turn": "w" if pos.turn == td.WHITE else "b", "start": fen, "moves": list(moves),
                "san": list(sans), "legal": [] if st else [td.move_uci(m) for m in pos.legal_moves()],
                "countdown": pos.countdown, "dropped": pos.dropped, "check": check, "fen": pos.fen(),
                "number": pos.fullmove, "result": st[0] if st else None, "termination": st[1] if st else None}

    def line_san(self, fen, moves, pv):
        """The moves of pv in chess notation."""
        n = len(moves)
        return list(self.walk(fen, tuple(moves) + tuple(pv))[2][n:])


def report(k, white):
    """An info line for a page: scores and chances from White's side."""
    sign = 1 if white else -1
    wdl = [int(k[i]) for i in (5, 6, 7)] if k[5] else None
    return {"depth": int(k[1]), "kind": k[3], "score": sign * int(k[4]), "wdl": wdl if white or not wdl else wdl[::-1],
            "nodes": int(k[8]), "nps": int(k[9]), "ms": int(k[10]), "pv": k[11].split()}


def limits(req):
    """The handicap part of a go command: nodes and depth, each only if it is set."""
    out = ""
    if (n := number(req.get("nodes"), 1, 10**12)) is not None:
        out += f" nodes {n}"
    if (d := number(req.get("depth"), 1, 100)) is not None:
        out += f" depth {d}"
    return out


def time_control(req):
    """(base, increment) in seconds, or None"""
    if not req:
        return None
    return (number(req.get("base"), 0.1, 36000, 300, float), number(req.get("inc"), 0, 600, 0, float))


# ---- play -------------------------------------------------------------------------------

class Play:
    """The game against the engine. The server keeps the clocks, so a page that is loaded
    again changes nothing. The engine gets the clock and plans its own time: more in the first
    moves and before the drop (src/search.c, search_run)."""

    def __init__(self, lab):
        self.lab = lab
        self.engine = Engine(lab.engine)
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.new({})

    def new(self, req):
        fen = self.lab.fen(req.get("fen"))
        moves = [str(m) for m in req.get("moves") or []]
        self.lab.walk(fen, moves)
        options = self.lab.options(req, MultiPV=1, UCI_ShowWDL="true")
        you, engine = time_control(req.get("clock")), None
        if you:
            engine = time_control(req.get("engine_clock")) or you
        handicap = limits(req)
        movetime = number(req.get("movetime"), 10, 600000, None if you or handicap else 1000)
        with self.lock:
            self.halt()
            self.id = str(time.time_ns())   # a page names the game it means, see act()
            self.fen, self.moves, self.options = fen, moves, options
            self.you = "b" if req.get("color") == "b" else "w"
            self.handicap, self.movetime = handicap, movetime
            self.clock = {"w": you, "b": engine} if self.you == "w" else {"w": engine, "b": you}
            self.left = {c: tc[0] for c, tc in self.clock.items()} if you else None
            self.first = len(moves)     # the game begins here; nobody takes back more
            self.before = []            # the clocks before every move since then
            self.scores = [None] * len(moves)
            self.forced, self.error, self.paused, self.fresh = None, None, False, True
            self.settings = {k: req.get(k) for k in ("color", "clock", "engine_clock", "movetime", "nodes", "depth",
                                                     "net", "threads", "hash")}
            self.since = time.monotonic()
            self.go_on()

    def halt(self):
        self.engine.stop(self.cancel)
        self.cancel = threading.Event()

    # the clocks -----------------------------------------------------------------------
    def turn(self):
        return "w" if self.lab.walk(self.fen, self.moves)[0].turn == td.WHITE else "b"

    def ticking(self):
        """Both first moves are free, as on chess sites. A crash of the engine costs nobody time."""
        return bool(self.left) and not self.paused and not self.error and not self.over() and len(self.moves) - self.first >= 2

    def spent(self):
        return time.monotonic() - self.since if self.ticking() else 0

    def over(self):
        return self.forced or self.lab.over(self.lab.walk(self.fen, self.moves))

    def flag(self):
        """End the game if the time of the side to move is over."""
        if self.ticking():
            t = self.turn()
            if self.left[t] - self.spent() <= 0:
                self.left[t] = 0
                self.forced = ("0-1" if t == "w" else "1-0", "Time forfeit")
                self.halt()

    # the moves ------------------------------------------------------------------------
    def push(self, uci, score=None):
        self.lab.walk(self.fen, self.moves + [uci])     # ValueError if it is illegal
        t = self.turn()
        self.before.append(dict(self.left) if self.left else None)
        if self.ticking():
            self.left[t] += self.clock[t][1] - self.spent()
        self.moves.append(uci)
        self.scores.append(score)
        self.since = time.monotonic()

    def go_on(self):
        """Start the engine if it is its move."""
        if not self.over() and self.turn() != self.you:
            threading.Thread(target=self.think, args=(self.cancel,), daemon=True).start()

    def think(self, cancel):
        with self.lock:
            if cancel.is_set():
                return
            go = "go" + self.handicap
            if self.left:
                ms = {c: max(1, int((t - (self.spent() if c == self.turn() else 0)) * 1000)) for c, t in self.left.items()}
                go += f" wtime {ms['w']} btime {ms['b']} winc {int(self.clock['w'][1] * 1000)}" \
                      f" binc {int(self.clock['b'][1] * 1000)}"
            elif self.movetime:
                go += f" movetime {self.movetime}"
            fen, moves, white = self.fen, list(self.moves), self.turn() == "w"
            fresh, self.fresh = self.fresh, False
        last = {}
        try:
            best = self.engine.search(self.options, fen, moves, go, lambda k: last.update(report(k, white)),
                                      cancel, fresh)
            with self.lock:
                if best is None or cancel.is_set():
                    return
                self.flag()
                if not self.over():
                    self.push(best, last or None)
        except (OSError, RuntimeError, ValueError) as e:
            with self.lock:
                if not cancel.is_set():
                    self.error = str(e)

    def act(self, what, req):
        with self.lock:
            # another tab may have gone on, or the server was started again
            if req.get("game") not in (None, self.id) or req.get("ply") not in (None, len(self.moves)):
                raise ValueError("the game went on without this page, here it is now")
            self.flag()
            if what == "move":
                if self.over() or self.paused or self.turn() != self.you:
                    raise ValueError("not your move")
                self.push(str(req.get("uci")))
                self.go_on()
            elif what == "undo":
                sides = [self.lab.walk(self.fen, self.moves[:k])[0].turn for k in range(self.first, len(self.moves))]
                mine = td.WHITE if self.you == "w" else td.BLACK
                back = [self.first + i for i, s in enumerate(sides) if s == mine]
                if back:
                    self.halt()
                    n = back[-1]
                    if self.left:
                        self.left = self.before[n - self.first]
                    del self.before[n - self.first:], self.moves[n:], self.scores[n:]
                    self.forced = self.error = None
                    self.since = time.monotonic()
            elif what == "resign":
                if not self.over():
                    self.halt()
                    self.bank()
                    self.forced = ("0-1" if self.you == "w" else "1-0", "Resigned")
            elif what == "pause":
                if self.paused:
                    self.paused, self.since = False, time.monotonic()
                elif self.left and not self.over() and self.turn() == self.you:
                    self.bank()
                    self.paused = True
            elif what == "retry" and self.error:
                self.error = None
                self.since = time.monotonic()
                self.go_on()

    def bank(self):
        """Take the time of the running move off the clock now."""
        if self.ticking():
            self.left[self.turn()] -= self.spent()
            self.since = time.monotonic()

    def state(self):
        with self.lock:
            self.flag()
            out = self.lab.describe(self.fen, self.moves)
            if self.forced:
                out.update(result=self.forced[0], termination=self.forced[1], legal=[])
            t = self.turn()
            clocks = {c: max(0, v - (self.spent() if c == t else 0)) for c, v in self.left.items()} if self.left else None
            out.update(at=time.time(), id=self.id, you=self.you, clocks=clocks, ticking=t if self.ticking() else None, paused=self.paused,
                       error=self.error, first=self.first, settings=self.settings,
                       score=next((s for s in reversed(self.scores) if s), None))
            return out


# ---- analysis ---------------------------------------------------------------------------

class Analysis:
    """Either a live analysis of one position or a review of a whole game."""

    def __init__(self, lab):
        self.lab = lab
        self.engine = Engine(lab.engine)
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.job = {"kind": None, "running": False}
        self.seen = time.monotonic()
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self):
        while True:
            time.sleep(5)
            if self.job["kind"] == "live" and self.job["running"] and time.monotonic() - self.seen > UNSEEN:
                self.stop()

    def stop(self):
        with self.lock:
            self.engine.stop(self.cancel)

    def begin(self, job, work):
        with self.lock:
            self.engine.stop(self.cancel)
            cancel = self.cancel = threading.Event()
            self.seen = time.monotonic()
            self.job = job

        def run():
            try:
                work(job, cancel)
            except (OSError, RuntimeError, ValueError) as e:
                job["error"] = str(e)
            finally:
                job["running"] = False
        threading.Thread(target=run, daemon=True).start()

    def live(self, req):
        fen, moves = self.lab.fen(req.get("fen")), [str(m) for m in req.get("moves") or []]
        at = self.lab.walk(fen, moves)
        options = self.lab.options(req, MultiPV=number(req.get("multipv"), 1, 20, 1), UCI_ShowWDL="true")
        go = "go" + limits(req)
        if (ms := number(req.get("movetime"), 10, 86400000)) is not None:
            go += f" movetime {ms}"
        if go == "go":
            go += " infinite"
        white = at[0].turn == td.WHITE
        job = {"kind": "live", "id": req.get("id"), "running": True, "lines": {}, "fen": fen, "moves": moves}

        def work(job, cancel):
            if not self.lab.over(at):
                self.engine.search(options, fen, moves, go,
                                   lambda k: job["lines"].__setitem__(int(k[2] or 1), report(k, white)), cancel)
        self.begin(job, work)

    def review(self, req):
        fen, moves = self.lab.fen(req.get("fen")), [str(m) for m in req.get("moves") or []]
        self.lab.walk(fen, moves)
        options = self.lab.options(req, MultiPV=1, UCI_ShowWDL="true")
        ms = number(req.get("movetime"), 10, 600000, 200)
        job = {"kind": "review", "id": req.get("id"), "running": True, "points": [], "total": len(moves) + 1,
               "t0": time.monotonic(), "ms": ms}

        def work(job, cancel):
            for n in range(len(moves) + 1):
                at = self.lab.walk(fen, moves[:n])
                st = self.lab.over(at)
                if st:
                    share = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[st[0]]
                    job["points"].append({"kind": "end", "score": 0, "share": share, "best": None})
                    break
                white, last = at[0].turn == td.WHITE, {}
                best = self.engine.search(options, fen, moves[:n], f"go movetime {ms}",
                                          lambda k: last.update(report(k, white)), cancel, n == 0)
                if best is None or cancel.is_set():
                    return
                if not last:
                    raise RuntimeError("the engine gave no score")
                w, d, _ = last["wdl"]
                job["points"].append({"kind": last["kind"], "score": last["score"], "share": (w + d / 2) / 1000,
                                      "depth": last["depth"], "best": best,
                                      "pv": last["pv"][:8], "san": self.lab.line_san(fen, moves[:n], last["pv"][:8])})
        self.begin(job, work)

    def state(self):
        self.seen = time.monotonic()
        job = self.job
        out = {k: job.get(k) for k in ("kind", "id", "running", "error")}
        if job["kind"] == "live":
            out["lines"] = []
            for _, l in sorted(dict(job["lines"]).items()):
                pv = l["pv"][:14]
                out["lines"].append({**l, "pv": pv, "san": self.lab.line_san(job["fen"], job["moves"], pv)})
        elif job["kind"] == "review":
            n, total = len(job["points"]), job["total"]
            took = time.monotonic() - job["t0"]
            out.update(points=job["points"], total=total, ms=job["ms"], eta=took / n * (total - n) if n else None)
        return out


# ---- simulation -------------------------------------------------------------------------

class Lots:
    """The last simulations. sim is the newest one, the only one that can be running."""

    def __init__(self, lab):
        self.lab, self.sim, self.kept = lab, None, Kept()
        self.lock = threading.Lock()

    def start(self, req):
        moves = [str(m) for m in req.get("moves") or []]
        root = self.lab.fen(req.get("fen"))
        at = self.lab.walk(root, moves)
        if self.lab.over(at):
            raise ValueError("the game is over in this position")
        fen = at[0].fen()
        clock = time_control(req.get("clock"))
        ms = None if clock else number(req.get("movetime"), 1, 60000)
        base = f" movetime {ms}" if ms else ""
        sides, names = [], []
        for who in ("a", "b"):
            r = req.get(who) or {}
            name = r.get("engine") or "this version"
            if name not in self.lab.engines:
                raise ValueError(f"no engine {name}")
            opts = self.lab.options({**r, "hash": r.get("hash") or 16})
            go = "go" + limits(r) + base
            if go == "go" and not clock:
                raise ValueError("set a time, a number of nodes or a depth for both engines")
            # a handicap holds in the varied plies too; a search without a clock may take long
            vary = "go" + limits({**r, "nodes": min(number(r.get("nodes"), 1, 10**12, VARY_NODES), VARY_NODES)})
            wait = number(req.get("movetime"), 1, 60000, 0) / 1000 + 10 if base else 3600
            sides.append({"path": self.lab.engines[name], "options": list(opts.items()), "go": go, "vary": vary, "wait": wait})
            net = r.get("net") or "built-in net"
            names.append(", ".join([name] + [net] * (net != "built-in net") + [f"{r[k]} {k}" for k in ("nodes", "depth") if r.get(k)]))
        games = number(req.get("games"), 1, 20000, 200)
        vary = number(req.get("vary"), 0, 40, 4)
        window = number(req.get("window"), 0, 1000, 40)
        workers = min(number(req.get("workers"), 1, CORES, max(1, CORES // 4)), games)
        with self.lock:
            if self.sim and self.sim.running:
                raise ValueError("a simulation is running already")
            self.sim = Simulation(fen, sides, clock, games, vary, window, workers, sides[0] != sides[1])
            self.kept.add(self.sim, {"names": names, "same": not self.sim.swap, "root": root, "moves": moves, "line": list(at[2]),
                                     "clock": clock, "movetime": ms, "vary": vary, "window": window})

    def state(self):
        runs = self.kept.state()
        return {**(runs[0] if runs else {"running": False, "done": 0, "total": 0}), "runs": runs}


# ---- http -------------------------------------------------------------------------------

def make_handler(lab, play, analysis, lots):
    def read_game(heads, body):
        # what ends a game although there are legal moves, as in Lab.over
        def ended(pos, keys):
            return keys.count(keys[-1]) >= 3 or pos.halfmove >= 100 or insufficient(pos)
        try:
            tree, err, problems = pgn.read_tree(lab.fen(heads.get("FEN")), body, ended)
        except ValueError as e:
            tree, err, problems = {"fen": td.START_FEN, "line": [], "result": None}, str(e), []
        return {"headers": heads, "fen": tree["fen"], "moves": [n["uci"] for n in tree["line"]],
                "result": tree["result"], "error": err, "tree": tree, "problems": problems}

    def import_text(req):
        """A FEN, a PGN with any number of games, or a UCI position line."""
        if one := req.get("game"):          # a game of a file that was opened before
            return {"games": [read_game(one["headers"], str(one["text"]))]}
        text = str(req.get("text", "")).lstrip("\ufeff").strip()
        first = text.split("\n")[0].split()
        if first[:1] == ["position"]:
            first = first[1:]
        if first[:1] == ["fen"]:
            first = first[1:]
        words = first
        cut = words.index("moves") if "moves" in words else len(words)
        if words[:1] == ["startpos"] or (words and words[0].count("/") == 7):
            fen = lab.fen(None if words[0] == "startpos" else " ".join(words[:cut]))
            moves = words[cut + 1:]
            lab.walk(fen, moves)
            tree, _, problems = pgn.read_tree(fen, " ".join(moves))
            return {"games": [{"headers": {}, "fen": fen, "moves": moves, "error": None, "tree": tree,
                               "problems": problems}]}
        games = pgn.split_games(text)
        if not games:
            raise ValueError("no FEN and no PGN in this text")
        # only the first one now: a file with 2,000 games would take minutes
        out = [read_game(*games[0])] + [{"headers": heads, "text": body} for heads, body in games[1:]]
        if len(out) == 1 and out[0]["error"] and not out[0]["moves"]:
            raise ValueError(out[0]["error"])
        return {"games": out}

    def export(req):
        """The PGN of a tree as /api/import gives it, or of a FEN and moves."""
        tree = req.get("tree") or {"fen": req.get("fen"), "line": [{"uci": str(m)} for m in req.get("moves") or []]}
        heads = {str(k): str(v) for k, v in (req.get("headers") or {}).items() if re.fullmatch(r"\w+", str(k))}
        for own in ("FEN", "SetUp", "Variant"):
            heads.pop(own, None)
        return {"pgn": pgn.write_tree(heads, {**tree, "fen": lab.fen(tree.get("fen"))})}

    def position(req):
        return lab.describe(lab.fen(req.get("fen")), [str(m) for m in req.get("moves") or []])

    def done(call, state):
        def run(req):
            call(req)
            return state()
        return run

    def explore(req):
        return lots.kept.pick(req.get("run"))[0].explore([str(m) for m in req.get("moves") or []], req.get("result"), req.get("why"),
                                                         number(req.get("skip"), 0, 1 << 30, 0))

    def game(req):
        sim, about = lots.kept.pick(req.get("run"))
        g = sim.games[number(req.get("id"), 0, max(0, len(sim.games) - 1), 0)]
        w, b = about["names"] if g["a_white"] else about["names"][::-1]
        return {"fen": sim.fen, "moves": g["moves"], "headers": {"White": w, "Black": b, "Result": g["result"],
                                                                      "Termination": g["why"]}}

    info = {"name": lab.name, "engines": list(lab.engines), "nets": list(lab.nets), "cores": CORES,
            "max_hash": MAX_HASH, "start": td.START_FEN}
    gets = {"/api/info": lambda: info, "/api/play": play.state, "/api/analysis": analysis.state, "/api/sim": lots.state}
    posts = {"/api/position": position, "/api/import": import_text, "/api/pgn": export,
             "/api/play/new": done(play.new, play.state),
             "/api/analysis/live": done(analysis.live, analysis.state),
             "/api/analysis/review": done(analysis.review, analysis.state),
             "/api/analysis/stop": done(lambda req: analysis.stop(), analysis.state),
             "/api/sim/start": done(lots.start, lots.state),
             "/api/sim/stop": done(lambda req: lots.sim and lots.sim.stop(), lots.state),
             "/api/sim/forget": done(lambda req: lots.kept.forget(req.get("run")), lots.state),
             "/api/sim/explore": explore, "/api/sim/game": game}
    for what in ("move", "undo", "resign", "pause", "retry"):
        posts["/api/play/" + what] = done(lambda req, what=what: play.act(what, req), play.state)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="application/json", **heads):
            data = json.dumps(body).encode() if isinstance(body, dict) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            for k, v in heads.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            self.wfile.write(data)

        def answer(self, call):
            try:
                self.reply(200, call())
            except (ValueError, RuntimeError) as e:
                self.reply(400, {"error": str(e)})
            except (TypeError, AttributeError, KeyError, IndexError):
                self.reply(400, {"error": "bad request"})

        def allowed(self):
            """Only a page of this server may ask: not one of another site, and not one whose
            name was pointed at 127.0.0.1 (DNS rebinding, B-112 in docs/hunt2.md)."""
            port = self.server.server_port
            hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
            origin = self.headers.get("Origin")
            if self.headers.get("Host") in hosts and (origin is None or origin.split("://", 1)[-1] in hosts):
                return True
            self.reply(403, {"error": "open the page as http://127.0.0.1:%d" % port})
            return False

        def do_GET(self):
            if not self.allowed():
                return
            path = self.path.split("?")[0]
            if path in gets:
                return self.answer(gets[path])
            if path == "/api/sim.pgn" and lots.sim:
                try:
                    sim, about = lots.kept.pick(self.path.partition("run=")[2])
                except ValueError as e:
                    return self.reply(404, {"error": str(e)})
                return self.reply(200, sim.pgn(about["names"]).encode(), "application/x-chess-pgn",
                                  Content_Disposition='attachment; filename="simulation.pgn"')
            name = "index.html" if path == "/" else path[1:]
            ext = os.path.splitext(name)[1]
            if re.fullmatch(r"[a-z]+\.[a-z]+", name) and ext in TYPES and os.path.exists(os.path.join(WEB, name)):
                with open(os.path.join(WEB, name), "rb") as f:
                    return self.reply(200, f.read(), TYPES[ext])
            self.reply(404, {"error": "not found"})

        def do_POST(self):
            if not self.allowed():
                return
            n = number(self.headers.get("Content-Length"), 0, 1 << 60, 0)
            if n > MAX_BODY:
                self.close_connection = True
                return self.reply(413, {"error": "the text is longer than 8 MB"})
            try:
                req = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(req, dict):
                    raise ValueError("not an object")
            except ValueError:
                return self.reply(400, {"error": "bad json"})
            if self.path not in posts:
                return self.reply(404, {"error": "not found"})
            self.answer(lambda: posts[self.path](req))

    return Handler


def make_server(engine, port):
    """(server, close): close ends the engines too."""
    lab = Lab(engine)
    play, analysis, lots = Play(lab), Analysis(lab), Lots(lab)
    # the page asks for about 20 files at once; with the default of 5 waiting connections some are
    # refused and the page stays empty
    kind = type("Server", (http.server.ThreadingHTTPServer,), {"request_queue_size": 128})
    server = kind(("127.0.0.1", port), make_handler(lab, play, analysis, lots))
    server.daemon_threads = True
    server.analysis, server.lots = analysis, lots       # for tests/test_play.py

    def close():
        server.server_close()
        if lots.sim:
            lots.sim.stop()
            lots.sim.pool.terminate()
        for e in (play.engine, analysis.engine, lab.checker):
            if e.proc:
                e.proc.kill()
    return server, close


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--engine", default=os.path.join(ROOT, "build", "trapdoor"))
    args = ap.parse_args()
    engine = os.path.abspath(args.engine)
    if not os.path.exists(engine):
        raise SystemExit(f"{engine} is missing: run make release first")
    server, close = make_server(engine, args.port)
    print(f"open http://127.0.0.1:{args.port}  (Ctrl-C stops)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        close()


if __name__ == "__main__":
    main()
