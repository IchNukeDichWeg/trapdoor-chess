"""The server of the browser page (tools/play.py, tools/pgn.py, tools/simulate.py), without a
browser: notation, positions from outside, the clocks, analysis, review, simulation, and who may ask.

    python3 tests/test_play.py build/trapdoor
"""

import collections
import http.client
import io
import json
import multiprocessing
import os
import random
import re
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import pgn  # noqa: E402
import play  # noqa: E402
import simulate  # noqa: E402
from play import td  # noqa: E402

IN_PLACE = "8/1P1k4/2p5/8/8/4K3/8/8 w - - 0 20"     # b7=Q and then the queen moves
FAILS = []


def check(name, ok, seen=""):
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{'' if ok else f': {seen}'}", flush=True)
    if not ok:
        FAILS.append(name)


class Client:
    def __init__(self, port):
        self.port = port

    def __call__(self, path, body=None, code=200, **heads):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=heads,
                                   data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(r, timeout=60) as f:
                got, data = f.status, f.read()
        except urllib.error.HTTPError as e:
            got, data = e.code, e.read()
        if got != code:
            raise AssertionError(f"{path} gave {got}, not {code}: {data[:200]}")
        return json.loads(data) if data[:1] == b"{" else data.decode()

    def until(self, path, done, seconds=30):
        end = time.monotonic() + seconds
        while not done(s := self(path)):
            if time.monotonic() > end:
                raise AssertionError(f"{path} did not get there: {str(s)[:300]}")
            time.sleep(0.02)
        return s


def notation():
    rng, games, both, bad = random.Random(5), 0, 0, []
    for i in range(60):
        fen = td.START_FEN if i % 3 else IN_PLACE
        g, moves = td.Game(fen), []
        while not g.status() and len(moves) < 90:
            legal = [td.move_uci(m) for m in g.pos.legal_moves()]
            first = [u for u in legal if u[:2] == u[2:4]]       # promotions in place are rare
            moves.append(rng.choice(first or legal))
            both += len(moves[-1]) > 5
            g.push_uci(moves[-1])
        text = pgn.write_game({"White": 'A "B"', "Black": "C"}, fen, moves)
        (heads, body), = pgn.split_games(text)
        if pgn.read_moves(heads.get("FEN", td.START_FEN), body)[::2] != (moves, None):
            bad.append(text)
        games += 1
    check(f"{games} random games to PGN and back, {both} promotions in place", not bad and both > 10, bad[:1])
    text = """[Event "x"]\n\n1. e4 {[%clk 0:03:00]\n[a] note} e5 2. Ngf3 $1 (2. f4 exf4 (2... d5) 3. Nf3) 2... Nc6! ; rest
        3.Bc4 Bc5 4. 0-0 Nf6 e.p. *\n\n[Event "y"]\n[FEN "FEN2"]\n\n20. b8=Q *""".replace("FEN2", IN_PLACE)
    (h1, b1), (h2, b2) = pgn.split_games(text)
    got = pgn.read_moves(td.START_FEN, b1)
    check("comments, variations, move signs, 0-0", got == ("e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 e1g1 g8f6".split(), "*", None), got)
    t = time.monotonic()
    for text in ("(" * 300000, "(" * 30000 + ")" * 30000, "{" * 300000, "e4 ((((e5) x"):
        pgn.tokens(text)
    check("a damaged PGN takes no time", time.monotonic() - t < 2, time.monotonic() - t)
    got = pgn.read_moves(h2["FEN"], b2)
    check("an illegal move is named", got[0] == [] and got[2] and "20. b8=Q" in got[2], got)


def outside(c):
    for text in ("", "hello", "8/8/8/8/8/8/8/8 w - - 0 1", td.START_FEN.replace("0 1", "0 13"), "x" * 3000,
                 "9/8/8/8/8/8/8/k1K5 w - - 0 1", "position startpos moves e2e5"):
        c("/api/import", {"text": text}, 400)
    g = c("/api/import", {"text": "position startpos moves e2e4 e7e5"})["games"][0]
    check("a UCI line", g["moves"] == ["e2e4", "e7e5"], g)
    g = c("/api/import", {"text": td.START_FEN[:-6]})["games"][0]
    check("a FEN without clocks", g["fen"] == td.START_FEN, g)
    two = c("/api/import", {"text": '[White "a"]\n\n1. e4 *\n\n[White "b"]\n\n1. d4 d5 *'})["games"]
    late = c("/api/import", {"game": two[1]})["games"][0]
    check("a file with two games, the second read later", "moves" not in two[1] and two[0]["moves"] == ["e2e4"]
          and late["moves"] == ["d2d4", "d7d5"] and late["headers"] == {"White": "b"}, (two, late))
    s = c("/api/position", {"fen": IN_PLACE, "moves": ["b7b7qb7c6"]})
    check("a promotion in place", s["san"] == ["b7=Q, Qxc6+"], s["san"])
    c("/api/position", {"moves": ["e2e5"]}, 400)
    c("/api/position", {"moves": 7}, 400)
    c("/api/play/new", {"net": "/etc/passwd"}, 400)
    c("/api/play/new", {"threads": 100000}, 400)
    c("/api/play/new", {"clock": {"base": "nan"}}, 400)
    c("/api/play/new", {"nodes": True}, 400)
    got = [c("/api/play/new", {"nodes": 10**400}, 400)["error"][-60:], c("/api/play/new", {"fen": "8/" * 1000}, 400)["error"]]
    check("messages for big values", got[0].endswith("from 1 to 1,000,000,000,000.") and got[1] == "This is not a FEN.", got)
    for path in ("/../play.py", "/..%2fplay.py", "/play.py", "/style.py"):
        c(path, code=404)
    check("the pages", all(c(p) for p in ("/", "/app.js", "/style.css")))
    # uBlock Origin stopped analyse.js, and no page started: no name may look like a tracker or an ad
    names = os.listdir(play.WEB)
    check("no file has a name that ad blockers stop", len(names) > 20 and not [n for n in names if re.search(r"analy|track|stat|count|metric|pixel|beacon|banner|^ads?\b|share", n)], names)
    missing = [x for n in names if n.endswith((".js", ".html")) for x in re.findall(r"""(?:from |src=|href=)"(?:\./)?([\w.]+\.\w+)\"""", open(os.path.join(play.WEB, n), encoding="utf-8").read()) if x not in names]
    check("every file that a page loads is there", not missing, missing)


