"""tools/simulate.py -- many quick games of the engine from one position, for tools/play.py.

The same engine at the same limit repeats itself, so the first plies vary: each side picks
at random among the moves its search scores close to the best one. That tells which moves
work from a position, not which engine is stronger: tools/match.py is the tool for that.

The last few simulations stay in memory (Kept), so that a page can compare them.

Every worker is a process of its own (a busy page must not cost the engines time on their
clocks) and keeps its engines between games.
"""

import collections
import itertools
import math
import multiprocessing
import os
import random
import signal
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from match import Player, insufficient, td  # noqa: E402
import pgn  # noqa: E402

MAX_PLIES = 400
VARY_NODES = 10000      # for each varied move; about 5 ms
VARY_LINES = 6
FAULTS = ("Engine failure", "Illegal move")     # such a game says nothing about the position
KEEP_RUNS = 8           # finished simulations that stay, and all their games together:
KEEP_GAMES = 20000      # about 60 MB
PLAYERS = {}            # one worker's engines: (path, options, side) -> Player


def quiet():
    """Ctrl-C and a closed terminal are for the server, which then ends the workers. If it was
    killed itself, nobody would end them before their game is over."""
    for s in (signal.SIGINT, signal.SIGHUP):
        signal.signal(s, signal.SIG_IGN)
    server = multiprocessing.parent_process()
    if server:
        threading.Thread(target=lambda: (server.join(), os._exit(1)), daemon=True).start()


def player(slot, spec):
    key = (slot, spec["path"], tuple(map(tuple, spec["options"])))
    p = PLAYERS.get(key)
    if p is None or p.proc.poll() is not None:
        p = PLAYERS[key] = Player(spec["path"], spec["options"], 60)
    return p


def varied(p, fen, moves, go, window, rng):
    """A random move among those that score within window centipawns of the best."""
    lines, w = {}, []
    with p.limit():
        p.send(f"setoption name MultiPV value {VARY_LINES}")
        p.send(f"position fen {fen}" + (" moves " + " ".join(moves) if moves else ""))
        p.send(go)
        while True:
            w = p.wait_for("").split()
            if w[:1] == ["bestmove"]:
                break
            if "multipv" in w and "pv" in w:
                at = w.index("score")
                lines[int(w[w.index("multipv") + 1])] = (w[at + 1], int(w[at + 2]), w[w.index("pv") + 1])
        p.send("setoption name MultiPV value 1")
    best = lines.get(1)
    if best is None or best[0] == "mate":
        return best[2] if best else (w[1:] or [""])[0]
    return rng.choice([u for kind, s, u in lines.values() if kind == "cp" and s >= best[1] - window])


def play_one(job):
    """One game: {white: 0 or 1, moves, san, result, why}. sides[0] is engine A."""
    rng = random.Random(job["seed"])
    a_white = job["a_white"]
    specs = job["sides"]
    ps = [player(i, specs[i]) for i in (0, 1)]
    by_color = ps if a_white else ps[::-1]
    spec_of = specs if a_white else specs[::-1]
    game = td.Game(job["fen"])
    moves, sans, clock = [], [], job["clock"]
    left = [clock[0], clock[0]] if clock else None

    def end(result, why):
        return {"a_white": a_white, "moves": moves, "san": sans, "result": result, "why": why}

    for p in ps:
        try:
            p.new_game()
        except (RuntimeError, OSError):
            p.restart()
    while True:
        st = game.status()
        if st:
            return end(*st)
        if insufficient(game.pos):
            return end("1/2-1/2", "Insufficient material")
        if len(moves) >= MAX_PLIES:
            return end("1/2-1/2", f"Stopped after {MAX_PLIES} plies")
        side = game.pos.turn
        p, spec = by_color[side], spec_of[side]
        loss = "0-1" if side == td.WHITE else "1-0"
        try:
            if len(moves) < job["vary"]:
                u = varied(p, job["fen"], moves, spec["vary"], job["window"], rng)
            else:
                go, wait = spec["go"], spec["wait"]
                if clock:
                    w, b = (max(1, int(t * 1000)) for t in left)
                    inc = int(clock[1] * 1000)
                    go = f"{go} wtime {w} btime {b} winc {inc} binc {inc}"
                    wait = left[side] + 10
                t0 = time.perf_counter()
                u, _ = p.bestmove(job["fen"], moves, go, wait)
                if clock:
                    left[side] -= time.perf_counter() - t0
                    if left[side] < 0:
                        return end(loss, "Time forfeit")
                    left[side] += clock[1]
        except (RuntimeError, OSError) as e:
            p.restart()
            return end(loss, f"Engine failure ({e})")
        pos = game.pos
        children = pos.legal_children()
        m, child = next((x for x in children if td.move_uci(x[0]) == u), (None, None))
        if m is None:
            return end(loss, f"Illegal move {u or '(none)'}")
        sans.append(pgn.san(pos, m, child))
        game.push_uci(u)
        moves.append(u)


