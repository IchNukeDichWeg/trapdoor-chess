"""tools/simulate.py -- many quick games of the engine from one position, for tools/play.py.

The same engine at the same limit repeats itself, so the first plies vary: each side picks
at random among the moves its search scores close to the best one. All games begin in the same
few positions, so each of those is searched once, before the first game, and well. That tells
which moves work from a position, not which engine is stronger: tools/match.py is the tool for that.

With tries, two to six moves to compare, every game begins with one of them, and each gets the
same number of games.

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
# Nodes for each position of the varied plies. It was 10,000 until 24.12.2026: too few near the
# drop of the rim. In r6r/pppk1ppp/2n1p3/1Q1p1q2/3PnB2/2b1PN2/PPPRKPPP/7R b - - 1 12 that search
# gives the best move (c3d2, equal) -186 and picked only g7g5 and f7f6, which lose, so White won
# all games. It finds c3d2 from 150,000 on. In 45 positions against 12,000,000 nodes a picked move
# lost 38 cp on average with 10,000 nodes, 14 with 100,000, 19 with 300,000 and 17 with 1,000,000.
VARY_NODES = 500000     # at most, about 0.25 s
VARY_SHARE = 100000     # and what a game adds to the nodes for each ply, which its positions share:
VARY_GAMES = 20         # a ply has as many positions as games at most. Fewer games count as this many
VARY_LINES = 6
FAULTS = ("Engine failure", "Illegal move")     # such a game says nothing about the position
FEW_GAMES = 20          # a move with fewer different games is not compared: its score is mostly luck
# How far apart the best and another of 2 to 6 equal moves are in 5 % of all comparisons, in
# standard errors of one difference: Tukey's range, q(0.05, k, inf) / sqrt(2). With 1.96 for all,
# one of six equal moves would be called worse than the best in 37 % of them.
APART = {2: 1.960, 3: 2.344, 4: 2.569, 5: 2.728, 6: 2.850}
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


def broke(e):
    """The reason of a failed engine in words: "[Errno 32] Broken pipe" says nothing to a player."""
    return f"Engine failure ({'the engine stopped unexpectedly' if isinstance(e, OSError) else e})"


def good_moves(p, fen, moves, go, window):
    """The moves that score within window centipawns of the best."""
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
        return [best[2] if best else (w[1:] or [""])[0]]
    return [u for _, (kind, s, u) in sorted(lines.items()) if kind == "cp" and s >= best[1] - window]


def vary_one(job):
    """(key, the good moves, None) for one position of the varied plies, no moves if the game
    is over there; or (key, [], what is wrong) if the engine fails twice or gives no legal move."""
    game = td.Game(job["fen"])
    for u in job["moves"]:
        game.push_uci(u)
    if game.status() or insufficient(game.pos):
        return job["key"], [], None
    p = player(job["slot"], job["spec"])
    for _ in range(2):      # many games wait for this one search
        try:
            p.new_game()    # the same moves whichever worker searches
            moves = good_moves(p, job["fen"], job["moves"], job["go"], job["window"])
            legal = {td.move_uci(m) for m, _ in game.pos.legal_children()}
            if bad := [u for u in moves if u not in legal]:
                return job["key"], [], f"Illegal move {bad[0] or '(none)'}"
            return job["key"], moves, None
        except (RuntimeError, OSError) as e:
            p.restart()
            wrong = broke(e)
    return job["key"], [], wrong


def play_one(job):
    """One game: {a_white, moves, san, result, why, opening, end}. sides[0] is engine A. It begins
    with the moves in job["start"]; those in job["before"] led to the position. The engines and the
    referee know them, because they count for threefold repetition, but they are not in moves.
    opening and end are the positions after job["start"] and after the last move."""
    a_white = job["a_white"]
    specs = job["sides"]
    ps = [player(i, specs[i]) for i in (0, 1)]
    by_color = ps if a_white else ps[::-1]
    spec_of = specs if a_white else specs[::-1]
    game, before = td.Game(job["fen"]), list(job["before"])
    for u in before:
        game.push_uci(u)
    moves, sans, clock, opening = [], [], job["clock"], ""
    left = [clock[0], clock[0]] if clock else None

    def end(result, why):
        return {"a_white": a_white, "moves": moves, "san": sans, "result": result, "why": why,
                "opening": opening, "end": game.pos.fen()}

    for p in ps:
        try:
            p.new_game()
        except (RuntimeError, OSError):
            p.restart()
    while True:
        if len(moves) == len(job["start"]):
            opening = game.pos.fen()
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
            if len(moves) < len(job["start"]):
                u = job["start"][len(moves)]
            else:
                go, wait = spec["go"], spec["wait"]
                if clock:
                    w, b = (max(1, int(t * 1000)) for t in left)
                    inc = int(clock[1] * 1000)
                    go = f"{go} wtime {w} btime {b} winc {inc} binc {inc}"
                    wait = left[side] + 10
                t0 = time.perf_counter()
                u, _ = p.bestmove(job["fen"], before + moves, go, wait)
                if clock:
                    left[side] -= time.perf_counter() - t0
                    if left[side] < 0:
                        return end(loss, "Time forfeit")
                    left[side] += clock[1]
        except (RuntimeError, OSError) as e:
            p.restart()
            return end(loss, broke(e))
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
    1.96 * sigma / sqrt(n) says +-0 after two wins. distinct: how many different games these are
    worth (Tally.effective). From one position the engine repeats itself, and a repeated game says
    nothing new about it."""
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
        self.wdl, self.lines = [0, 0, 0], collections.Counter()

    def add(self, outcome, line):
        self.wdl[outcome] += 1
        self.lines[line] += 1

    @property
    def effective(self):
        """How many different games these are worth (Kish): the number of the lines if all came
        equally often. One game 900 times and 30 others once are worth 1, not 31."""
        n = sum(self.wdl)
        return n * n / sum(c * c for c in self.lines.values()) if n else 0

    def margin(self):
        return margin(*self.wdl, self.effective)


