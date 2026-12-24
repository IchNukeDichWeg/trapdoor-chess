"""tools/simulate.py -- many quick games of the engine from one position, for tools/play.py.

The same engine at the same limit repeats itself, so the first plies vary: each side picks
at random among the moves its search scores close to the best one. That tells which moves
work from a position, not which engine is stronger: tools/match.py is the tool for that.

Every worker is a process of its own (a busy page must not cost the engines time on their
clocks) and keeps its engines between games.
"""

import collections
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
    lines = {}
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
        return best[2] if best else w[1]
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
        m = next((mv for mv, _ in children if td.move_uci(mv) == u), None)
        if m is None:
            return end(loss, f"Illegal move {u}")
        sans.append(pgn.san(pos, m, children))
        game.push_uci(u)
        moves.append(u)


def margin(w, d, n):
    """Half of the 95 % interval of the score, or None with under 2 games. The games count as
    independent, which is a little too good when many of them share their first moves."""
    if n < 2:
        return None
    mean = (w + d / 2) / n
    var = (w + d / 4) / n - mean * mean
    return 1.96 * math.sqrt(max(var, 0) / (n - 1))


class Simulation:
    def __init__(self, fen, sides, clock, games, vary, window, workers, swap, seed=None):
        self.fen, self.total, self.swap = fen, games, swap
        self.workers = workers
        seed = random.randrange(1 << 30) if seed is None else seed
        self.jobs = [{"fen": fen, "sides": sides, "clock": clock, "vary": vary, "window": window,
                      "a_white": not (swap and i % 2), "seed": seed + i} for i in range(games)]
        self.games, self.error = [], None
        self.lock = threading.Lock()
        self.t0, self.t1 = time.monotonic(), None
        self.stopping = threading.Event()
        # spawn: the server has threads, and a fork would copy their locks
        self.pool = multiprocessing.get_context("spawn").Pool(workers, quiet)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        it = self.pool.imap_unordered(play_one, self.jobs)
        done = 0
        try:
            while done < self.total and not self.stopping.is_set():
                try:
                    g = it.next(timeout=0.2)
                except multiprocessing.TimeoutError:
                    continue
                done += 1
                with self.lock:
                    self.games.append(g)
        except Exception as e:      # an engine that cannot start stops all
            self.error = str(e)
        finally:
            self.pool.terminate()   # the engines end when their input closes
            self.pool.join()
            self.t1 = time.monotonic()

    def stop(self):
        self.stopping.set()

    @property
    def running(self):
        return self.t1 is None

    def summary(self):
        with self.lock:
            games = list(self.games)
        n = len(games)
        res = collections.Counter(g["result"] for g in games)
        a = collections.Counter()
        for g in games:
            a["d" if g["result"] == "1/2-1/2" else "w" if (g["result"] == "1-0") == g["a_white"] else "l"] += 1
        took = (self.t1 or time.monotonic()) - self.t0
        out = {"running": self.running, "error": self.error, "done": n, "total": self.total, "fen": self.fen,
               "seconds": took, "eta": took / n * (self.total - n) if n and self.running else None,
               "white": [res["1-0"], res["1/2-1/2"], res["0-1"]], "a": [a["w"], a["d"], a["l"]],
               "white_margin": margin(res["1-0"], res["1/2-1/2"], n), "a_margin": margin(a["w"], a["d"], n),
               "why": collections.Counter(g["why"] for g in games).most_common(),
               "plies": sum(len(g["moves"]) for g in games) / n if n else 0,
               "distinct": len({tuple(g["moves"]) for g in games}), "workers": self.workers}
        return out

    def explore(self, moves):
        """The games that begin with moves: what was played next, and how it ended."""
        with self.lock:
            games = list(self.games)
        k, table, ids = len(moves), {}, []
        for i, g in enumerate(games):
            if g["moves"][:k] != moves:
                continue
            ids.append(i)
            if len(g["moves"]) > k:
                row = table.setdefault(g["moves"][k], {"uci": g["moves"][k], "san": g["san"][k], "wdl": [0, 0, 0]})
                row["wdl"][{"1-0": 0, "1/2-1/2": 1, "0-1": 2}[g["result"]]] += 1
        rows = sorted(table.values(), key=lambda r: -sum(r["wdl"]))
        listed = [{"id": i, "result": games[i]["result"], "why": games[i]["why"], "plies": len(games[i]["moves"]),
                   "a_white": games[i]["a_white"], "line": games[i]["san"][k:k + 6]} for i in ids[:200]]
        return {"n": len(ids), "next": rows, "games": listed}

    def pgn(self, names):
        """All games as PGN text."""
        with self.lock:
            games = list(self.games)
        out = []
        for i, g in enumerate(games, 1):
            w, b = names if g["a_white"] else names[::-1]
            out.append(pgn.write_game({"Event": "Simulation", "Round": i, "White": w, "Black": b,
                                       "Result": g["result"], "Termination": g["why"]}, self.fen, g["moves"]))
        return "\n".join(out)
