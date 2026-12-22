"""tests/test_netfile.py -- train.write_net and the learning rate, without PyTorch.

    python3 tests/test_netfile.py build/trapdoor

Random float weights of the size training gives go through write_net; the
engine's `eval` must be within 4 cp of the same net in floating point (the
limit train.py uses for a real net).
"""
import os
import random
import sys
import tempfile
import types

import numpy as np

from engine import ROOT
import trapdoor as td
from test_nnue import COUNTS, INPUTS, KING_BUCKET, L1, L2, STACKS, evals, parse, doomable

sys.path.insert(0, os.path.join(ROOT, "tools"))
import train  # noqa: E402


def score(w, fen):
    """the float model of train.py's forward(), written out again"""
    pieces, white, count = parse(fen)
    half = []
    for me in (white, not white):
        king = next(s for s, c in pieces if c == ("K" if me else "k"))
        rank, mirror = king // 8 if me else 7 - king // 8, king % 8 > 3
        bucket = KING_BUCKET[count == 0, rank, 7 - king % 8 if mirror else king % 8]
        v = w["bias"] + w["count"][count]
        for s, c in pieces:
            r, f = s // 8 if me else 7 - s // 8, 7 - s % 8 if mirror else s % 8
            v = v + w["ft"][bucket * 768 + ("pnbrqk".index(c.lower()) + (0 if c.isupper() == me else 6)) * 64 + r * 8 + f]
        half.append(np.clip(v, 0, 1) ** 2)
    n = len(pieces)
    s = (0 if count > 16 else 1 if count > 8 else 2 if count > 4 else 3) if count \
        else 4 if n > 15 else 5 if n > 10 else 6 if n > 6 else 7
    h1 = np.clip(w["w1"][s] @ np.concatenate(half) + w["b1"][s], 0, 1)
    h2 = np.clip(w["w2"][s] @ h1 + w["b2"][s], 0, 1)
    return float(h2 @ w["w3"][s] + w["b3"][s]) * train.SCALE


def main():
    r, h = np.random.default_rng(1), 64
    u = lambda a, *shape: r.uniform(-a, a, shape)
    w = {"ft": u(0.12, INPUTS + 1, h), "bias": u(0.4, h), "count": u(0.2, COUNTS, h),
         "w1": u(0.3, STACKS, L1, 2 * h), "b1": u(0.4, STACKS, L1), "w2": u(0.5, STACKS, L2, L1),
         "b2": u(0.4, STACKS, L2), "w3": u(0.6, STACKS, L2), "b3": u(0.5, STACKS)}
    fens = [f for f in open(os.path.join(ROOT, "tests", "fixtures", "small.fens")).read().split("\n")[:-1]
            if not doomable(f)][:300]
    # the fixture has no full board after the drop, so stacks 4 and 5 come from random games
    rng, full = random.Random(3), {4: [], 5: []}
    while min(map(len, full.values())) < 30:
        p = td.Position(td.START_FEN)
        while p.countdown and not p.status():
            inside = [c for c in p.legal_children() if 0 < (c[0] >> 6 & 7) < 7 and 0 < (c[0] >> 9 & 7) < 7]
            p = rng.choice(inside or p.legal_children())[1]
        n = len(parse(p.fen())[0])
        if not p.status() and n > 10:
            full[4 if n > 15 else 5].append(p.fen())
    fens += full[4][:30] + full[5][:30]
    with tempfile.TemporaryDirectory() as tmp:
        path = train.write_net(w, os.path.join(tmp, "x"))
        got = evals(sys.argv[1], path, fens)
    if isinstance(got, str):
        sys.exit(f"netfile: FAILED {got}")
    off = [abs(g - score(w, f)) for g, f in zip(got, fens)]
    ok = np.mean(off) < 4 and len(set(got)) > 100
    print(f"  {'ok  ' if ok else 'FAIL'} write_net: {len(fens)} evals within {np.mean(off):.2f} cp of the "
          f"float weights on average, {max(off):.1f} at most, {len(set(got))} different")
    a = types.SimpleNamespace(lr=1.0)
    lrs = [train.rate(s, 40000, a) for s in range(40000)]
    ok2 = lrs[0] == 0.001 and max(lrs) == 1.0 and abs(lrs[-1] - 0.01) < 1e-3 and \
        lrs[999] == 1.0 and all(x >= y for x, y in zip(lrs[1000:], lrs[1001:]))
    print(f"  {'ok  ' if ok2 else 'FAIL'} learning rate: up in 1,000 steps, then down to a hundredth")
    sys.exit(not (ok and ok2))


if __name__ == "__main__":
    main()
