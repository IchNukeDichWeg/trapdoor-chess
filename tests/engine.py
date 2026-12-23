"""tests/engine.py -- a small driver for the engine's text protocol.

Shared by the test suites. Every suite takes the engine binary as its first
argument, so the planted-bug runner can point the same suite at a broken
build.
"""

import os
import subprocess
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
import trapdoor as td  # noqa: E402


# The engine starts with its built-in net. The suites that look at the search or
# the rules use the hand-written eval: their positions and planted bugs were chosen
# with it, and it is faster on the slow builds.
HAND = "setoption name EvalFile value <empty>"

TIMEOUT = 120   # seconds without a reply line before the engine counts as hung


def record_uci(r):
    """The move of a training record (src/data.h, unpacked as <Q16sIhHHBBbBBB)."""
    move, black, pawn = r[4], r[7] & 1, r[11] >> 2
    if pawn:
        move |= ((pawn & 7) + (8 if black else 48) | (pawn >> 3) << 6) << 16
    return td.move_uci(move)


class Engine:
    def __init__(self, path):
        self.proc = subprocess.Popen([path], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True, bufsize=1)
        self.send(HAND)

    def send(self, line):
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def readline(self):
        # a watchdog kills a hung engine, which ends the blocking read; select()
        # cannot do this because the text pipe buffers lines it already read
        hung = []
        dog = threading.Timer(TIMEOUT, lambda: (hung.append(1), self.proc.kill()))
        dog.start()
        try:
            line = self.proc.stdout.readline()
        finally:
            dog.cancel()
        if hung:
            raise RuntimeError(f"engine hung (no reply for {TIMEOUT} s)")
        if not line:
            raise RuntimeError("engine exited (crash or assert)")
        return line.rstrip("\n")

    def until(self, prefix):
        """Lines up to and including the first one starting with prefix. An
        error line (a rejected FEN or move) raises, after the reply has been
        read to its end so the next command starts in step."""
        out, error = [], None
        while True:
            line = self.readline()
            if line.startswith("info string error"):
                error = error or line
                continue
            out.append(line)
            if line.startswith(prefix):
                if error:
                    raise RuntimeError(error)
                return out

    def position(self, fen, moves=()):
        """Sets the position and waits for the engine to confirm it, so a
        rejected FEN or move raises here instead of desyncing later replies."""
        cmd = f"position fen {fen}"
        if moves:
            cmd += " moves " + " ".join(moves)
        self.send(cmd)
        self.send("isready")
        self.until("readyok")

    def divide(self, depth):
        """{move: leaves}; raises on a repeated root move or a total that
        is not the sum of the lines."""
        self.send(f"divide {depth}")
        out = {}
        for line in self.until("Nodes searched:"):
            if line.startswith("Nodes searched:"):
                total = int(line.split(":")[1])
            elif ": " in line:
                k, v = line.split(": ")
                if k in out:
                    raise RuntimeError(f"divide lists {k} twice")
                out[k] = int(v)
        if total != sum(out.values()):
            raise RuntimeError(f"divide total {total} != sum {sum(out.values())}")
        return out

    def perft(self, depth):
        self.send(f"perft {depth}")
        lines = self.until("Nodes searched:")
        self.until("time:")
        return int(lines[-1].split(":")[1])

    def state(self):
        """(countdown, result, termination, rkey, ttkey, sorted moves, fen)"""
        self.send("state")
        line = self.readline()
        if line.startswith("info string error"):
            raise RuntimeError(line)
        if not line.startswith("state "):
            raise RuntimeError(f"unexpected reply: {line}")
        head, moves, fen = line.split(" | ")
        parts = head.split(" ", 4)
        cd, res, rest = int(parts[1]), parts[2], " ".join(parts[3:])
        # rest = "<termination> <rkey> <ttkey>"; the termination may hold spaces
        term, rkey, ttkey = rest.rsplit(" ", 2)
        return (cd, None if res == "*" else res, None if term == "-" else term,
                rkey, ttkey, [] if moves == "-" else moves.split(","), fen)

    def close(self):
        try:
            self.send("quit")
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()
            self.proc.wait()
        for pipe in (self.proc.stdin, self.proc.stdout):
            try:
                pipe.close()
            except Exception:
                pass