def margin(w, d, l, distinct):
    """How far the true score can be from the score of these games (95 %), or None without one.
    Wilson's interval with the smaller spread that draws give, its longer side: the plain
    1.96 * sigma / sqrt(n) says +-0 after two wins. Equal games count once here: from one
    position the engine repeats itself, and a repeated game says nothing new about it."""
    n = w + d + l
    if not n:
        return None
    mean, k = (w + d / 2) / n, 1.96 ** 2 / distinct
    # the true score m is where (mean - m)^2 = k * (m * (1 - m) - less)
    less = d / n / 4 * distinct / (distinct + 1.96 ** 2)
    b = 2 * mean + k
    root = math.sqrt(max(b * b - 4 * (1 + k) * (mean * mean + k * less), 0))
    return max(mean - (b - root) / (2 + 2 * k), (b + root) / (2 + 2 * k) - mean)


OUTCOME = {"1-0": 0, "1/2-1/2": 1, "0-1": 2}


class Tally:
    """Wins, draws and losses, and how many of the games are different."""

    def __init__(self):
        self.wdl, self.lines = [0, 0, 0], set()

    def add(self, outcome, line):
        self.wdl[outcome] += 1
        self.lines.add(line)

    def margin(self):
        return margin(*self.wdl, len(self.lines))


