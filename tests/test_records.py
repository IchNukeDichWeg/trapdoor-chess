"""tests/test_records.py -- the score, depth and move of every record of a game.

    python3 tests/test_records.py build/trapdoor

datagen plays a few games; `go nodes N` on the same moves in a fresh engine
must give the move, score and depth each record holds.
"""
import os
import struct
import subprocess
import sys
import tempfile

from engine import ROOT  # noqa: F401  (sets the path)
import trapdoor as td

REC = struct.Struct("<Q16sIhHHBBbBBB")
GAMES, SEED, NODES, MATE = 12, 1, 300, 32000


def main():
    engine = sys.argv[1]
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "a")
        subprocess.run([engine, f"datagen {path} {GAMES} {SEED} {NODES}"], capture_output=True, timeout=300)
        recs = list(REC.iter_unpack(open(path, "rb").read()[16:]))
    script, want, moves, game = [], [], [], None
    for r in recs:
        if r[2] != game:
            game, moves = r[2], []
            script.append("ucinewgame")
        u = td.sq_name(r[4] & 63) + td.sq_name(r[4] >> 6 & 63) + " nbrq"[r[4] >> 12].strip()
        if r[10]:
            script += [f"position startpos moves {' '.join(moves)}", f"go nodes {NODES}"]
            s = r[3]
            score = ["mate", str((MATE - s + 1) // 2)] if s > MATE - 1000 else \
                ["mate", str(-((MATE + s + 1) // 2))] if s < 1000 - MATE else ["cp", str(s)]
            want.append((u, r[10], score))
        moves.append(u)
    out = subprocess.run([engine], input="\n".join(script + [""]), capture_output=True, text=True,
                         timeout=300).stdout
    got, last = [], (1, ["cp", "0"])
    for w in map(str.split, out.splitlines()):
        if w[:2] == ["info", "depth"]:
            last = int(w[2]), w[w.index("score") + 1:][:2]
        elif w[:1] == ["bestmove"]:
            got.append((w[1], *last))
            last = (1, ["cp", "0"])
    bad = [(i, a, b) for i, (a, b) in enumerate(zip(want, got)) if a != b]
    for b in bad[:3]:
        print("  ", b)
    ok = not bad and len(want) == len(got) > 0
    print(f"records: {len(want)} searched records, {len(bad)} differ from go: {'ok' if ok else 'FAILED'}")
    sys.exit(not ok)


if __name__ == "__main__":
    main()
