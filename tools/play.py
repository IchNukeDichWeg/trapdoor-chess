"""tools/play.py -- play against the engine, analyse and simulate in a browser, on this machine.

    python3 tools/play.py [--port 8765] [--engine build/trapdoor] [--no-open]

It opens http://127.0.0.1:8765 in the browser if it runs in a terminal. The pages are in
tools/web. The oracle (oracle/trapdoor.py) referees, as in tools/match.py: a page only
proposes moves, and the engine only answers.
The server listens on 127.0.0.1 only, keeps one game, one analysis and one simulation at a
time, and forgets them when it ends.
"""

import argparse
import collections
import errno
import glob
import http.server
import json
import math
import multiprocessing.resource_tracker
import os
import random
import re
import signal
import subprocess
import sys
import threading
import time
import traceback
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import trapdoor as td  # noqa: E402
import pgn  # noqa: E402
from match import insufficient  # noqa: E402
from simulate import Kept, Simulation  # noqa: E402

WEB = os.path.join(ROOT, "tools", "web")
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".txt": "text/plain",
         ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
         ".webmanifest": "application/manifest+json"}
# everything comes from this server; styles set by a script (el.style) work, style="" in HTML does not
CSP = ("default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none';"
       " frame-ancestors 'none'")
CORES = os.cpu_count() or 1
MAX_HASH = 4096
MAX_BODY = 8 << 20
MAX_PLIES = 2000    # of one game: the longest known game of chess has 538
HANG = 5            # seconds an engine has to end its search after "stop" before it is killed
UNSEEN = 90         # an endless analysis stops when no page asked for it for this many seconds;
                    # browsers let a hidden page ask only once a minute
INFO = re.compile(r"info depth (\d+)(?: multipv (\d+))? score (cp|mate) (-?\d+)(?: wdl (\d+) (\d+) (\d+))?"
                  r" nodes (\d+) nps (\d+) time (\d+) pv (.*)")


# what the engine says about a FEN, in words for the page
PLAIN = {
    "FEN needs 8 ranks of 8 squares": "Every one of the 8 ranks in a FEN needs 8 squares.",
    "FEN rank longer than 8 squares": "A rank in this FEN has more than 8 squares.",
    "bad FEN placement": "This FEN has a character that does not belong in it. Pieces are K Q R B N P and k q r b n p, "
                         "empty squares 1 to 8.",
    "bad FEN castling field": "The castling part of this FEN is wrong. It is KQkq, a part of that, or -.",
    "bad FEN e.p. field": "The en passant square of this FEN is wrong. Write - if there is none.",
    "FEN e.p. square does not follow a double step": "The en passant square of this FEN does not fit the pawns. "
                                                     "Write - if there is none.",
    "FEN halfmove clock must be 0..9999": "The fifth part of a FEN, the half-moves since a capture or a pawn move, "
                                          "is a number from 0 to 9999.",
    "FEN fullmove number must be 1..9999": "The move number must be from 1 to 9999.",
    "FEN needs exactly one king per side": "Each side needs exactly one king.",
    "FEN has more pieces than promotions can make": "One side has more pieces than a game can give it.",
    "FEN has a pawn on rank 1 or 8": "A pawn cannot stand on rank 1 or 8.",
    "fullmove > 12 means the floor has dropped, but there are pieces on the rim":
        "From move 13 on the rim has dropped, so no piece can stand on it. Move the pieces to b2 to g7, "
        "or set a move number up to 12.",
    "FEN side not to move is in check": "The side that is not to move is in check. Change the side to move or the position.",
}


def number(value, low, high, default=None, kind=int):
    """value as a number between low and high; default if the page left it empty."""
    if value in (None, ""):
        return default
    try:
        if isinstance(value, bool):         # int(True) is 1
            raise TypeError
        value = kind(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"Enter a number instead of {str(value)[:40]!r}.") from None
    if not low <= value <= high:
        raise ValueError(f"{str(value)[:20]} is out of range. Enter a number from {low:,.15g} to {high:,.15g}.")
    return value


def moves_of(req):
    """The moves in a request, as a list of texts; walk() decides whether they are legal."""
    moves = req.get("moves") or []
    if not isinstance(moves, list) or not all(isinstance(m, str) for m in moves):
        raise ValueError("moves is not a list of moves like e2e4")
    return moves


def parse(data):
    """The JSON object in data. Python also reads NaN and Infinity, and makes 1e999 infinite;
    no page could read them in an answer."""
    def finite(text):
        if not math.isfinite(x := float(text)):
            raise ValueError(f"Enter a number instead of {text[:20]}.")
        return x
    try:
        req = json.loads(data or b"{}", parse_constant=finite, parse_float=finite)
    except RecursionError:
        raise ValueError("too deep") from None
    if not isinstance(req, dict):
        raise ValueError("not an object")
    return req


