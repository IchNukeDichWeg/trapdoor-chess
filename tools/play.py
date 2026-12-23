"""tools/play.py -- play against the engine in a browser, on this machine.

    python3 tools/play.py [--port 8765] [--engine build/trapdoor] [--net nets/X.nnue]

then open http://127.0.0.1:8765. The engine plays with its built-in net. The oracle (oracle/trapdoor.py) referees,
as in tools/match.py: the page only proposes moves, and the engine only
answers. One game at a time; the server listens on 127.0.0.1 only.
"""

import argparse
import http.server
import json
import os
import re
import subprocess
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import trapdoor as td  # noqa: E402
from match import insufficient  # noqa: E402

PAGE = os.path.join(ROOT, "tools", "play.html")
LEVELS = {"1": "go movetime 100", "2": "go movetime 500", "3": "go movetime 2000",
          "4": "go movetime 5000"}   # thinking time per move, one thread


class Engine:
    """One UCI engine process; every call holds the lock."""

    def __init__(self, path, net):
        self.path, self.net = path, net
        self.lock = threading.Lock()
        self.start()

    def start(self):
        self.proc = subprocess.Popen([self.path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     text=True, bufsize=1, cwd=ROOT)
        self.send("uci")
        builtin = any("name EvalFile" in l and "<builtin>" in l for l in self.wait("uciok"))
        self.eval = {None: "built-in net" if builtin else "hand-written eval",
                     "<empty>": "hand-written eval"}.get(self.net) or os.path.basename(self.net)
        if self.net:
            self.send(f"setoption name EvalFile value {self.net}")
        self.send("isready")
        for line in self.wait("readyok"):
            if line.startswith("info string error"):
                self.proc.kill()        # not a game with another eval than the page says
                raise RuntimeError(line)

    def send(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def wait(self, prefix):
        lines = []
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("the engine exited")
            line = line.strip()
            lines.append(line)
            if line.startswith(prefix):
                return lines

    def think(self, start_fen, moves, go, new_game):
        """bestmove plus the last info line's depth, score (side to move), nodes, pv."""
        def ask():
            if new_game:
                self.send("ucinewgame")
            self.send("isready")
            self.wait("readyok")
            self.send(f"position fen {start_fen}" + (" moves " + " ".join(moves) if moves else ""))
            self.send(go)
            return self.wait("bestmove")

        with self.lock:
            try:
                lines = ask()
            except (OSError, RuntimeError):     # the engine died: a new one, once
                self.proc.kill()
                self.proc.wait()
                self.start()
                lines = ask()
        info = {}
        for line in lines:
            m = re.match(r"info depth (\d+) score (cp|mate) (-?\d+) nodes (\d+).*? pv (.*)", line)
            if m:
                info = {"depth": int(m[1]), "kind": m[2], "score": int(m[3]),
                        "nodes": int(m[4]), "pv": m[5].split()}
        return lines[-1].split()[1], info


def san(pos, m, children):
    """Standard algebraic notation for move m in pos (children = legal_children)."""
    if m >> 16:   # a promotion in place first: b2=Q, then the move, among the moves after it
        s, new = td.in_place(m)
        after = pos._promoted(s, new)
        rest = [(mv & 0xFFFF, c) for mv, c in children if mv >> 16 == m >> 16]
        return f"{td.sq_name(s)}={td.PIECE_CHARS[new].upper()}, " + san(after, m & 0xFFFF, rest)
    children = [(mv, c) for mv, c in children if not mv >> 16]
    frm, to, promo = m & 63, (m >> 6) & 63, m >> 12
    piece = pos.piece_at(frm)[1]
    child = next(c for mv, c in children if mv == m)
    if piece == td.KING and abs((frm & 7) - (to & 7)) == 2:
        s = "O-O" if (to & 7) == 6 else "O-O-O"
    else:
        capture = pos.piece_at(to) is not None or (piece == td.PAWN and (frm & 7) != (to & 7))
        if piece == td.PAWN:
            s = (td.sq_name(frm)[0] + "x" if capture else "") + td.sq_name(to)
            if promo:
                s += "=" + td.PIECE_CHARS[promo].upper()
        else:
            twins = [mv for mv, _ in children if (mv >> 6) & 63 == to and mv != m
                     and pos.piece_at(mv & 63)[1] == piece]
            dis = ""
            if twins:
                if all((mv & 63) & 7 != frm & 7 for mv in twins):
                    dis = td.sq_name(frm)[0]
                elif all((mv & 63) >> 3 != frm >> 3 for mv in twins):
                    dis = td.sq_name(frm)[1]
                else:
                    dis = td.sq_name(frm)
            s = td.PIECE_CHARS[piece].upper() + dis + ("x" if capture else "") + td.sq_name(to)
    if child.result is None and child.in_check():
        s += "+" if child.legal_children() else "#"
    return s


class Session:
    def __init__(self, engine):
        self.engine = engine
        self.lock = threading.Lock()
        self.new("w", "2")

    def new(self, color, level):
        self.color = "b" if color == "b" else "w"
        self.level = level if level in LEVELS else "2"
        self.game = td.Game(td.START_FEN)
        self.moves, self.sans = [], []
        self.info = {}
        self.fresh = True   # the engine gets ucinewgame before its first search

    def status(self):
        st = self.game.status()
        if st is None and insufficient(self.game.pos):
            st = ("1/2-1/2", "Insufficient material")
        return st

    def push(self, uci):
        pos = self.game.pos
        children = pos.legal_children()
        m = next((mv for mv, _ in children if td.move_uci(mv) == uci), None)
        if m is None:
            raise ValueError(f"illegal move {uci}")
        self.sans.append(san(pos, m, children))
        self.game.push_uci(uci)
        self.moves.append(uci)

    def undo(self):
        """Take back the last move of each side, so it is the player's move again."""
        lo = 0 if self.color == "w" else min(1, len(self.moves))   # keep the engine's first move
        n = max(lo, len(self.moves) - (2 if self.to_move() == self.color else 1))
        if n < len(self.moves):
            game = td.Game(td.START_FEN)
            for u in self.moves[:n]:
                game.push_uci(u)
            self.game = game
            self.moves, self.sans = self.moves[:n], self.sans[:n]
            self.info = {}

    def engine_move(self):
        if self.status() or self.to_move() == self.color:
            return
        white = self.to_move() == "w"
        best, info = self.engine.think(td.START_FEN, self.moves, LEVELS[self.level], self.fresh)
        self.fresh = False
        if info:   # the score is from the engine's side; the page shows White's view
            info["white"] = info["score"] if white else -info["score"]
        self.info = info
        self.push(best)

    def to_move(self):
        return "w" if self.game.pos.turn == td.WHITE else "b"

    def state(self):
        pos = self.game.pos
        st = self.status()
        board = []
        for s in range(64):
            pc = pos.piece_at(s)
            board.append(None if pc is None else
                         (td.PIECE_CHARS[pc[1]].upper() if pc[0] == td.WHITE else td.PIECE_CHARS[pc[1]]))
        legal = [] if st else [td.move_uci(m) for m in pos.legal_moves()]
        check = None
        if not st and pos.in_check():
            check = td.sq_name(pos.king_sq(pos.turn))
        info = self.info
        return {"board": board, "turn": self.to_move(), "you": self.color, "level": self.level,
                "legal": legal, "moves": self.moves, "san": self.sans,
                "countdown": pos.countdown, "dropped": pos.dropped, "check": check,
                "result": st[0] if st else None, "termination": st[1] if st else None,
                "last": self.moves[-1] if self.moves else None, "fen": pos.fen(), "info": info}


def make_handler(session):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.reply(200, open(PAGE, "rb").read(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                with session.lock:
                    self.reply(200, json.dumps(session.state()))
            else:
                self.reply(404, "{}")

        def do_POST(self):
            # only this page may post: a page from another site cannot move or reset the game
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            if origin is not None and origin.split("://", 1)[-1] != host:
                return self.reply(403, json.dumps({"error": "cross-site request"}))
            n = int(self.headers.get("Content-Length") or 0)
            try:
                req = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(req, dict):
                    raise ValueError
            except ValueError:
                return self.reply(400, json.dumps({"error": "bad json"}))
            try:
                with session.lock:
                    if self.path == "/api/new":
                        session.new(req.get("color", "w"), str(req.get("level", "2")))
                    elif self.path == "/api/move":
                        if session.status() or session.to_move() != session.color:
                            raise ValueError("not your move")
                        session.push(str(req.get("uci", "")))
                    elif self.path == "/api/engine":
                        session.engine_move()
                    elif self.path == "/api/undo":
                        session.undo()
                    elif self.path == "/api/level":
                        if str(req.get("level")) in LEVELS:
                            session.level = str(req["level"])
                    else:
                        return self.reply(404, "{}")
                    self.reply(200, json.dumps(session.state()))
            except (ValueError, RuntimeError, OSError) as e:
                self.reply(400, json.dumps({"error": str(e)}))

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--engine", default=os.path.join(ROOT, "build", "trapdoor"))
    ap.add_argument("--net", help="NNUE file (default: the net in the engine; none = hand eval)")
    args = ap.parse_args()
    args.engine = os.path.abspath(args.engine)
    if args.net == "none":
        args.net = "<empty>"
    elif args.net is not None:
        args.net = os.path.abspath(args.net)
    if not os.path.exists(args.engine):
        raise SystemExit(f"{args.engine} is missing: run make release first")
    try:
        session = Session(Engine(args.engine, args.net))
    except RuntimeError as e:
        raise SystemExit(str(e))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(session))
    print(f"engine {os.path.relpath(args.engine, ROOT)}, {session.engine.eval}")
    print(f"open http://127.0.0.1:{args.port}  (Ctrl-C stops)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        session.engine.proc.kill()


if __name__ == "__main__":
    main()