class Simulation:
    def __init__(self, fen, sides, clock, games, vary, window, workers, swap, seed=None):
        self.fen, self.total, self.swap = fen, games, swap
        self.workers = workers
        seed = random.randrange(1 << 30) if seed is None else seed
        self.jobs = [{"fen": fen, "sides": sides, "clock": clock, "vary": vary, "window": window,
                      "a_white": not (swap and i % 2), "seed": seed + i} for i in range(games)]
        self.games, self.error = [], None
        self.white, self.a, self.why, self.plies = Tally(), Tally(), {}, 0
        self.known = {}         # moves -> number of the line, the same for equal games
        self.faults, self.fault = 0, None
        self.lock = threading.Lock()
        self.t0, self.t1 = time.monotonic(), None
        self.stopping = threading.Event()
        # spawn: the server has threads, and a fork would copy their locks
        self.pool = multiprocessing.get_context("spawn").Pool(workers, quiet)
        self.first = list(self.pool._pool)      # Pool puts a new worker in the place of a dead one and says nothing
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        it = self.pool.imap_unordered(play_one, self.jobs)
        try:
            while len(self.games) + self.faults < self.total and not self.stopping.is_set():
                if any(p.exitcode is not None for p in self.first):     # its game never comes
                    raise RuntimeError("one of its processes was ended from outside. The finished games are kept.")
                try:
                    g = it.next(timeout=0.2)
                except multiprocessing.TimeoutError:
                    continue
                self.add(g)
        except Exception as e:      # an engine that cannot start stops all
            self.error = str(e) or type(e).__name__
        finally:
            self.close()
            self.jobs = self.jobs[:1]
            self.t1 = time.monotonic()

    def close(self):
        """End the workers; the engines end when their input closes."""
        def end():
            self.pool.terminate()
            self.pool.join()
        t = threading.Thread(target=end, daemon=True)
        t.start()
        t.join(3)
        if t.is_alive():        # a worker that was killed while it waited for a game kept the lock of the queue
            for p in self.pool._pool:
                p.kill()

    def add(self, g):
        if g["why"].startswith(FAULTS):
            self.faults, self.fault = self.faults + 1, g["why"]
            if self.faults >= 3 and self.faults > len(self.games):
                raise RuntimeError(f"the engine fails too often: {g['why']}")
            return
        # the same few thousand texts in all games: one copy of each makes a game about 2 KB
        g["moves"], g["san"] = (tuple(map(sys.intern, g[k])) for k in ("moves", "san"))
        k = OUTCOME[g["result"]]
        with self.lock:
            g["line"] = self.known.setdefault(g["moves"], len(self.known))
            self.games.append(g)
            self.white.add(k, g["line"])
            self.a.add(k if g["a_white"] else 2 - k, g["line"])
            self.why.setdefault(g["why"], [0, 0, 0])[k] += 1
            self.plies += len(g["moves"])

    def stop(self):
        self.stopping.set()

    @property
    def running(self):
        return self.t1 is None

    def summary(self):
        with self.lock:
            n = len(self.games)
            took, left = (self.t1 or time.monotonic()) - self.t0, self.total - n - self.faults
            # the first games to end are the short ones, so a rate from them alone is too good
            ready = n >= min(2 * self.workers, self.total) and n
            return {"running": self.running, "error": self.error, "done": n, "total": self.total, "fen": self.fen,
                    "seconds": took, "eta": took / n * left if ready and self.running else None,
                    "white": list(self.white.wdl), "a": list(self.a.wdl),
                    "white_margin": self.white.margin(), "a_margin": self.a.margin(),
                    "why": [[k, list(v)] for k, v in sorted(self.why.items(), key=lambda x: -sum(x[1]))],
                    "plies": self.plies / n if n else 0, "distinct": len(self.known), "workers": self.workers,
                    "faults": self.faults, "fault": self.fault}

    def explore(self, moves, result=None, why=None, skip=0, count=50):
        """The games that begin with moves: what was played next, and how it ended; and count of
        them after the first skip, only those with that result and that end if they are set."""
        with self.lock:
            games = list(self.games)
        moves = tuple(moves)
        k, table, n, found = len(moves), {}, 0, []
        for i, g in enumerate(games):
            if g["moves"][:k] != moves:
                continue
            n += 1
            if (not result or g["result"] == result) and (not why or g["why"] == why):
                found.append(i)
            if len(g["moves"]) > k:
                table.setdefault((g["moves"][k], g["san"][k]), Tally()).add(OUTCOME[g["result"]], g["line"])
        rows = [{"uci": u, "san": s, "wdl": t.wdl, "distinct": len(t.lines), "margin": t.margin()}
                for (u, s), t in sorted(table.items(), key=lambda x: -sum(x[1].wdl))]
        listed = [{"id": i, "result": games[i]["result"], "why": games[i]["why"], "plies": len(games[i]["moves"]),
                   "a_white": games[i]["a_white"], "line": games[i]["san"][k:k + 6]} for i in found[skip:skip + count]]
        return {"n": n, "next": rows, "found": len(found), "skip": skip, "games": listed}

    def pgn(self, names):
        """All games as PGN text."""
        with self.lock:
            games = list(self.games)
        out = []
        for i, g in enumerate(games, 1):
            w, b = names if g["a_white"] else names[::-1]
            out.append(pgn.write_game({"Event": "Simulation", "Round": i, "White": w, "Black": b,
                                       "Result": g["result"], "Termination": g["why"]}, self.fen, g["moves"], g["san"]))
        return "\n".join(out)


class Kept:
    """The last simulations, newest first, each with what the page wants to know about it."""

    def __init__(self):
        self.runs = []          # (id, simulation, about)
        self.lock = threading.Lock()
        self.count = itertools.count(int(time.time()))      # a new server does not use an old number again

    def add(self, sim, about):
        with self.lock:
            runs = [(next(self.count), sim, about)] + [r for r in self.runs if r[1].games]
            while len(runs) > 1 and (len(runs) > KEEP_RUNS or sum(r[1].total if r[1] is sim else len(r[1].games) for r in runs) > KEEP_GAMES):
                runs.pop()
            self.runs = runs

    def pick(self, run=None):
        """(simulation, about); the newest without a number"""
        for i, sim, about in self.runs:
            if run in (None, "") or str(i) == str(run):
                return sim, about
        raise ValueError("this simulation is not kept any more" if self.runs else "no simulation yet")

    def forget(self, run):
        with self.lock:
            self.runs = [r for r in self.runs if str(r[0]) != str(run) or r[1].running]

    def state(self):
        return [{**sim.summary(), **about, "id": i} for i, sim, about in self.runs]
