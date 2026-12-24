"""The server of the browser page (tools/play.py, tools/pgn.py, tools/simulate.py), without a
browser: notation, positions from outside, the clocks, analysis, review, simulation, and who may ask.

    python3 tests/test_play.py build/trapdoor
"""

import json
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import pgn  # noqa: E402
import play  # noqa: E402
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
    for path in ("/../play.py", "/..%2fplay.py", "/play.py", "/style.py"):
        c(path, code=404)
    check("the pages", all(c(p) for p in ("/", "/app.js", "/style.css")))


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
    c("/api/analysis/live", {"id": 3, "depth": 5, "net": "hand-written eval"})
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


def simulation(c, lots):
    c("/api/sim/start", {"games": 12, "workers": 2, "clock": {"base": 0.3, "inc": 0.01}, "a": {}, "b": {"nodes": 30}})
    c("/api/sim/start", {"games": 1, "movetime": 1}, 400)
    vary = [side["vary"] for side in lots.sim.jobs[0]["sides"]]
    check("a handicap holds in the varied plies", vary == ["go nodes 10000", "go nodes 30"], vary)
    s = c.until("/api/sim", lambda s: not s["running"], 60)
    check("12 games, the full engine beats 30 nodes", s["done"] == 12 == sum(s["white"]) == sum(s["a"]) and not s["error"]
          and s["a"][0] >= 9 and s["distinct"] > 6, s)
    x = c("/api/sim/explore", {"moves": []})
    check("the explorer counts every game", sum(sum(r["wdl"]) for r in x["next"]) == 12 == len(x["games"]), x["next"])
    one = c("/api/sim/explore", {"moves": [x["next"][0]["uci"]]})
    check("one move further", one["n"] == sum(x["next"][0]["wdl"]), one["n"])
    games, bad = pgn.split_games(c("/api/sim.pgn")), 0
    for heads, body in games:
        moves, result, err = pgn.read_moves(td.START_FEN, body)
        g = td.Game()
        for u in moves:
            g.push_uci(u)
        over = play.Lab.over((g.pos, g.keys, ()))
        bad += bool(err) or result != heads["Result"] or (over[0] if over else None) != result
    check("their PGN ends with the same results in the oracle", len(games) == 12 and not bad, bad)
    c("/api/sim/start", {"games": 500, "workers": 2, "movetime": 20, "vary": 0})
    t = time.monotonic()
    c("/api/sim/stop", {})
    s = c.until("/api/sim", lambda s: not s["running"])
    check("stop", time.monotonic() - t < 5 and s["done"] < 500, s["done"])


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
        game(c)
        analysis(c, server.analysis)
        simulation(c, server.lots)
        kept_simulations(c)
    except AssertionError as e:
        check("answers", False, e)
    finally:
        server.shutdown()
        close()
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