class Simulation:
    tries = ()      # the moves to compare

    def __init__(self, fen, sides, clock, games, vary, window, workers, swap, seed=None, root=None, before=(), tries=()):
        """The games begin at fen; the moves before led there from root. tries: moves to compare, as
        (uci, san); game i begins with move i % len(tries), so they are equal after a stop too."""
        self.fen, self.total, self.swap = fen, games, swap
        self.root, self.before, self.date = root or fen, tuple(before), time.strftime("%Y.%m.%d")
        self.workers = workers
        seed = random.randrange(1 << 30) if seed is None else seed
        self.vary, self.window, self.rng = vary, window, random.Random(seed)
        self.jobs = [{"fen": self.root, "before": self.before, "sides": sides, "clock": clock,
                      "start": [tries[i % len(tries)][0]] if tries else [], "a_white": not (swap and i // (len(tries) or 1) % 2)}
                     for i in range(games)]
        self.tries, self.tried = tuple(tries), {u: Tally() for u, _ in tries}
        self.ply = 0            # of the varied ones, the one that is searched now
        self.t_games = None     # when the games began
        self.games, self.error = [], None
        self.white, self.a, self.why, self.plies = Tally(), Tally(), {}, 0
        self.known = {}         # last position -> number of the line, the same for equal games
        self.starts = set()     # the positions after the varied plies
        self.faults, self.fault = 0, None
        self.lock = threading.Lock()
        self.t0, self.t1 = time.monotonic(), None
        self.stopping = threading.Event()
        # spawn: the server has threads, and a fork would copy their locks
        self.pool = multiprocessing.get_context("spawn").Pool(workers, quiet)
        self.first = list(self.pool._pool)      # Pool puts a new worker in the place of a dead one and says nothing
        threading.Thread(target=self.run, daemon=True).start()

    def results(self, work, jobs):
        """What the workers make of the jobs, as it comes; it ends early after stop()"""
        it, left = self.pool.imap_unordered(work, jobs), len(jobs)
        while left and not self.stopping.is_set():
            if any(p.exitcode is not None for p in self.first):     # its result never comes
                raise RuntimeError("one of its processes was ended from outside. The finished games are kept.")
            try:
                r = it.next(timeout=0.2)
            except multiprocessing.TimeoutError:
                continue
            left -= 1
            yield r

    def openings(self):
        """The first plies of every game, one ply after the other: search each position that
        some game has reached, then let every game pick one of its good moves. A move that is
        compared comes before these plies."""
        black = self.fen.split()[1] == "b"
        live = self.jobs
        for ply in range(self.vary):
            at, self.ply = {}, ply + 1
            for j in live:
                white = (len(j["start"]) % 2 == 0) != black
                slot = 0 if white == j["a_white"] else 1        # as in play_one: sides[0] is A
                at.setdefault((slot, tuple(j["start"])), []).append(j)
            if not at:
                return
            share = min(VARY_NODES, VARY_SHARE * max(len(self.jobs), VARY_GAMES) // len(at))
            tasks = []
            for slot, moves in at:
                spec = self.jobs[0]["sides"][slot]
                # the lines share the nodes, so a side with few would be weaker here than in its games
                nodes = min(share, spec["nodes"] * VARY_LINES if spec["nodes"] else share)
                tasks.append({"key": (slot, moves), "slot": slot, "spec": spec, "fen": self.root, "moves": self.before + moves,
                              "window": self.window, "go": f"go nodes {nodes}{spec['vary']}"})
            good = {key: (moves, wrong) for key, moves, wrong in self.results(vary_one, tasks)}
            if self.stopping.is_set():
                return
            live, failed = [], set()
            for key, jobs in at.items():        # in this order, whichever worker was faster
                moves, wrong = good[key]
                for j in jobs:
                    if wrong:
                        failed.add(id(j))
                        self.faults, self.fault = self.faults + 1, wrong
                    elif moves:
                        j["start"].append(self.rng.choice(moves))
                        live.append(j)
            self.jobs = [j for j in self.jobs if id(j) not in failed]
            if self.faults > len(self.jobs):        # one bad position does not stop the other games
                raise RuntimeError(f"the engine fails too often: {self.fault}")

    def run(self):
        try:
            self.openings()
            if not self.stopping.is_set():
                self.t_games = time.monotonic()
                for g in self.results(play_one, self.jobs):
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
        k, end, opening = OUTCOME[g["result"]], g.pop("end"), g.pop("opening")
        with self.lock:
            # games that only change the order of some moves end in one position, move number
            # included: 300 games at 200 nodes had 104 lists of moves, but 33 really different games
            g["line"] = self.known.setdefault((end, k), len(self.known))
            self.starts.add(opening)
            self.games.append(g)
            self.white.add(k, g["line"])
            self.a.add(k if g["a_white"] else 2 - k, g["line"])
            if self.tries:
                self.tried[g["moves"][0]].add(k, g["line"])
            self.why.setdefault(g["why"], [0, 0, 0])[k] += 1
            self.plies += len(g["moves"])

    def compare(self):
        """The moves that are compared, the best one for the side to move first. behind: this one
        is worse than the best, and that is no luck. Only moves with enough different games are
        judged; the others come last."""
        sign = -1 if self.fen.split()[1] == "b" else 1
        rows = [{"uci": u, "san": s, "wdl": list(t.wdl), "distinct": len(t.lines), "effective": t.effective,
                 "margin": t.margin(), "judged": t.effective >= FEW_GAMES, "behind": False}
                for u, s in self.tries for t in (self.tried[u],)]

        def score(r):
            w, d, l = r["wdl"]
            return sign * (w + d / 2) / ((w + d + l) or 1)
        rows.sort(key=lambda r: (not r["judged"], not r["distinct"], -score(r)))
        judged = [r for r in rows if r["judged"]]
        for r in judged[1:]:
            # margin() is the longer side of each interval, so this errs towards "not clear"
            sure = APART[len(judged)] / 1.96 * math.hypot(judged[0]["margin"], r["margin"])
            r["behind"] = score(judged[0]) - score(r) > sure
        return rows

    def stop(self):
        self.stopping.set()

    @property
    def running(self):
        return self.t1 is None

    def summary(self):
        with self.lock:
            n = len(self.games)
            now, left = self.t1 or time.monotonic(), self.total - n - self.faults
            played = now - (self.t_games or now)
            # the first games to end are the short ones, so a rate from them alone is too good
            ready = n >= min(2 * self.workers, self.total) and n
            return {"running": self.running, "error": self.error, "done": n, "total": self.total, "fen": self.fen,
                    "seconds": now - self.t0, "eta": played / n * left if ready and self.running else None,
                    "played": played, "ply": self.ply, "playing": self.t_games is not None,
                    "white": list(self.white.wdl), "a": list(self.a.wdl),
                    "white_margin": self.white.margin(), "a_margin": self.a.margin(),
                    "why": [[k, list(v)] for k, v in sorted(self.why.items(), key=lambda x: -sum(x[1]))],
                    "plies": self.plies / n if n else 0, "distinct": len(self.known),
                    "effective": self.white.effective, "starts": len(self.starts), "workers": self.workers,
                    "faults": self.faults, "fault": self.fault, "tries": self.compare()}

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
        rows = [{"uci": u, "san": s, "wdl": t.wdl, "distinct": len(t.lines), "effective": t.effective, "margin": t.margin()}
                for (u, s), t in sorted(table.items(), key=lambda x: -sum(x[1].wdl))]
        listed = [{"id": i, "result": games[i]["result"], "why": games[i]["why"], "plies": len(games[i]["moves"]),
                   "a_white": games[i]["a_white"], "line": games[i]["san"][k:k + 6]} for i in found[skip:skip + count]]
        return {"n": n, "next": rows, "found": len(found), "skip": skip, "games": listed}

    def heads(self, g, names, clock):
        """The PGN headers of a game"""
        w, b = names if g["a_white"] else names[::-1]
        return {"Event": "Simulation", "Date": self.date, "White": w, "Black": b, "Result": g["result"],
                "Termination": g["why"], **({"TimeControl": f"{clock[0]:g}+{clock[1]:g}"} if clock else {})}

    def pgn(self, names, clock, sans):
        """All games as PGN text, from the root on; sans: the moves before in chess notation."""
        with self.lock:
            games = list(self.games)
        out = []
        for i, g in enumerate(games, 1):
            out.append(pgn.write_game({**self.heads(g, names, clock), "Round": i}, self.root,
                                      self.before + g["moves"], (*sans, *g["san"])))
        return "\n".join(out)


class Kept:
    """The last simulations, newest first, each with what the page wants to know about it."""

    def __init__(self):
        self.runs = []          # (id, simulation, about)
        self.lock = threading.Lock()
        self.count = itertools.count(int(time.time()))      # a new server does not use an old number again

    def add(self, sim, about):
        with self.lock:
            self.trim([(next(self.count), sim, about)] + [r for r in self.runs if r[1].games])

    def trim(self, runs):
        """The oldest go when there are too many; games that are only planned do not count."""
        while len(runs) > 1 and (len(runs) > KEEP_RUNS or sum(len(r[1].games) for r in runs) > KEEP_GAMES):
            runs = runs[:-1]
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
        with self.lock:
            self.trim(self.runs)
        return [{**sim.summary(), **about, "id": i} for i, sim, about in self.runs]