def files(c, server):
    """Types, caching, methods, and one connection for many requests."""
    con = http.client.HTTPConnection("127.0.0.1", c.port, timeout=20)

    def ask(method, path, body=None, **heads):
        con.request(method, path, body, headers=heads)
        r = con.getresponse()
        return r.status, r.headers, r.read()
    code, h, page = ask("GET", "/")
    sock = con.sock
    check("the page has a strict policy", code == 200 and "default-src 'self'" in h["Content-Security-Policy"]
          and "unsafe" not in h["Content-Security-Policy"] and h["X-Content-Type-Options"] == "nosniff", h)
    code, h2, data = ask("GET", "/", **{"If-None-Match": h["ETag"]})
    check("an unchanged file is not sent again", (code, data, h["Cache-Control"]) == (304, b"", "no-cache"), (code, len(data)))
    code, h2, data = ask("HEAD", "/")
    check("HEAD", (code, data, h2["Content-Length"]) == (200, b"", str(len(page))), (code, h2))
    web, made = play.WEB, {"Pawn-2.svg": "image/svg+xml", "a.png": "image/png", "site.webmanifest": "application/manifest+json; charset=utf-8",
                           "robots.txt": "text/plain; charset=utf-8"}
    with tempfile.TemporaryDirectory() as d:
        play.WEB = d
        try:
            for name in made:
                with open(os.path.join(d, name), "w") as f:
                    f.write("one")
            types = {name: ask("GET", "/" + name)[1]["Content-Type"] for name in made}
            check("the types of files", types == made, types)
            tag = ask("GET", "/robots.txt")[1]["ETag"]
            with open(os.path.join(d, "robots.txt"), "w") as f:
                f.write("three")
            check("a new version is seen at once", ask("GET", "/robots.txt", **{"If-None-Match": tag})[::2] == (200, b"three"))
            os.mkdir(os.path.join(d, "dir.js"))
            with open(os.path.join(d, "x.py"), "w") as f:
                f.write("secret")
            bad = [p for p in ("/dir.js", "/x.py", "/../a.png", "/x/../a.png", "/./a.png", "/a.png/", "/%61.png", "/.png", "/a.png%00.js",
                               "/..\\a.png", "/" + "a" * 5000 + ".js") if ask("GET", p)[0] != 404]
            check("nothing else is served", not bad, bad)
        finally:
            play.WEB = web
    codes = [ask("GET", "/api/play/new")[0], ask("POST", "/api/play", "{}")[0], ask("PUT", "/", "abc")[0], ask("DELETE", "/api/play")[0],
             ask("POST", "/nothing", "{}")[0], ask("POST", "/api/position", "{")[0], ask("POST", "/api/position", "[1]")[0],
             ask("POST", "/api/position", "[" * 1000000)[0], ask("POST", "/api/play/new", "{}", Origin="http://x.example")[0], ask("GET", "/api/info")[0]]
    check("wrong methods and bodies get an answer", codes == [405, 405, 405, 405, 404, 400, 400, 400, 403, 200], codes)
    check("all on one connection", con.sock is sock)
    code, h, _ = ask("POST", "/api/import", b"x" * (play.MAX_BODY + 1))
    check("a file that is too long is refused with an answer", code == 413 and h["Connection"] == "close", code)

    def raw(text):
        with socket.create_connection(("127.0.0.1", c.port), timeout=5) as s:
            s.sendall(text.replace("HOST", f"Host: 127.0.0.1:{c.port}").encode())
            s.shutdown(socket.SHUT_WR)
            return b"".join(iter(lambda: s.recv(1 << 16), b""))
    got = raw("HEAD / HTTP/1.1\r\nHOST\r\n\r\n")
    check("no text after the head", got.endswith(b"\r\n\r\n") and got.count(b"\r\n\r\n") == 1, got[-200:])
    got = [raw(f"POST /api/play/new HTTP/1.1\r\nHOST\r\n{x}\r\n\r\n").split(b" ")[1:2] for x in
           ("Content-Length: -5", "Content-Length: abc", "Transfer-Encoding: chunked")]
    check("a request without a length", got == [[b"411"]] * 3, got)
    # a page that is loaded again during a request: no traceback in the terminal
    seen, server.handle_error = [], lambda *a, old=server.handle_error: (seen.append(sys.exception()), old(*a))
    err, sys.stderr = sys.stderr, io.StringIO()
    try:
        for _ in range(20):
            s = socket.create_connection(("127.0.0.1", c.port))
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            s.sendall(f"GET /style.css HTTP/1.1\r\nHost: 127.0.0.1:{c.port}\r\n\r\n".encode() * 200)
            if _ % 2:           # in the middle of an answer; the others before the first one
                s.recv(1)
            s.close()
        time.sleep(0.3)
        text = sys.stderr.getvalue()
    finally:
        sys.stderr = err
        del server.handle_error
    check(f"{len(seen)} closed connections print nothing", seen and not text, text[-300:])
    many = [socket.create_connection(("127.0.0.1", c.port), timeout=5) for _ in range(60)]
    for s in many:
        s.sendall(f"GET /app.js HTTP/1.0\r\nHost: 127.0.0.1:{c.port}\r\n\r\n".encode())
    check("60 connections at once", all(s.recv(12) == b"HTTP/1.1 200" for s in many) and type(server).request_queue_size >= 60)
    for s in many:
        s.close()
    con.close()


def rules(c):
    """The end of the game, where a mistake would cost one."""
    s = c("/api/position", {"fen": "8/6k1/8/8/8/8/8/K7 b - - 0 12", "moves": ["g7f6"]})
    check("the drop on the next ply", (s["result"], s["termination"], s["dropped"], s["legal"]) == ("0-1", "King exploded", True, []), s)
    s = c("/api/position", {"fen": "k7/6p1/8/8/8/8/8/K7 b - - 0 12", "moves": ["g7g6"]})
    check("both kings fall", (s["result"], s["termination"]) == ("1/2-1/2", "Kings exploded"), s)
    c("/api/position", {"fen": "k7/6p1/8/8/8/8/8/K7 b - - 0 12", "moves": ["g7g6", "a1a2"]}, 400)
    s = c("/api/position", {"fen": "8/2k5/8/8/8/8/2KN4/8 w - - 0 20"})
    check("king and knight against king", s["result"] == "1/2-1/2" and s["termination"] == "Insufficient material", s)
    s = c("/api/play/new", {"fen": IN_PLACE, "depth": 1})
    s = c("/api/play/move", {"uci": "b7b7qb7c6"})
    check("a promotion in place in a game", s["san"][0] == "b7=Q, Qxc6+" and s["board"][42] == "Q", s["san"])
    c("/api/play/new", {})
    g = c("/api/import", {"text": "1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. Ng1 Ng8 5. e4 e5 *"})["games"][0]
    check("a game that goes on after a threefold repetition keeps its moves",
          len(g["moves"]) == 8 and "5. e4 comes after the end" in g["error"], g)
    g = c("/api/import", {"text": '[FEN "8/2k5/2p5/8/8/2P5/2K5/8 w - - 98 80"]\n\n80. Kb2 Kb7 81. Kb3 *'})["games"][0]
    check("50 moves", g["moves"] == ["c2b2", "c7b7"] and "81. Kb3 comes after the end" in g["error"], g)


NASTY = [None, True, False, 0, -1, 1, 2, 0.5, 1e300, 10**400, -10**30, "", " ", "x", "-1", "nan", "inf", "1e999", "1" * 5000, "\0", "\ud800",
         "\n", "w", "b", "e2e4", [], [1], [None], ["e2e4"], ["x" * 100000], ["e2e4"] * 3000, [[]], {}, {"a": 1}, {"base": 1}, {"base": -1}, {"base": "nan"},
         {"nodes": True}, {"engine": []}, {"net": {}}, td.START_FEN, "8/8/8/8/8/8/8/8 w - - 0 1", "8/8/8/8/8/8/8/8 w - - 0 13", IN_PLACE, "k7/8/8/8/8/8/8/K7 w - - 99999999999999999999 1",
         "k7/8/8/8/8/8/8/K7 w - - 0 -1", "k7/8/8/8/8/8/8/K7 w - e9 0 1", "9" * 200 + "/" * 7 + " w", "startpos moves e2e4", {"headers": [], "text": 3}, {"line": [{"uci": "e2e4", "vars": 5}]}, {"line": [{"uci": ["e2e4"], "nags": ["x"]}]}, {"fen": 5, "line": [None]}]