class Unread(ValueError):
    """A text that could not be read. problem says where, as read_tree of pgn.py does, or None."""

    def __init__(self, text, problem=None):
        super().__init__(text)
        self.problem = problem


# ---- the engine -------------------------------------------------------------------------

class Engine:
    """One UCI process. search() blocks; stop() ends it from another thread."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()        # one search at a time
        self.gate = threading.Lock()        # go and stop must not cross
        self.proc, self.set, self.going = None, {}, False
        self.count, self.closed = 0, False      # searches so far; the server ends

    def start(self):
        self.proc = subprocess.Popen([self.path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     text=True, bufsize=1, cwd=ROOT)
        if self.closed:         # end() may have come before the line above
            self.proc.kill()
            raise RuntimeError("the server ends")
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
            raise RuntimeError("The engine stopped unexpectedly. Try again.")
        return line.strip()

    def sync(self):
        """Wait until the engine did everything; an error line of its becomes a ValueError."""
        self.send("isready")
        error = None
        while (line := self.read()) != "readyok":
            if line.startswith("info string error"):
                error = error or line[len("info string error "):]
        if error:
            raise ValueError(PLAIN.get(error, error))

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
                self.count += 1
            try:
                while True:
                    line = self.read()
                    if line.startswith("bestmove"):
                        if len(line.split()) < 2:
                            raise RuntimeError("The engine gave no move. Try again.")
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
            again = cancel.is_set()
            cancel.set()
            if self.going and not again:
                try:
                    self.send("stop")
                except OSError:
                    pass
                dog = threading.Timer(HANG, self.kill_hung, (self.count,))
                dog.daemon = True
                dog.start()

    def kill_hung(self, count):
        """The next search would wait for ever for an engine that does not stop."""
        with self.gate:
            if self.going and self.count == count:
                self.proc.kill()

    def close(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            for pipe in (self.proc.stdin, self.proc.stdout):
                try:
                    pipe.close()        # writes what is left: a broken pipe if the engine crashed
                except OSError:
                    pass
            self.proc = None

    def end(self):
        """The server ends: no engine from now on."""
        self.closed = True
        if proc := self.proc:
            proc.kill()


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
        self.nets = {"built-in net": "<builtin>", "no net": "<empty>"}
        for path in sorted(glob.glob(os.path.join(ROOT, "nets", "*.nnue"))):
            self.nets[os.path.basename(path)] = path
        try:
            p = subprocess.run([engine], input="uci\nquit\n", capture_output=True, text=True, timeout=30)
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            raise RuntimeError(f"{engine} does not run: {e}") from None
        if "uciok" not in p.stdout.split():
            raise RuntimeError(f"{engine} is not a UCI engine")
        self.name = next((l[8:] for l in p.stdout.splitlines() if l.startswith("id name ")), "engine")
        self.checker = Engine(engine)
        self.checked = collections.OrderedDict()
        self.lines = collections.OrderedDict()      # (fen, moves) -> (position, keys, san)
        self.guard = threading.Lock()

    def options(self, req, **more):
        """The UCI options in a request, checked."""
        net = req.get("net") or "built-in net"
        if not isinstance(net, str) or net not in self.nets:
            raise ValueError(f"The net {str(net)[:40]} is not there. Choose another one.")
        return {"EvalFile": self.nets[net], "Hash": number(req.get("hash"), 1, MAX_HASH, 64),
                "Threads": number(req.get("threads"), 1, min(128, CORES), 1), **more}

    def fen(self, text):
        """The position in text as the engine takes it; ValueError if no game can reach it."""
        text = td.START_FEN if text in (None, "") else text
        if not isinstance(text, str) or len(text) > 300:
            raise ValueError("This is not a FEN.")
        text = " ".join(text.split()) or td.START_FEN
        if not (text.isascii() and text.isprintable()):
            raise ValueError("A FEN has only plain letters, digits and signs.")
        if fen := self.checked.get(text):
            return fen
        fields = text.split()
        if len(fields) < 2 or fields[0].count("/") != 7 or fields[1] not in "wb":
            raise ValueError("This is not a complete FEN. It needs 8 ranks and the side to move (w or b).")
        # chess.com adds its rules after the move number, and some programs leave the clocks out
        fields = (fields + ["-", "-", "0", "1"][len(fields) - 2:])[:6] if len(fields) < 6 else fields[:6]
        with self.checker.lock:
            try:
                self.checker.ready({})
                self.checker.position(" ".join(fields), [])
            except (OSError, RuntimeError):
                self.checker.close()
                raise ValueError("The engine stopped at this position. Try another one.") from None
        try:
            fen = td.Position(" ".join(fields)).fen()
        except (ValueError, IndexError) as e:
            raise ValueError(f"This is not a position the engine can use: {e}.") from None
        with self.guard:
            self.checked[text] = fen
            while len(self.checked) > 500:
                self.checked.popitem(last=False)
        return fen

    def walk(self, fen, moves):
        """(position, keys, san) after moves; ValueError at an illegal move. The guard is held only
        for the table: a long game that somebody opens must not stop the clocks of another page."""
        moves = tuple(moves)
        if len(moves) > MAX_PLIES:
            raise ValueError(f"A game can have {MAX_PLIES // 2} moves here at most.")
        for k in range(len(moves), -1, -1):
            if at := self.lines.get((fen, moves[:k])):
                break
        else:
            pos = td.Position(fen)
            at = (pos, (pos.rep_key(),), ())
        for i in range(k, len(moves)):
            pos, keys, sans = at
            if self.over(at):
                raise ValueError("The game is already over.")
            hit = pgn.find(pos, moves[i])
            if not hit or td.move_uci(hit[0]) != moves[i]:      # find() takes chess notation too
                raise ValueError(f"{moves[i][:12]} is not a legal move here.")
            m, child = hit
            at = (child, keys + (child.rep_key(),), sans + (pgn.san(pos, m, child=child),))
            with self.guard:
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
        check = td.sq_name(pos.king_sq(pos.turn)) if (not st or st[1] == "Checkmate") and pos.in_check() else None
        return {"board": board, "turn": "w" if pos.turn == td.WHITE else "b", "start": fen, "moves": list(moves),
                "san": list(sans), "legal": [] if st else [td.move_uci(m) for m in pos.legal_moves()],
                "countdown": pos.countdown, "dropped": pos.dropped, "check": check, "fen": pos.fen(),
                "number": pos.fullmove, "result": st[0] if st else None, "termination": st[1] if st else None}

    def line(self, fen, moves, pv):
        """(pv, pv in chess notation), up to the end of the game: the engine may look past a draw."""
        while True:
            try:
                return pv, list(self.walk(fen, [*moves, *pv])[2][len(moves):])
            except ValueError:
                if not pv:
                    raise
                pv = pv[:-1]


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


# The levels of the Play page: the limit of a search, how many of its moves get a random error,
# and the size of that error (its standard deviation in centipawns). Without it a level played the
# same game again and again. The error costs little time but much strength where the search is good
# (3 lines at 100,000 nodes: about 300 Elo), so from level 5 on it is small and only in the first
# moves, which get the nodes for all their lines. docs/results.md has the steps between the levels.
Level = collections.namedtuple("Level", "nodes error lines")
LEVELS = {1: Level(None, 550, 256), 2: Level(None, 280, 256), 3: Level(None, 130, 256), 4: Level(None, 60, 256),
          5: Level(200, 20, 4), 6: Level(500, 20, 4), 7: Level(1500, 15, 4), 8: Level(5000, 12, 4),
          9: Level(20000, 10, 4), 10: Level(100000, 8, 4)}
VARIED = 8              # the moves of levels 5 to 10 that vary
MATE = 3000             # a mate counts as so many centipawns


def plan(level, played):
    """(go words, lines, error) for the next move of a level that has played so many moves."""
    nodes, error, lines = LEVELS[level]
    if nodes is None:
        return " depth 1", lines, error
    return (f" nodes {nodes * lines}", lines, error) if played < VARIED else (f" nodes {nodes}", 1, 0)


def note(seen, k):
    """Keep the lines of the last depth only, as move -> info line: a move that dropped out of the
    best ones still had its old score, often a better one than theirs."""
    if k[2] in (None, "1"):
        seen.clear()
    seen[k[11].split()[0]] = k


def choose(seen, error, rng):
    """The move whose score is the best after a random error, or None. seen: from note()"""
    def score(u):
        kind, x = seen[u][3], int(seen[u][4])
        return (max(-MATE, min(MATE, x)) if kind == "cp" else MATE if x > 0 else -MATE) + rng.gauss(0, error)
    return max(seen, key=score, default=None)


def pace(at, ms):
    """The go words for ms milliseconds. With one legal move the engine answers a movetime at once,
    at depth 1, which is right in a game. But where a score is wanted that one is a guess, and the
    move before gets the blame: a good check was a blunder in the review. Nodes have no such rule;
    2,000 for each millisecond take less than that time here."""
    return f" nodes {2000 * ms}" if len(at[0].legal_children()) == 1 else f" movetime {ms}"


def time_control(req):
    """(base, increment) in seconds, or None"""
    if not req:
        return None
    if not isinstance(req, dict):
        raise ValueError("a clock has a base and an increment")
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
        self.at = 0
        self.new({})

    def new(self, req):
        fen = self.lab.fen(req.get("fen"))
        moves = moves_of(req)
        self.lab.walk(fen, moves)
        options = self.lab.options(req, MultiPV=1, UCI_ShowWDL="true")
        if req.get("color") not in ("w", "b", "", None):
            raise ValueError("the color is w or b")
        you, engine = time_control(req.get("clock")), None
        if you:
            engine = time_control(req.get("engine_clock")) or you
        level = number(req.get("level"), 1, len(LEVELS))
        handicap = "" if level else limits(req)
        movetime = number(req.get("movetime"), 10, 600000, None if you or handicap or level else 1000)
        with self.lock:
            self.halt()
            self.id = str(time.time_ns())   # a page names the game it means, see act()
            self.fen, self.moves, self.options = fen, moves, options
            self.you = "b" if req.get("color") == "b" else "w"
            self.handicap, self.movetime, self.level = handicap, movetime, level
            self.clock = {"w": you, "b": engine} if self.you == "w" else {"w": engine, "b": you}
            self.left = {c: tc[0] for c, tc in self.clock.items()} if you else None
            self.first = len(moves)     # the game begins here; nobody takes back more
            self.before = []            # the clocks at the start of every turn since then
            self.begun = self.left and dict(self.left)      # and of this turn
            self.scores = [None] * len(moves)
            self.forced, self.error, self.paused, self.fresh = None, None, False, True
            self.settings = {k: req.get(k) for k in ("color", "clock", "engine_clock", "movetime", "level", "nodes", "depth",
                                                     "net", "threads", "hash")}
            for k, tc in (("clock", you), ("engine_clock", engine)):
                if req.get(k):
                    self.settings[k] = tc and {"base": tc[0], "inc": tc[1]}
            self.since = time.monotonic()
            self.go_on()

    def halt(self):
        self.engine.stop(self.cancel)
        self.cancel = threading.Event()

    # the clocks -----------------------------------------------------------------------
    def turn(self):
        return "w" if self.lab.walk(self.fen, self.moves)[0].turn == td.WHITE else "b"

    def ticking(self):
        """Both first moves are free, as on chess sites. A crash of the engine costs nobody time.
        time.monotonic() stands still while the computer sleeps, on macOS and Linux: closing the
        lid does not cost the game."""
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
                # before the drop a lone king can still win: the other one may fall
                pos = self.lab.walk(self.fen, self.moves)[0]
                if pos.dropped and not any(pos.bb[1 - pos.turn][:td.KING]):
                    self.forced = ("1/2-1/2", "Time forfeit against a lone king")
                self.halt()

    # the moves ------------------------------------------------------------------------
    def push(self, uci, score=None):
        self.lab.walk(self.fen, self.moves + [uci])     # ValueError if it is illegal
        t = self.turn()
        self.before.append(self.begun)
        if self.ticking():
            self.left[t] += self.clock[t][1] - self.spent()
        self.moves.append(uci)
        self.scores.append(score)
        self.begun = self.left and dict(self.left)
        self.since = time.monotonic()

    def go_on(self):
        """Start the engine if it is its move."""
        if not self.over() and self.turn() != self.you:
            threading.Thread(target=self.think, args=(self.cancel,), daemon=True).start()

    def think(self, cancel):
        with self.lock:
            if cancel.is_set():
                return
            options, error = self.options, 0
            go = "go" + self.handicap
            if self.level:
                words, lines, error = plan(self.level, (len(self.moves) - self.first) // 2)
                go, options = "go" + words, {**options, "MultiPV": lines}
            if self.left:
                ms = {c: max(1, int((t - (self.spent() if c == self.turn() else 0)) * 1000)) for c, t in self.left.items()}
                go += f" wtime {ms['w']} btime {ms['b']} winc {int(self.clock['w'][1] * 1000)}" \
                      f" binc {int(self.clock['b'][1] * 1000)}"
            elif self.movetime:
                go += f" movetime {self.movetime}"
            fen, moves, white = self.fen, list(self.moves), self.turn() == "w"
            fresh, self.fresh = self.fresh, False
        seen, last = {}, None

        def on_line(k):
            nonlocal last
            note(seen, k)
            last = k
        try:
            best = self.engine.search(options, fen, moves, go, on_line, cancel, fresh)
            if error and seen and best:
                best = choose(seen, error, random)
                last = seen[best]
            with self.lock:
                if best is None or cancel.is_set():
                    return
                self.flag()
                if not self.over():
                    self.push(best, last and report(last, white))
        except Exception as e:      # whatever it is: without an answer the game would hang
            with self.lock:
                if not cancel.is_set():
                    self.error = str(e) or type(e).__name__

    def act(self, what, req):
        with self.lock:
            # another tab may have gone on, or the server was started again
            if req.get("game") not in (None, self.id) or req.get("ply") not in (None, len(self.moves)):
                raise ValueError("the game went on without this page, here it is now")
            self.flag()
            if what == "move":
                if self.over() or self.paused or self.turn() != self.you:
                    raise ValueError("It is not your move.")
                self.push(str(req.get("uci"))[:12])
                self.go_on()
            elif what == "undo":
                sides = [self.lab.walk(self.fen, self.moves[:k])[0].turn for k in range(self.first, len(self.moves))]
                mine = td.WHITE if self.you == "w" else td.BLACK
                back = [self.first + i for i, s in enumerate(sides) if s == mine]
                if back:
                    self.halt()
                    n = back[-1]
                    if self.left:
                        self.begun = self.before[n - self.first]
                        self.left = dict(self.begun)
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
                    self.go_on()
                elif self.left and not self.over() and not self.error:
                    self.bank()
                    self.paused = True
                    if self.turn() != self.you:     # it begins its move again when the game goes on
                        self.halt()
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
            # the page drops an answer that is older than the one it has; the time of day may jump back
            self.at = max(time.time(), self.at + 1e-5)
            out.update(at=self.at, id=self.id, you=self.you, clocks=clocks, ticking=t if self.ticking() else None, paused=self.paused,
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
            except Exception as e:
                job["error"] = str(e) or type(e).__name__
            finally:
                job["running"] = False
        threading.Thread(target=run, daemon=True).start()

    def live(self, req):
        fen, moves = self.lab.fen(req.get("fen")), moves_of(req)
        at = self.lab.walk(fen, moves)
        options = self.lab.options(req, MultiPV=number(req.get("multipv"), 1, 20, 1), UCI_ShowWDL="true")
        go = "go" + limits(req)
        if (ms := number(req.get("movetime"), 10, 86400000)) is not None:
            one = pace(at, ms)
            if "nodes" in one and "nodes" in go:        # both limits are nodes now: the smaller one counts
                most = min(int(go.split()[2]), 2000 * ms)
                go, one = re.sub(r"nodes \d+", f"nodes {most}", go), ""
            go += one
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
        fen, moves = self.lab.fen(req.get("fen")), moves_of(req)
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
                best = self.engine.search(options, fen, moves[:n], "go" + pace(at, ms),
                                          lambda k: last.update(report(k, white)), cancel, n == 0)
                if best is None or cancel.is_set():
                    return
                if not last:
                    raise RuntimeError("The engine gave no score. Start the review again.")
                w, d, _ = last["wdl"]
                pv, san = self.lab.line(fen, moves[:n], last["pv"][:8])
                job["points"].append({"kind": last["kind"], "score": last["score"], "share": (w + d / 2) / 1000,
                                      "depth": last["depth"], "best": best,
                                      "pv": pv, "san": san})
        self.begin(job, work)

    def state(self):
        self.seen = time.monotonic()
        job = self.job
        out = {k: job.get(k) for k in ("kind", "id", "running", "error")}
        if job["kind"] == "live":
            out["lines"] = []
            for _, l in sorted(dict(job["lines"]).items()):
                pv, san = self.lab.line(job["fen"], job["moves"], l["pv"][:14])
                out["lines"].append({**l, "pv": pv, "san": san})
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
        moves, root = moves_of(req), self.lab.fen(req.get("fen"))
        at = self.lab.walk(root, moves)
        if self.lab.over(at):
            raise ValueError("The game is already over in this position. Choose another one.")
        fen = at[0].fen()
        clock = time_control(req.get("clock"))
        ms = None if clock else number(req.get("movetime"), 1, 60000)
        base = f" movetime {ms}" if ms else ""
        sides, names = [], []
        for who in ("a", "b"):
            r = req.get(who) or {}
            if not isinstance(r, dict):
                raise ValueError(f"{who} is not a set of options")
            name = r.get("engine") or "this version"
            if not isinstance(name, str) or name not in self.lab.engines:
                raise ValueError(f"The engine version {str(name)[:40]} is not there. Choose another one.")
            opts = self.lab.options({**r, "hash": r.get("hash") or 16})
            go = "go" + limits(r) + base
            if go == "go" and not clock:
                raise ValueError("Choose a time, or set positions per move or a depth for both engines.")
            # a handicap holds in the varied plies too: the nodes here, the depth in vary
            nodes, vary = number(r.get("nodes"), 1, 10**12), limits({"depth": r.get("depth")})
            # a search without a clock may take long
            wait = number(req.get("movetime"), 1, 60000, 0) / 1000 + 10 if base else 3600
            sides.append({"path": self.lab.engines[name], "options": list(opts.items()), "go": go,
                          "nodes": nodes, "vary": vary, "wait": wait})
            net = r.get("net") or "built-in net"
            handicap = [text.format(int(r[k])) for k, text in (("nodes", "{:,} positions per move"), ("depth", "depth {}")) if r.get(k)]
            names.append(", ".join([name] + [net] * (net != "built-in net") + handicap))
        tries = self.tries(req, root, moves)
        games = number(req.get("games"), 1, 20000 // (len(tries) or 1), 200) * (len(tries) or 1)      # for each move
        vary = number(req.get("vary"), 0, 40, 4)
        window = number(req.get("window"), 0, 1000, 40)
        workers = min(number(req.get("workers"), 1, CORES, max(1, CORES // 4)), games)
        with self.lock:
            if self.sim and self.sim.running:
                raise ValueError("A simulation is running. Stop it first.")
            # Ctrl-C and SIGHUP are for the server. A worker ignores them, but only once it has
            # started, so this thread holds them back, and its processes inherit that. Twice: the
            # start of the tracker process lets SIGINT through again.
            mine = {signal.SIGINT, signal.SIGHUP}
            old = signal.pthread_sigmask(signal.SIG_BLOCK, mine)
            multiprocessing.resource_tracker.ensure_running()
            signal.pthread_sigmask(signal.SIG_BLOCK, mine)
            try:
                sim = Simulation(fen, sides, clock, games, vary, window, workers, sides[0] != sides[1],
                                 root=root, before=moves, tries=tries)
            finally:
                signal.pthread_sigmask(signal.SIG_SETMASK, old)
            self.sim = sim
            self.kept.add(sim, {"names": names, "same": not sim.swap, "root": root, "moves": moves, "line": list(at[2]),
                                "clock": clock, "movetime": ms, "vary": vary, "window": window})

    def tries(self, req, root, moves):
        """The moves to compare, as (uci, san)."""
        tries = moves_of({"moves": req.get("tries")})
        if tries and not (2 <= len(tries) <= 6 and len(set(tries)) == len(tries)):
            raise ValueError("Choose 2 to 6 different moves to compare.")
        out = []
        for u in tries:
            at = self.lab.walk(root, [*moves, u])
            if self.lab.over(at):
                raise ValueError(f"{at[2][-1]} ends the game at once, so there is nothing to simulate. Take it out.")
            out.append((u, at[2][-1]))
        return out

    def stop(self, req):
        """Stop the run that the page names: another page may have begun a new one meanwhile."""
        if self.sim:
            (self.kept.pick(req["run"])[0] if req.get("run") else self.sim).stop()

    def forget(self, req):
        with self.lock:
            self.kept.forget(req.get("run"))
            if self.sim and not self.sim.running and all(sim is not self.sim for _, sim, _ in self.kept.runs):
                self.sim = None         # its games take memory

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
        """A FEN, a PGN with any number of games, or a UCI position line. The places of the problems
        in the first game are places in the whole text."""
        if one := req.get("game"):          # a game of a file that was opened before
            return {"games": [read_game(one["headers"], str(one["text"]))]}
        text = req.get("text") or ""
        if not isinstance(text, str):
            raise ValueError("text is not a text")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        before = len(text) - len(text.lstrip("\ufeff").lstrip())
        text = text[before:].rstrip()
        first = text.split("\n")[0].split()
        if first[:1] == ["position"]:
            first = first[1:]
        if first[:1] == ["fen"]:
            first = first[1:]
        words = first
        cut = words.index("moves") if "moves" in words else len(words)
        bare = words[:1] == ["startpos"] or bool(words) and words[0].count("/") == 7       # no headers to show
        if bare:
            fen = lab.fen(None if words[0] == "startpos" else " ".join(words[:cut]))
            games = [({"FEN": fen}, text.split("\n")[0].partition("moves")[2])]
        else:
            games = pgn.split_games(text)
        if not games or not games[0][0] and not pgn.MOVE_TEXT.search(text):
            raise ValueError("There is no FEN and no PGN in this text.")
        # only the first one now: a file with 2,000 games would take minutes
        out = [read_game(*games[0])] + [{"headers": heads, "text": body} for heads, body in games[1:]]
        one = out[0]
        for p in one["problems"]:
            p["at"] += before + text.find(games[0][1])
        if len(out) == 1 and one["error"] and not one["moves"]:
            raise Unread("No game could be read. " + one["error"], next((p for p in one["problems"] if not p["variation"]), None))
        if bare:
            one["headers"] = {}
        return {"games": out}

    def export(req):
        """The PGN of a tree as /api/import gives it, or of a FEN and moves."""
        tree = req.get("tree") or {"fen": req.get("fen"), "line": [{"uci": m} for m in moves_of(req)]}
        heads = {str(k): str(v) for k, v in (req.get("headers") or {}).items() if re.fullmatch(r"\w+", str(k))}
        for own in ("FEN", "SetUp", "Variant"):
            heads.pop(own, None)
        return {"pgn": pgn.write_tree(heads, {**tree, "fen": lab.fen(tree.get("fen"))})}

    def position(req):
        return lab.describe(lab.fen(req.get("fen")), moves_of(req))

    def done(call, state):
        def run(req):
            call(req)
            return state()
        return run

    def explore(req):
        return lots.kept.pick(req.get("run"))[0].explore(moves_of(req), req.get("result"), req.get("why"),
                                                         number(req.get("skip"), 0, 1 << 30, 0))

    def players(about):         # "this version" says nothing outside this page
        return [n.replace("this version", lab.name, 1) if n.startswith("this version") else n for n in about["names"]]

    def game(req):
        sim, about = lots.kept.pick(req.get("run"))
        if not sim.games:
            raise ValueError("No game has ended yet.")
        g = sim.games[number(req.get("id"), 0, len(sim.games) - 1, 0)]
        return {"fen": sim.root, "moves": [*sim.before, *g["moves"]],
                "headers": sim.heads(g, players(about), about["clock"])}

    info = {"name": lab.name, "engines": list(lab.engines), "nets": list(lab.nets), "cores": CORES,
            "max_hash": MAX_HASH, "start": td.START_FEN, "levels": {n: x.nodes for n, x in LEVELS.items()}}
    gets = {"/api/info": lambda: info, "/api/play": play.state, "/api/analysis": analysis.state, "/api/sim": lots.state}
    posts = {"/api/position": position, "/api/import": import_text, "/api/pgn": export,
             "/api/play/new": done(play.new, play.state),
             "/api/analysis/live": done(analysis.live, analysis.state),
             "/api/analysis/review": done(analysis.review, analysis.state),
             "/api/analysis/stop": done(lambda req: analysis.stop(), analysis.state),
             "/api/sim/start": done(lots.start, lots.state),
             "/api/sim/stop": done(lots.stop, lots.state),
             "/api/sim/forget": done(lots.forget, lots.state),
             "/api/sim/explore": explore, "/api/sim/game": game}
    for what in ("move", "undo", "resign", "pause", "retry"):
        posts["/api/play/" + what] = done(lambda req, what=what: play.act(what, req), play.state)

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"       # one connection for many requests
        timeout = 75                        # seconds without a request before it is closed
        wbufsize = 1 << 16                  # head and body in one packet: two would wait for each other
        disable_nagle_algorithm = True

        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="application/json", cache="no-store", **heads):
            data = json.dumps(body).encode() if isinstance(body, dict) else body
            self.send_response(code)
            if code != 304:
                self.send_header("Content-Type", ctype + ("; charset=utf-8" if not ctype.startswith("image/") else ""))
                self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in heads.items():
                self.send_header(k.replace("_", "-"), v)
            if self.close_connection:
                self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD" and code != 304:
                self.wfile.write(data)

        def answer(self, call):
            try:
                code, body = 200, call()
            except (ValueError, RuntimeError) as e:
                code, body = 400, {"error": str(e)}
                if isinstance(e, Unread):
                    body["problem"] = e.problem
            except (TypeError, AttributeError, KeyError, IndexError, OverflowError):
                code, body = 400, {"error": "The server did not understand the request. Load the page again."}
            except Exception:
                traceback.print_exc()
                code, body = 500, {"error": "The server had an error. Its terminal window shows the details."}
            self.reply(code, body)

        def allowed(self):
            """Only a page of this server may ask: not one of another site, and not one whose
            name was pointed at 127.0.0.1 (DNS rebinding, B-112 in docs/hunt2.md)."""
            port = self.server.server_port
            hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
            origin = self.headers.get("Origin")
            if self.headers.get("Host") in hosts and (origin is None or origin.split("://", 1)[-1] in hosts):
                return True
            self.reply(403, {"error": "Open the page as http://127.0.0.1:%d" % port})
            return False

        def body(self):
            """The body of the request, or None after an answer: what is not read here would be
            taken for the next request, and closing on unread data loses the answer."""
            n = self.headers.get("Content-Length", "0")
            if self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[0-9]{1,15}", n):
                self.close_connection = True
                return self.reply(411, {"error": "the request does not say how long it is"})
            n = int(n)
            if n <= MAX_BODY:
                return self.rfile.read(n)
            self.close_connection = True
            left = min(n, 32 * MAX_BODY)
            while left > 0 and (part := self.rfile.read(min(left, 1 << 20))):
                left -= len(part)
            return self.reply(413, {"error": "The text is longer than 8 MB. Open a smaller file."})

        def do_GET(self):
            if self.body() is None or not self.allowed():
                return
            path = self.path.split("?")[0]
            if path in gets:
                return self.answer(gets[path])
            if path in posts:
                return self.reply(405, {"error": "this needs a POST"}, Allow="POST")
            if path == "/api/sim.pgn":
                try:
                    sim, about = lots.kept.pick(self.path.partition("run=")[2])
                except ValueError as e:
                    return self.reply(404, {"error": str(e)})
                return self.reply(200, sim.pgn(players(about), about["clock"], about["line"]).encode(), "application/x-chess-pgn",
                                  Content_Disposition='attachment; filename="simulation.pgn"')
            self.file("index.html" if path == "/" else path[1:])

        do_HEAD = do_GET

        def file(self, name):
            """A file of tools/web. The browser keeps it but asks every time, so a new version of
            the site is seen at once and a reload moves no data."""
            ext, path = os.path.splitext(name)[1], os.path.join(WEB, name)
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)+", name) or ext not in TYPES \
                    or not os.path.isfile(path):
                return self.reply(404, {"error": "not found"})
            with open(path, "rb") as f:
                st, data = os.fstat(f.fileno()), f.read()
            heads = {"ETag": f'"{st.st_mtime_ns:x}-{st.st_size:x}"'}
            if ext == ".html":
                heads["Content_Security_Policy"] = CSP
            same = heads["ETag"] in self.headers.get("If-None-Match", "")
            self.reply(304 if same else 200, data, TYPES[ext], "no-cache", **heads)

        def do_POST(self):
            data = self.body()
            if data is None or not self.allowed():
                return
            path = self.path.split("?")[0]
            if path in gets:
                return self.reply(405, {"error": "this needs a GET"}, Allow="GET, HEAD")
            if path not in posts:
                return self.reply(404, {"error": "not found"})
            try:
                req = parse(data)
            except ValueError:
                return self.reply(400, {"error": "bad json"})
            self.answer(lambda: posts[path](req))

        def other(self):
            if self.body() is not None and self.allowed():
                self.reply(405, {"error": "only GET, HEAD and POST"}, Allow="GET, HEAD, POST")

        do_PUT = do_DELETE = do_PATCH = do_OPTIONS = other

    return Handler


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128    # a page loads about 20 files at once, and 5 lost some of them

    def handle_error(self, request, client):
        # a page that was closed or loaded again before its answer is no error
        # (macOS: EINVAL if it was closed before this thread began)
        e = sys.exception()
        if not isinstance(e, (ConnectionError, TimeoutError)) and getattr(e, "errno", None) != errno.EINVAL:
            super().handle_error(request, client)


def make_server(engine, port):
    """(server, close): close ends the engines too."""
    server = Server(("127.0.0.1", port), None)      # first: a busy port needs no engine
    try:
        lab = Lab(engine)
        play, analysis, lots = Play(lab), Analysis(lab), Lots(lab)
    except BaseException:
        server.server_close()
        raise
    server.RequestHandlerClass = make_handler(lab, play, analysis, lots)
    server.analysis, server.lots, server.play = analysis, lots, play        # for tests/test_play.py

    def close():
        server.server_close()
        for e in (play.engine, analysis.engine, lab.checker):
            e.end()
        if sim := lots.sim:
            sim.stop()          # its thread ends the workers
            end = time.monotonic() + 5
            while sim.running and time.monotonic() < end:
                time.sleep(0.02)
    return server, close


def free_port(port):
    """The next port after port that nobody uses, or None."""
    for p in range(port + 1, min(port + 100, 65536)):
        try:
            Server(("127.0.0.1", p), None).server_close()
            return p
        except OSError:
            pass
    return None


def open_browser(url):
    try:
        # a browser for the terminal would take this terminal over
        if type(webbrowser.get()) is not webbrowser.GenericBrowser:
            webbrowser.open(url)
    except (webbrowser.Error, OSError):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, help="default 8765, or the next free one")
    # a release has the engine beside tools/, a clone in build/
    beside = os.path.join(ROOT, "trapdoor")
    ap.add_argument("--engine", default=beside if os.path.isfile(beside) else os.path.join(ROOT, "build", "trapdoor"))
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    args = ap.parse_args()
    engine = os.path.abspath(args.engine)
    if not os.path.isfile(engine):
        raise SystemExit(f"{engine} is missing: run make release first")
    port = 8765 if args.port is None else args.port
    if not 0 <= port < 65536:
        raise SystemExit("a port is between 1 and 65535")

    def end(*_):
        raise KeyboardInterrupt
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, end)
    close = None
    try:
        try:
            try:
                server, close = make_server(engine, port)
            except OSError as e:
                if e.errno == errno.EACCES:
                    raise SystemExit(f"port {port} needs more rights: take one above 1023") from None
                if e.errno != errno.EADDRINUSE:
                    raise
                free = free_port(port)
                if args.port is not None or free is None:
                    raise SystemExit(f"port {port} is busy" + (f": port {free} is free (--port {free})" if free else "")) from None
                print(f"Port {port} is busy, perhaps with another window of this program. This one takes port {free}.")
                server, close = make_server(engine, free)
        except RuntimeError as e:       # a wrong engine, on the first port or the free one
            raise SystemExit(str(e)) from None
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"open {url}  (Ctrl-C stops)", flush=True)
        if sys.stdout.isatty() and not args.no_open:
            threading.Thread(target=open_browser, args=(url,), daemon=True).start()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):    # once is enough
            signal.signal(s, signal.SIG_IGN)
        if close:
            close()
        if left := multiprocessing.active_children():       # a worker that died in a bad moment locks the others
            for p in left:
                p.kill()
            os._exit(0)


if __name__ == "__main__":
    main()