FIELDS = {"/api/position": ["fen", "moves"], "/api/import": ["text", "game"], "/api/pgn": ["fen", "moves", "headers", "tree"],
          "/api/play/new": ["fen", "moves", "color", "clock", "engine_clock", "movetime", "nodes", "depth", "net", "threads", "hash"],
          "/api/play/move": ["uci", "game", "ply"], "/api/play/undo": ["game", "ply"], "/api/play/resign": [], "/api/play/pause": [], "/api/play/retry": [],
          "/api/analysis/live": ["fen", "moves", "multipv", "nodes", "depth", "movetime", "net", "threads", "hash", "id"],
          "/api/analysis/review": ["fen", "moves", "movetime", "net", "threads", "hash", "id"], "/api/analysis/stop": [],
          "/api/sim/start": ["fen", "moves", "clock", "movetime", "a", "b", "games", "vary", "window", "workers"], "/api/sim/stop": ["run"],
          "/api/sim/explore": ["moves", "run", "result", "why", "skip"],
          "/api/sim/game": ["id", "run"], "/api/sim/forget": ["run"]}


def fuzz(c, seconds=2.0, seed=7):
    """Every field of every POST with every nasty value, then random mixtures: always 200 or 400,
    always with a message, and always JSON that a browser can read."""
    con, rng, bad, n = http.client.HTTPConnection("127.0.0.1", c.port, timeout=20), random.Random(seed), [], 0

    def refuse(x):
        raise ValueError(x)

    def ask(path, text, method="POST"):
        try:
            con.request(method, path, text)
            r = con.getresponse()
            out = json.loads(r.read(), parse_constant=refuse)
            if r.status not in (200, 400) or (r.status == 400) != ("error" in out and len(out) == 1) \
                    or r.status == 400 and not 5 < len(out["error"]) < 300:
                bad.append((path, text[:200], r.status, str(out)[:300]))
        except (OSError, http.client.HTTPException, ValueError) as e:
            con.close()
            bad.append((path, text[:200], repr(e)))
    todo = [(p, {f: v}) for p, fs in FIELDS.items() for f in fs for v in NASTY]
    end = time.monotonic() + seconds
    while todo or time.monotonic() < end:
        if todo:
            path, req = todo.pop()
        else:
            path = rng.choice([p for p in FIELDS if p != "/api/sim/start"])
            req = {f: rng.choice(NASTY) for f in FIELDS[path] if rng.random() < 0.4}
        if path == "/api/play/new":
            req.setdefault("depth", 1)
        if path == "/api/sim/start":        # some of them are good: one game, one worker
            req = {"games": 1, "workers": 1, "movetime": 1, **req}
        ask(path, json.dumps(req))
        if path == "/api/sim/start":
            ask("/api/sim/stop", "{}")
        n += 1
        if n % 10 == 0:
            for p in ("/api/play", "/api/analysis", "/api/sim", "/api/info"):
                ask(p, "", "GET")
    for word in ("NaN", "Infinity", "-Infinity", "1e999"):
        ask("/api/analysis/live", '{"id": %s}' % word)
        ask("/api/analysis", "", "GET")
    con.close()
    check(f"{n} requests with bad values: 200 or 400, and a message", not bad, f"{len(bad)}: {bad[:3]}")
    c("/api/analysis/stop", {})
    c("/api/play/new", {"color": "b", "depth": 2})
    s = c.until("/api/play", lambda s: s["moves"] or s["error"])
    c("/api/analysis/live", {"depth": 3, "id": 77})
    a = c.until("/api/analysis", lambda s: s["id"] == 77 and not s["running"])
    check("and the server still plays and analyses", len(s["moves"]) == 1 and a["lines"], (s["error"], a))


def clocks(c):
    mine = lambda s: s["turn"] == s["you"] or s["result"]
    KRK = "8/2k5/8/8/8/5R2/2K5/8 %s - - 0 20"
    # White (you) lets the time run out; Black has a king alone, then a king and a pawn
    for fen, want in ((KRK % "w", "1/2-1/2"), ("8/2k5/2p5/8/8/5R2/2K5/8 w - - 0 20", "0-1"),
                      ("8/2k5/8/8/8/5R2/2K5/8 w - - 0 3", "0-1")):
        c("/api/play/new", {"fen": fen, "clock": {"base": 0.3}, "engine_clock": {"base": 60}, "depth": 1})
        s = c("/api/play")
        c("/api/play/move", {"uci": s["legal"][0]})
        s = c.until("/api/play", lambda s: s["ticking"] == "w")
        t0 = time.monotonic()
        s = c.until("/api/play", lambda s: s["result"])
        took = time.monotonic() - t0
        check(f"the time is over: {want} ({fen.split()[0]}, move {fen.split()[-1]})", s["result"] == want and s["termination"].startswith("Time forfeit")
              and 0.2 < took < 0.4, (s["result"], s["termination"], took))
    c("/api/play/move", {"uci": "c2c3"}, 400)

    c("/api/play/new", {"clock": {"base": 60, "inc": 5}, "engine_clock": {"base": 30, "inc": 1}, "depth": 1})
    s = c("/api/play")
    check("odds: each side has its own time", s["clocks"] == {"w": 60, "b": 30} and s["settings"]["engine_clock"] == {"base": 30, "inc": 1}, s["clocks"])
    c("/api/play/move", {"uci": "e2e4"})
    s = c.until("/api/play", mine)
    check("no increment for the free moves", s["clocks"]["b"] == 30 and 59.9 < s["clocks"]["w"] <= 60, s["clocks"])
    time.sleep(0.25)
    c("/api/play/pause", {})
    c("/api/play/pause", {})
    s = c("/api/play/move", {"uci": "d2d4"})
    check("the increment after a pause", 64.5 < s["clocks"]["w"] < 64.8, s["clocks"])
    c.until("/api/play", mine)
    s = c("/api/play/undo", {})
    check("take back gives the time before a pause back too", s["clocks"]["w"] > 59.95 and s["clocks"]["b"] == 30, s["clocks"])

    # pause while the engine thinks: nobody moves, no clock runs; then it thinks again
    c("/api/play/new", {"color": "b", "nodes": 10**9, "clock": {"base": 6}})
    time.sleep(0.2)
    c("/api/play/pause", {})
    time.sleep(0.8)
    s = c("/api/play")
    check("pause while the engine thinks", s["paused"] and s["moves"] == [] and s["ticking"] is None, s)
    c("/api/play/pause", {})
    s = c.until("/api/play", lambda s: s["moves"] or s["error"])
    check("and it goes on", len(s["moves"]) == 1 and not s["paused"], s["error"])

    # the time of day jumps back: the page must not take the new answers for old ones
    a, now = c("/api/play")["at"], time.time
    play.time.time = lambda: now() - 3600
    try:
        b = c("/api/play")["at"]
    finally:
        play.time.time = now
    check("answers stay in order when the time of day jumps", b > a, (a, b))


def crashes(c, server):
    """The engine dies or hangs in every phase of a move."""
    P, E, over = server.play, server.play.engine, lambda s: s["moves"] or s["error"]
    long = {"color": "b", "movetime": 60000}
    c("/api/play/new", {"clock": {"base": 600}, "depth": 1})
    c("/api/play/move", {"uci": "e2e4"})
    s = c.until("/api/play", lambda s: len(s["moves"]) == 2)
    P.handicap = " nodes 1000000000000"
    c("/api/play/move", {"uci": s["legal"][0]})             # now its clock runs
    time.sleep(0.2)
    E.proc.kill()
    s = c.until("/api/play", lambda s: s["error"])
    P.left["b"] = 0.3
    time.sleep(0.4)
    s = c("/api/play")
    check("dead during a search: an error, and its clock stands", s["error"] and not s["result"] and s["ticking"] is None, s)
    P.handicap = " depth 2"
    s = c("/api/play/retry", {})
    s = c.until("/api/play", lambda s: len(s["moves"]) > 3 or s["error"])
    check("try again", not s["error"] and len(s["moves"]) == 4, s["error"])

    real = E.position

    def dies(*a):       # once, between two commands, with something left to write
        E.position = real
        E.proc.kill()
        E.proc.wait()
        real(*a)
    E.position = dies
    c("/api/play/new", {"color": "b", "depth": 2})
    s = c.until("/api/play", over)
    check("dead before a search: a new one plays", len(s["moves"]) == 1, s["error"])
    read = E.read
    for reply, what in ((lambda: "bestmove", "no move"), (lambda: "bestmove a1a1", "a wrong move"), (lambda: [][0], "an odd fault")):
        def broken(reply=reply):
            line = read()
            return reply() if line.startswith("bestmove") else line
        E.read = broken
        c("/api/play/new", {"color": "b", "depth": 2})
        s = c.until("/api/play", over, 3)
        check(f"the engine gives {what}: an error", s["error"] and not s["moves"] and (what != "no move" or what in s["error"]), s)
    E.read = read

    old, play.HANG = play.HANG, 0.3
    try:
        c("/api/play/new", long)
        time.sleep(0.2)
        os.kill(E.proc.pid, signal.SIGSTOP)
        c("/api/play/new", {"color": "b", "depth": 2})
        s = c.until("/api/play", over, 5)
        check("an engine that hangs is replaced", len(s["moves"]) == 1, s["error"])
    finally:
        play.HANG = old

    pv = server.analysis.lab.line("8/2k5/2p5/8/8/2PN4/2K5/8 w - - 98 80", [], ["c2b2", "c7b7", "b2b3"])
    check("a line of the engine ends where the game ends", pv == (["c2b2", "c7b7"], ["Kb2", "Kb7"]), pv)


def pages(c, server):
    """Two pages at once: they press everything, and one of them opens long games."""
    stop, bad = time.monotonic() + 1.5, []
    rng, knights = random.Random(1), "g1f3 g8f6 f3g1 f6g8".split()

    def ask(path, body=None):
        for code in (200, 400):
            try:
                return c(path, body, code)
            except AssertionError as e:
                if "gave 400" not in str(e) and "gave 200" not in str(e):
                    raise

    def press(rng):
        try:
            while time.monotonic() < stop:
                what = rng.choice(["new", "move", "move", "undo", "pause", "resign", "state", "live", "stop", "review"])
                if what == "new":
                    ask("/api/play/new", {"color": rng.choice("wb"), "movetime": 20, "clock": rng.choice([None, {"base": 5}])})
                elif what == "move":
                    s = ask("/api/play")
                    ask("/api/play/move", {"uci": rng.choice(s["legal"] or ["a1a1"])})
                elif what == "state":
                    ask("/api/analysis")
                elif what == "live":
                    ask("/api/analysis/live", {"moves": knights[:rng.randrange(4)], "id": rng.random()})
                elif what in ("stop", "review"):
                    ask("/api/analysis/" + what, {"moves": knights[:2], "movetime": 10})
                else:
                    ask("/api/play/" + what, {})
        except Exception as e:
            bad.append(repr(e))
    threads = [threading.Thread(target=press, args=(random.Random(rng.random()),)) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    check("six pages press everything", not bad and not any(t.is_alive() for t in threads), bad[:2])
    c("/api/play/new", {"color": "b", "depth": 2})
    s = c.until("/api/play", lambda s: s["moves"] or s["error"])
    check("the game still works", len(s["moves"]) == 1 and s["legal"], s["error"])
    # an engine that is slow to start must not hold the pages that only look at known positions
    lab = server.play.lab
    with lab.checker.lock:
        t = threading.Thread(target=c, args=("/api/position", {"fen": IN_PLACE.replace("20", "21")}))
        t.start()
        time.sleep(0.1)
        t0 = time.monotonic()
        got = threading.Thread(target=c, args=("/api/position", {"moves": ["a2a4", "a7a5", "b2b4"]}), daemon=True)
        got.start()
        got.join(2)
        took = time.monotonic() - t0
    t.join()
    check("the check of a position holds nobody else", took < 0.5, took)


def ends(engine):
    """The program itself: a busy port, a wrong engine, and no process left when it ends."""
    tool = [sys.executable, os.path.join(ROOT, "tools", "play.py"), "--engine", engine]

    def run(*more):
        return subprocess.run([*tool, *more], capture_output=True, text=True, timeout=20)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        busy = s.getsockname()[1]
        p = run("--port", str(busy))
        check("a busy port is named, with a free one", p.returncode == 1 and f"port {busy} is busy" in p.stderr and "is free" in p.stderr
              and "Traceback" not in p.stderr, p.stderr)
    p = [run("--port", "70000"), run("--engine", "/nothing"), run("--engine", os.path.abspath(__file__)), run("--engine", "/bin/cat")]
    with socket.socket() as s:          # with the usual port taken too, by this or by another window
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", 8765))
            s.listen()
        except OSError:
            pass
        p.append(run("--engine", "/bin/cat"))
    check("a wrong port or engine is named", all(x.returncode == 1 and x.stderr.count("\n") == 1 for x in p), [x.stderr[-200:] for x in p])

    def left(group):
        out = subprocess.run(["ps", "-axo", "pid=,pgid=,stat="], capture_output=True, text=True).stdout
        return [int(l.split()[0]) for l in out.splitlines() if int(l.split()[1]) == group and "Z" not in l.split()[2]]
    for name, how in (("Ctrl-C", lambda p: os.killpg(p.pid, signal.SIGINT)), ("SIGTERM", lambda p: p.terminate()), ("a kill", lambda p: p.kill())):
        p = subprocess.Popen([*tool, "--port", "0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            c = Client(int(p.stdout.readline().split("  ")[0].rsplit(":", 1)[1]))
            c("/api/play/new", {"color": "b", "movetime": 60000})
            c("/api/analysis/live", {})
            c("/api/sim/start", {"games": 9, "workers": 2, "movetime": 5000, "vary": 0})
            time.sleep(0.1 if name == "Ctrl-C" else 0.5)        # while the workers start, and while they play
            before = len(left(p.pid))
            how(p)
            p.wait(8)
            end = time.monotonic() + 3
            while (rest := left(p.pid)) and time.monotonic() < end:
                time.sleep(0.05)
            err = p.stderr.read() if not rest and name != "a kill" else ""
            check(f"{name} ends all {before} processes, quietly", before > 3 and not rest and not err, (rest, err[-300:]))
        finally:
            for pid in left(p.pid):
                os.kill(pid, signal.SIGKILL)
            p.wait()


def game(c):
    mine = lambda s: s["turn"] == s["you"] or s["result"]
    s = c("/api/play/new", {"color": "b", "clock": {"base": 60, "inc": 2}, "nodes": 500})
    s = c.until("/api/play", mine)
    check("the engine opens, the first moves are free", len(s["moves"]) == 1 and s["clocks"] == {"w": 60, "b": 60}, s)
    check("a node limit holds", s["score"]["nodes"] <= 520, s["score"])
    c("/api/play/move", {"uci": "e2e4"}, 400)
    c("/api/play/move", {"uci": s["legal"][0]})
    s = c.until("/api/play", mine)
    check("the increment is added", 61 < s["clocks"]["w"] <= 62 and s["ticking"] == "b", s["clocks"])
    time.sleep(0.3)
    s = c("/api/play/pause", {})
    time.sleep(0.2)
    s2 = c("/api/play")
    check("the clock runs, and pause stops it", 58 < s["clocks"]["b"] <= 59.7 and s2["clocks"] == s["clocks"], (s["clocks"], s2["clocks"]))
    c("/api/play/move", {"uci": s2["legal"][0]}, 400)
    c("/api/play/pause", {})
    s = c("/api/play/undo", {})
    check("take back gives the time back", len(s["moves"]) == 1 and s["clocks"] == {"w": 60, "b": 60}, s["clocks"])
    s = c("/api/play/undo", {})
    check("the engine's first move stays", len(s["moves"]) == 1, s["moves"])
    s = c("/api/play/resign", {})
    check("resign", (s["result"], s["termination"]) == ("1-0", "Resigned"), s["result"])

    s = c("/api/play/new", {"color": "w", "nodes": 100})
    c("/api/play/move", {"uci": "e2e4", "game": s["id"], "ply": 1}, 400)
    c("/api/play/resign", {"game": "1"}, 400)
    s = c("/api/play/move", {"uci": "e2e4", "game": s["id"], "ply": 0})
    check("a page that shows another game or an older position changes nothing", s["moves"][:1] == ["e2e4"] and not s["result"], s["moves"])

    c("/api/play/new", {"color": "w", "clock": {"base": 0.4, "inc": 0}, "engine_clock": {"base": 30, "inc": 0}, "nodes": 200})
    c("/api/play/move", {"uci": "e2e4"})
    s = c.until("/api/play", lambda s: s["result"])
    check("time forfeit, and the engine had its own time", (s["result"], s["termination"], s["clocks"]["b"]) == ("0-1", "Time forfeit", 30), s["clocks"])

    # 1 s on the clock of a full-strength engine: it has to plan its time itself
    c("/api/play/new", {"color": "w", "clock": {"base": 600, "inc": 0}, "engine_clock": {"base": 1, "inc": 0}})
    for _ in range(12):
        s = c.until("/api/play", mine)
        if s["result"]:
            break
        c("/api/play/move", {"uci": s["legal"][0]})
    s = c.until("/api/play", mine)
    check("the engine keeps its own clock", s["termination"] != "Time forfeit" and s["clocks"]["b"] < 0.9, (s["termination"], s["clocks"]))

    # a new game while the engine thinks: the old search must not move in it
    c("/api/play/new", {"color": "b", "movetime": 5000})
    time.sleep(0.2)
    c("/api/play/new", {"color": "w", "movetime": 50})     # its move would be legal here too
    time.sleep(0.2)
    s = c("/api/play")
    check("a new game drops the old search", s["moves"] == [] and not s["error"], s["moves"])


def levels(c):
    """The levels: their limits, their random errors, and games that differ."""
    k = lambda kind, x: (None, "1", None, kind, str(x))
    seen = {"a": k("cp", 100), "b": k("cp", 60), "c": k("cp", -400), "d": k("mate", -2)}
    rng, picks = random.Random(1), collections.Counter()
    for _ in range(1000):
        picks[play.choose(seen, 50, rng)] += 1
    check("a random error: the best move most often, a close one often, a blunder never", 650 < picks["a"] < 780 and picks["a"] + picks["b"] == 1000, picks)
    check("a mate counts more than any score", play.choose({"a": k("cp", 2500), "b": k("mate", 3)}, 1, rng) == "b" and play.choose({}, 9, rng) is None)
    seen = {}
    for depth, n, u in (("1", "1", "a"), ("1", "2", "b"), ("2", "1", "c"), ("2", "2", "a")):
        play.note(seen, (None, depth, n, *[""] * 8, u + " x"))
    check("a move that dropped out of the best ones is gone", {u: k[1] for u, k in seen.items()} == {"c": "2", "a": "2"}, seen)
    check("only the first moves of a stronger level vary", play.plan(5, 7) == (" nodes 800", 4, 20) and play.plan(5, 8) == (" nodes 200", 1, 0)
          and play.plan(1, 99)[0] == " depth 1", play.plan(5, 7))
    check("the page knows the levels", list(c("/api/info")["levels"]) == [str(n) for n in play.LEVELS])
    for bad in (0, len(play.LEVELS) + 1, "x", True):
        c("/api/play/new", {"level": bad}, 400)
    mine = lambda s: s["turn"] == s["you"] or s["result"]
    first = set()
    for _ in range(8):
        c("/api/play/new", {"color": "b", "level": 1})
        s = c.until("/api/play", mine)
        first.add(s["moves"][0])
        good = s["score"]["pv"][0] == s["moves"][0] and s["settings"]["level"] == 1 and not s["error"]
    check("level 1 opens in different ways, and shows the score of its move", len(first) > 2 and good, (first, s["score"]))
    c("/api/play/new", {"color": "b", "level": 5, "clock": {"base": 60, "inc": 1}})
    for _ in range(10):         # past the moves that vary
        s = c.until("/api/play", mine)
        if s["result"] or len(s["moves"]) == 19:
            break
        c("/api/play/move", {"uci": s["legal"][0]})
    check("a later move has the limit of its level", s["error"] is None and (s["result"] or s["score"]["nodes"] <= 260), s["score"])


def analysis(c, analyser):
    s = c("/api/analysis/live", {"moves": ["e2e4"], "multipv": 3, "id": 1})
    s = c.until("/api/analysis", lambda s: s["lines"] and s["lines"][0]["depth"] > 6)
    check("live: three lines from White's side", s["running"] and len(s["lines"]) == 3 and
          all(sum(l["wdl"]) == 1000 and l["san"] and len(l["san"]) == len(l["pv"]) for l in s["lines"])
          and s["lines"][0]["score"] <= s["lines"][1]["score"], s["lines"])
    t = time.monotonic()
    c("/api/analysis/live", {"moves": ["e2e4", "e7e5"], "id": 2, "depth": 8})
    s = c.until("/api/analysis", lambda s: s["id"] == 2 and not s["running"])
    check("another position stops the first one at once", s["lines"][0]["depth"] == 8 and time.monotonic() - t < 3, s)
    analyser.engine.proc.kill()
    c("/api/analysis/live", {"id": 3, "depth": 5, "net": "no net"})
    s = c.until("/api/analysis", lambda s: s["id"] == 3 and not s["running"])
    check("a dead engine is started again", not s["error"] and s["lines"], s)
    c("/api/analysis/live", {"id": 4})
    analyser.seen -= play.UNSEEN + 1
    end = time.monotonic() + 8
    while analyser.job["running"] and time.monotonic() < end:
        time.sleep(0.1)
    check("an analysis that nobody looks at stops", not analyser.job["running"])
    mate = "f2f3 e7e5 g2g4 d8h4".split()
    c("/api/analysis/review", {"moves": mate, "movetime": 30, "id": 5})
    s = c.until("/api/analysis", lambda s: not s["running"])
    check("review: every position, and g4 loses", len(s["points"]) == 5 and s["points"][2]["share"] > 0.05
          and s["points"][3]["share"] == 0 and s["points"][4]["share"] == 0 and s["points"][3]["best"] == "d8h4", s["points"])


def forced_reply(c):
    """After Nd5+ Black has one move. The engine answers a movetime there at depth 1, and the review
    gave the check two question marks for a score that nobody had looked at."""
    fen = "8/2ppkpp1/1p1b4/8/3Rn3/2N5/1PP1KPP1/8 w - - 4 14"
    c("/api/analysis/review", {"fen": fen, "moves": ["c3d5", "e7e6"], "movetime": 100, "id": 31})
    p = c.until("/api/analysis", lambda s: not s["running"], 60)["points"]
    check("review: a check with one answer is not a blunder", len(p) == 3 and p[1]["depth"] > 5 and p[0]["share"] - p[1]["share"] < 0.1, p)
    c("/api/analysis/live", {"fen": fen, "moves": ["c3d5"], "movetime": 100, "id": 32})
    l = c.until("/api/analysis", lambda s: not s["running"], 60)["lines"]
    check("analysis for some seconds looks at a forced move too", l and l[0]["depth"] > 5, l)
    c("/api/analysis/live", {"fen": fen, "moves": ["c3d5"], "movetime": 5000, "nodes": 500, "id": 33})
    l = c.until("/api/analysis", lambda s: not s["running"], 4)["lines"]
    check("and a limit of positions still holds there", l and l[0]["nodes"] < 5000, l)
    c("/api/analysis/live", {"fen": fen, "moves": ["c3d5"], "movetime": 50, "nodes": 10**9, "id": 34})
    s = c.until("/api/analysis", lambda s: not s["running"], 4)
    check("the smaller limit counts", not s["running"] and s["lines"], s)


def whole_games(c):
    """A simulation after some moves: they count for repetition and belong to its games."""
    # both knights go out and back: the first position comes for the third time after f6g8
    before = ["g1f3", "g8f6", "f3g1", "f6g8", "g1f3", "g8f6", "f3g1"]
    job = {"fen": td.START_FEN, "before": before, "start": ["f6g8"], "a_white": True, "clock": None,
           "sides": [{"path": sys.argv[1], "options": [], "go": "go nodes 50", "wait": 30}] * 2}
    g = simulate.play_one(job)
    for p in simulate.PLAYERS.values():
        p.proc.kill()
    simulate.PLAYERS.clear()
    check("the moves before a simulation count for repetition", (g["moves"], g["why"]) == (["f6g8"], "Threefold repetition"), g)
    c("/api/sim/start", {"games": 2, "moves": ["e2e4", "e7e5"], "vary": 1, "workers": 1, "clock": {"base": 2, "inc": 0.1},
                         "a": {"nodes": 20}, "b": {"nodes": 20}})
    s = c.until("/api/sim", lambda s: not s["running"], 60)
    one, text = c("/api/sim/game", {"id": 0}), c("/api/sim.pgn")
    check("a simulated game has the moves before it", one["fen"] == td.START_FEN and one["moves"][:2] == ["e2e4", "e7e5"]
          and text.count("1. e4 e5 2. ") == 2 and "[FEN" not in text, text[:400])
    h = one["headers"]
    check("and says who played, when and how fast", h["White"].startswith("TrapDoorEngine ") and "20 positions" in h["White"]
          and h["TimeControl"] == "2+0.1" and len(h["Date"]) == 10 and s["names"][0].startswith("this version"), h)
    x = c("/api/sim/explore", {"moves": []})
    check("the table of moves begins after them", sum(sum(r["wdl"]) for r in x["next"]) == 2 and x["next"][0]["san"] not in ("e4", "e5"), x["next"])


def different_games():
    """Which games count as different, and what repeated ones are worth."""
    t = simulate.Tally()
    for k, line, n in ((0, 0, 900), *((2, i, 1) for i in range(1, 31))):
        for _ in range(n):
            t.add(k, line)
    check("one game 900 times and 30 others are worth about one", t.effective < 1.1 and t.margin() > 0.5, (t.effective, t.margin()))
    t = simulate.Tally()
    for i in range(40):
        t.add(i % 3, i // 2)
    check("20 games twice are worth 20", t.effective == 20 and t.margin() == simulate.margin(14, 13, 13, 20), t.effective)
    sim = simulate.Simulation.__new__(simulate.Simulation)
    sim.games, sim.known, sim.starts, sim.lock, sim.why, sim.plies = [], {}, set(), threading.Lock(), {}, 0
    sim.white, sim.a = simulate.Tally(), simulate.Tally()
    for moves, end in ((["g1f3", "g8f6", "b1c3"], "x"), (["b1c3", "g8f6", "g1f3"], "x"), (["e2e4"], "y")):
        sim.add({"moves": moves, "san": moves, "result": "1-0", "why": "Checkmate", "a_white": True, "opening": moves[0], "end": end})
    check("games that only change the order of moves are one game", len(sim.known) == 2 and len(sim.starts) == 3 and len(sim.games) == 3, sim.known)
    # planned games do not push finished results out, played ones do
    run = lambda n, total=0: types.SimpleNamespace(games=[0] * n, total=total, running=False)
    kept = simulate.Kept()
    for r in (run(3), run(5)):
        kept.add(r, {})
    big = run(0, simulate.KEEP_GAMES)
    kept.add(big, {})
    n = len(kept.runs)
    big.games = [0] * (simulate.KEEP_GAMES - 4)
    kept.trim(kept.runs)
    check("a big simulation does not delete the others before its games are there", n == 3 and [len(r[1].games) for r in kept.runs] == [simulate.KEEP_GAMES - 4], n)


def simulation(c, lots):
    c("/api/sim/start", {"games": 12, "workers": 2, "clock": {"base": 0.3, "inc": 0.01}, "a": {}, "b": {"nodes": 30}})
    c("/api/sim/start", {"games": 1, "movetime": 1}, 400)
    s = c.until("/api/sim", lambda s: not s["running"], 60)
    check("12 games, the full engine beats 30 nodes", s["done"] == 12 == sum(s["white"]) == sum(s["a"]) and not s["error"]
          and s["a"][0] >= 9 and s["distinct"] > 6, s)
    x = c("/api/sim/explore", {"moves": []})
    check("the explorer counts every game", sum(sum(r["wdl"]) for r in x["next"]) == 12 == len(x["games"]), x["next"])
    one = c("/api/sim/explore", {"moves": [x["next"][0]["uci"]]})
    check("one move further", one["n"] == sum(x["next"][0]["wdl"]), one["n"])
    games, bad = pgn.split_games(c("/api/sim.pgn")), []
    for heads, body in games:
        moves, result, err = pgn.read_moves(td.START_FEN, body)
        g = td.Game()
        for u in moves:
            g.push_uci(u)
        over = play.Lab.over((g.pos, g.keys, ()))
        # a lost clock is not in the moves: on a busy machine it happens at 0.3 s
        if err or result != heads["Result"] or heads["Termination"] != "Time forfeit" and (over[0] if over else None) != result:
            bad.append((err, result, heads))
    check("their PGN ends with the same results in the oracle", len(games) == 12 and not bad, bad)
    c("/api/sim/start", {"games": 500, "workers": 2, "movetime": 20, "vary": 0})
    first = {p.pid for p in multiprocessing.active_children()}
    for _ in range(20):         # Ctrl-C reaches the workers too, also while they start
        for pid in first:
            try:
                os.kill(pid, signal.SIGINT)
            except ProcessLookupError:
                pass
        time.sleep(0.02)
    now = {p.pid for p in multiprocessing.active_children()}
    check("a worker leaves Ctrl-C to the server", len(first) == 2 and now == first, (first, now))
    runs = c("/api/sim")["runs"]
    c("/api/sim/stop", {"run": runs[1]["id"]})
    time.sleep(0.5)
    check("stop for an older simulation leaves the new one alone", c("/api/sim")["running"])
    t = time.monotonic()
    c("/api/sim/stop", {"run": runs[0]["id"]})
    s = c.until("/api/sim", lambda s: not s["running"])
    check("stop", time.monotonic() - t < 5 and s["done"] < 500, s["done"])
    # a worker dies: in its game, or while it waits for one that does not come any more
    old, simulate.VARY_NODES = simulate.VARY_NODES, 10000      # here only the games count
    for what, games, ready in (("in a game", 500, 3), ("while it waits", 2, 1)):
        for _ in range(8):          # both games can end together, before the kill: then once more
            c("/api/sim/start", {"games": games, "workers": 2, "movetime": 5 if games > 2 else 20, "vary": 6})
            c.until("/api/sim", lambda s: s["done"] >= ready, 60)
            for p in multiprocessing.active_children()[:1 if games > 2 else 2]:
                os.kill(p.pid, signal.SIGKILL)
            s = c.until("/api/sim", lambda s: not s["running"], 10)
            if s["error"] or s["done"] < games:
                break
        check(f"a worker killed {what} ends the simulation, its games stay", s["error"] and ready <= s["done"] < games
              and len(c("/api/sim/explore", {"moves": []})["games"]) == min(s["done"], 50), (s["done"], s["error"]))
    simulate.VARY_NODES = old
    c("/api/sim/forget", {"run": s["runs"][0]["id"]})
    check("the newest simulation can be removed, and its memory", lots.sim is None and all(r["id"] != s["id"] for r in c("/api/sim")["runs"]))


def compared(c):
    """Moves that are compared: the same number of games for each, and a verdict that is no luck."""
    from simulate import Simulation, Tally
    fast = {"vary": 2, "workers": 2, "a": {"nodes": 30}, "b": {"nodes": 30}, "clock": {"base": 5, "inc": 0.1}}
    c("/api/sim/start", {**fast, "games": 6, "moves": ["e2e4"], "tries": ["e7e5", "c7c5", "g8f6"]})
    s = c.until("/api/sim", lambda s: not s["running"], 60)
    x = c("/api/sim/explore", {"moves": []})
    check("every compared move gets its games", s["done"] == 18 and {r["uci"]: sum(r["wdl"]) for r in x["next"]} == {"e7e5": 6, "c7c5": 6, "g8f6": 6}
          and sorted((r["san"], sum(r["wdl"])) for r in s["tries"]) == [("Nf6", 6), ("c5", 6), ("e5", 6)], (s["done"], s["tries"]))
    check("the random plies come after it", s["ply"] == 2 and not s["error"], (s["ply"], s["error"]))
    c("/api/sim/start", {**fast, "b": {"nodes": 40}, "games": 4, "tries": ["e2e4", "d2d4"]})
    c.until("/api/sim", lambda s: not s["running"], 60)
    games = c("/api/sim/explore", {"moves": []})["games"]
    first = [(g["line"][0], g["a_white"]) for g in games]
    check("each move has both colours of A", sorted(first) == [(m, w) for m in ("d4", "e4") for w in (False, False, True, True)], first)
    for bad in (["e2e4"], ["e2e4", "e2e4"], ["e2e4", "e2e5"], ["a2a3", "b2b3", "c2c3", "d2d3", "e2e3", "f2f3", "g2g3"], "e2e4"):
        c("/api/sim/start", {**fast, "games": 1, "tries": bad}, 400)
    c("/api/sim/start", {**fast, "games": 10001, "tries": ["e2e4", "d2d4"]}, 400)
    mate = c("/api/sim/start", {**fast, "games": 1, "moves": ["f2f3", "e7e5", "g2g4"], "tries": ["d8h4", "d7d5"]}, 400)
    check("a move that ends the game is named", mate["error"].startswith("Qh4# ends the game"), mate)
    # the search for the first moves: the side after the compared move is the other one
    for fen, slot in ((play.td.START_FEN, 1), (play.td.START_FEN.replace(" w ", " b "), 0)):
        asked, sim = [], Simulation.__new__(Simulation)
        sim.fen = sim.root = fen
        sim.before, sim.vary, sim.window, sim.rng = (), 1, 40, random.Random(5)
        sim.stopping, sim.lock, sim.games, sim.faults = threading.Event(), threading.Lock(), [], 0
        side = {"nodes": None, "vary": ""}
        sim.results = lambda work, tasks: (asked.append(t["slot"]) or (t["key"], ["x"], None) for t in tasks)
        sim.jobs = [{"sides": [side, side], "start": ["e2e4"], "a_white": True}]
        sim.openings()
        check("the reply is chosen by the other engine", asked == [slot] and sim.jobs[0]["start"] == ["e2e4", "x"], (asked, slot))

    def verdict(turn, *moves):
        """compare() for moves with (wins, draws, losses, number of different games)"""
        sim = Simulation.__new__(Simulation)
        sim.fen, sim.tries, sim.tried = f"x {turn}", [(m, m) for m, *_ in moves], {}
        for m, w, d, l, lines in moves:
            t = sim.tried[m] = Tally()
            for i in range(w + d + l):
                t.add(0 if i < w else 1 if i < w + d else 2, i % lines)
        return [r["uci"] + "-" * r["behind"] + "?" * (not r["judged"]) for r in sim.compare()]
    clear = (("a", 40, 100, 60, 200), ("b", 100, 80, 20, 200), ("c", 98, 80, 22, 200))
    check("the best move first, only the clear loser is behind", verdict("w", *clear) == ["b", "c", "a-"], verdict("w", *clear))
    check("for Black the other way round", verdict("b", *clear) == ["a", "c-", "b-"], verdict("b", *clear))
    check("equal games do not make a verdict", verdict("w", ("a", 200, 0, 0, 2), ("b", 60, 80, 60, 200), ("c", 0, 0, 0, 1)) == ["b", "a?", "c?"])
    rng, wrong = random.Random(3), 0
    for _ in range(400):        # six equal moves: one of them is called worse in at most 5 %
        rows = [(str(i), *(lambda x: (x.count(0), x.count(1), x.count(2)))(rng.choices((0, 1, 2), (3, 4, 3), k=100)), 100) for i in range(6)]
        wrong += any("-" in v for v in verdict("w", *rows))
    check("six equal moves are seldom told apart", wrong <= 28, wrong)


def first_plies(c):
    """The varied plies: a search deep enough, once for each position, within the handicaps."""
    from simulate import VARY_NODES, Simulation
    # the rim drops after this move, and only c3d2 holds: 10,000 nodes chose f7f6 and g7g5, which lose
    fen = "r6r/pppk1ppp/2n1p3/1Q1p1q2/3PnB2/2b1PN2/PPPRKPPP/7R b - - 1 12"
    c("/api/sim/start", {"games": 20, "workers": 2, "movetime": 1, "vary": 1, "fen": fen})
    s = c.until("/api/sim", lambda s: not s["running"], 60)
    x = c("/api/sim/explore", {"moves": []})
    check("a move that loses is not among the random first ones", s["done"] == 20 and s["ply"] == 1
          and [r["uci"] for r in x["next"]] == ["c3d2"], x["next"])
    asked = []

    def run(games, a, b, swap, answer, fen=play.td.START_FEN, back=False):
        """The jobs after openings(), with answer in place of the engines, and what was asked."""
        def results(work, tasks):
            asked.append(sorted((t["slot"], t["go"]) for t in tasks))
            for t in tasks[::-1] if back else tasks:        # the workers answer in any order
                yield (t["key"], *answer(t))
        asked.clear()
        sim = Simulation.__new__(Simulation)
        sim.fen, sim.vary, sim.window, sim.rng = fen, 3, 40, random.Random(5)
        sim.root, sim.before = fen, ()
        sim.stopping, sim.lock, sim.results, sim.games, sim.faults = threading.Event(), threading.Lock(), results, [], 0
        sim.jobs = [{"sides": [a, b], "start": [], "a_white": not (swap and i % 2)} for i in range(games)]
        sim.openings()
        return sim, list(asked)

    def two(t):         # two good moves everywhere, but the game is over after e2e4 e7e5
        return [] if t["moves"] == ("e2e4", "e7e5") else (("e2e4", "d2d4"), ("e7e5", "d7d5"), ("g1f3", "b1c3"))[len(t["moves"])], None
    full, weak = {"nodes": None, "vary": ""}, {"nodes": 30, "vary": " depth 5"}
    sim, gos = run(400, full, full, False, two)
    jobs = sim.jobs
    check("one search for each position, and never too many nodes", [len(g) for g in gos] == [1, 2, 4]
          and {go for g in gos for _, go in g} == {f"go nodes {VARY_NODES}"}, gos)
    check("every game gets its moves, and none after its end", all(len(j["start"]) == 2 if j["start"][:2] == ["e2e4", "e7e5"]
          else len(j["start"]) == 3 for j in jobs) and len({tuple(j["start"]) for j in jobs}) == 7, jobs[:3])
    check("the same seed gives the same first moves, whichever worker is faster",
          [j["start"] for j in jobs] == [j["start"] for j in run(400, full, full, False, two, back=True)[0].jobs])
    # each side searches its own moves: the answers name the side that was asked
    for name, fen, first in (("White", play.td.START_FEN, True), ("Black", play.td.START_FEN.replace(" w ", " b "), False)):
        sim, gos = run(40, full, weak, True, lambda t: ([f"{t['slot']}x", f"{t['slot']}y"], None), fen)
        check(f"every engine chooses its own first moves, {name} begins", len(sim.jobs) == 40 and all(
              [m[0] for m in j["start"]] == ["0" if j["a_white"] == (first == (k % 2 == 0)) else "1" for k in range(3)] for j in sim.jobs), sim.jobs[:2])
    # 30 nodes for each of the six lines
    check("a handicap holds in the varied plies, for the side that has it", gos[0] == [(0, f"go nodes {VARY_NODES}"), (1, "go nodes 180 depth 5")]
          and all({go for slot, go in g if slot} == {"go nodes 180 depth 5"} for g in gos), gos)
    sim, _ = run(100, full, full, False, lambda t: ([], "Engine failure (x)") if t["moves"] == ("e2e4", "d7d5") else two(t))
    check("a failure in one position is counted, and the other games go on", 3 <= sim.faults == 100 - len(sim.jobs) < 50
          and sim.fault == "Engine failure (x)", sim.faults)
    try:
        run(100, full, full, False, lambda t: ([], "Engine failure (x)"))
        check("an engine that always fails stops all", False)
    except RuntimeError as e:
        check("an engine that always fails stops all", "too often" in str(e), e)
    old, simulate.player, simulate.good_moves = (simulate.player, simulate.good_moves), lambda *_: types.SimpleNamespace(new_game=lambda: None), lambda *_: ["e2e4", "a1a1"]
    got = simulate.vary_one({"key": 1, "slot": 0, "spec": {}, "fen": play.td.START_FEN, "moves": (), "go": "", "window": 40})
    simulate.player, simulate.good_moves = old
    check("an illegal move there is a failure too", got == (1, [], "Illegal move a1a1"), got)
    old, simulate.VARY_GAMES, simulate.VARY_SHARE = (simulate.VARY_GAMES, simulate.VARY_SHARE), 1, 1000
    gos = run(100, full, full, False, two)[1]
    simulate.VARY_GAMES, simulate.VARY_SHARE = old
    check("the positions of a ply share its nodes", [g[0][1] for g in gos] == ["go nodes 100000", "go nodes 50000", "go nodes 25000"], gos)


def kept_simulations(c):
    from simulate import KEEP_RUNS, Simulation, margin
    check("the margin: 100, 50, 50 is +-6.0 points, two wins say little, equal games count once",
          round(margin(100, 50, 50, 200), 3) == 0.06 and margin(2, 0, 0, 2) > 0.5 and margin(200, 0, 0, 1) > 0.5, margin(100, 50, 50, 200))
    for _ in range(KEEP_RUNS + 1):
        c("/api/sim/start", {"games": 1, "moves": ["e2e4"], "vary": 0, "a": {"nodes": 20}, "b": {"nodes": 20}})
        s = c.until("/api/sim", lambda s: not s["running"])
    ids = [r["id"] for r in s["runs"]]
    check("the last simulations stay, newest first", len(ids) == KEEP_RUNS and ids == sorted(ids, reverse=True) and s["line"] == ["e4"], ids)
    x = c("/api/sim/explore", {"run": ids[-1], "moves": [], "result": "*"})
    check("a filter for the games of an older one", x["n"] == 1 and x["found"] == 0 == len(x["games"]), x)
    c("/api/sim/forget", {"run": ids[-1]})
    c("/api/sim/explore", {"run": ids[-1]}, 400)
    c(f"/api/sim.pgn?run={ids[-1]}", code=404)
    fake = Simulation.__new__(Simulation)
    fake.games, fake.faults, stopped = [], 0, 0
    for _ in range(3):
        try:
            fake.add({"why": "Engine failure (engine exited)"})
        except RuntimeError:
            stopped += 1
    check("games that an engine error ended do not count, and the third one stops all", stopped == 1 and not fake.games, stopped)


def main():
    notation()
    server, close = play.make_server(os.path.abspath(sys.argv[1]), 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    c = Client(server.server_port)
    try:
        good = f"127.0.0.1:{c.port}"
        c("/api/play", Host="rebind.example", code=403)
        c("/", Host=f"rebind.example:{c.port}", code=403)
        c("/api/play/new", {}, Origin="http://other.example", code=403)
        c("/api/play/new", {}, Origin=f"http://rebind.example:{c.port}", Host=f"rebind.example:{c.port}", code=403)
        c("/api/play/new", {}, Origin=f"http://{good}")
        check("only this server's own page may ask", True)
        outside(c)
        files(c, server)
        rules(c)
        fuzz(c)
        game(c)
        levels(c)
        clocks(c)
        crashes(c, server)
        analysis(c, server.analysis)
        forced_reply(c)
        pages(c, server)
        whole_games(c)
        different_games()
        simulation(c, server.lots)
        first_plies(c)
        ends(os.path.abspath(sys.argv[1]))
        compared(c)
        kept_simulations(c)
    except AssertionError as e:
        check("answers", False, e)
    finally:
        server.shutdown()
        close()
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
