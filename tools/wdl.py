"""tools/wdl.py -- fit the win, draw and loss model of UCI_ShowWDL.

    python3 tools/wdl.py data/NAME          # a directory of tools/datagen.py

The model (wdl() in src/search.c): a win is 1 / (1 + exp((a - score) / b)), a loss the
same for -score, and a draw the rest. a and b are quadratic in x = countdown / 24 before
the drop and in x = pieces / 24 after it, kings not counted. The fit maximizes the
likelihood of the game results over the searched positions. One game in five stays out,
and the table compares the model with those games.

Needs numpy. The data must come from the net in use: another net has another score
scale. Prints the two lines for src/search.c.
"""
import glob
import os
import sys

import numpy as np

REC = np.dtype([("occ", "<u8"), ("pieces", "u1", 16), ("game", "<u4"), ("score", "<i2"),
                ("move", "<u2"), ("fullmove", "<u2"), ("countdown", "u1"), ("flags", "u1"),
                ("ep", "i1"), ("halfmove", "u1"), ("depth", "u1"), ("extra", "u1")])
STEPS = 200


def load(path):
    """score, result (0 loss, 1 draw, 2 win), countdown, pieces and game of each record"""
    parts, first = [], 0
    files = sorted(glob.glob(os.path.join(path, "shard_*.tdd")))
    if not files:
        sys.exit(f"no shards in {path}")
    for f in files:
        r = np.fromfile(f, dtype=REC, offset=16)
        game = first + r["game"].astype(np.int64)
        first = game[-1] + 1
        some = (r["depth"] > 0) & (r["extra"] & 3 == 0) & (np.abs(r["score"].astype(int)) < 14000)
        r, game = r[some], game[some]
        men = np.unpackbits(r["occ"].copy().view(np.uint8).reshape(-1, 8), axis=1).sum(1) - 2
        parts.append((r["score"].astype(float), r["flags"] >> 1 & 3, r["countdown"], men, game))
    return [np.concatenate(p) for p in zip(*parts)]


def model(c, x, s):
    poly = np.stack([np.ones_like(x), x, x * x], 1)
    a, b = poly @ c[:3], np.maximum(poly @ c[3:], 5)
    cut = lambda z: 1 / (1 + np.exp(np.clip(z, -40, 40)))
    return cut((a - s) / b), cut((a + s) / b)


def loss(c, x, s, res):
    w, l = model(c, x, s)
    p = np.where(res == 2, w, np.where(res == 0, l, 1 - w - l))
    return -np.mean(np.log(np.maximum(p, 1e-9)))


def fit(x, s, res):
    """Newton steps with numerical derivatives, damped until the loss falls"""
    c, scale = np.array([100.0, 0, 0, 60, 0, 0]), 1.0
    now, h = loss(c, x, s, res), 0.5
    for _ in range(STEPS):
        e = np.eye(6) * h
        up, down = ([loss(c + sign * e[i], x, s, res) for i in range(6)] for sign in (1, -1))
        g = (np.array(up) - down) / (2 * h)
        H = np.empty((6, 6))
        for i in range(6):
            for j in range(i, 6):
                H[i, j] = H[j, i] = (loss(c + e[i] + e[j], x, s, res) - up[i] - up[j] + now) / h ** 2
        d = np.diag(np.abs(np.diag(H)) + 1e-12)
        while scale < 1e9:
            new = c - np.linalg.solve(H + scale * d, g)
            then = loss(new, x, s, res)
            if then < now:
                break
            scale *= 4
        else:
            return c
        done = now - then < 1e-9
        c, now, scale = new, then, scale / 8
        if done:
            return c
    return c


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    s, res, cd, men, game = load(sys.argv[1])
    print(f"{len(s):,} positions of {len(np.unique(game)):,} games")
    held, lines = game % 5 == 0, []
    for name, some, x in (("BEFORE", cd > 0, cd / 24), ("AFTER", cd == 0, np.minimum(men, 24) / 24)):
        t = some & ~held
        c = fit(x[t], s[t], res[t])
        w, l = model(c, x, s)
        poly = np.stack([np.ones(25), np.arange(25) / 24, (np.arange(25) / 24) ** 2], 1)
        if (poly @ c[:3]).min() <= 0 or (poly @ c[3:]).min() < 5:     # wdl() has no check of its own
            sys.exit(f"{name.lower()} the drop: a or b is not positive everywhere, {c}: more games needed")
        share = [np.mean(res[t] == k) for k in (0, 1, 2)]
        flat = -np.mean(np.log(np.array(share)[res[some & held]]))
        print(f"\n{name.lower()} the drop: held-out loss {loss(c, x[some & held], s[some & held], res[some & held]):.4f}"
              f" (without the score {flat:.4f}, on the fitted games {loss(c, x[t], s[t], res[t]):.4f})")
        print("| score | positions | win, model and games | draw | loss |\n|---|---|---|---|---|")
        for lo, hi in ((-9999, -400), (-400, -200), (-200, -100), (-100, -30), (-30, 30), (30, 100), (100, 200),
                       (200, 400), (400, 9999)):
            q = some & held & (s >= lo) & (s < hi)
            if q.sum():
                cells = [f"{100 * m[q].mean():.1f} / {100 * np.mean(res[q] == k):.1f}"
                         for m, k in ((w, 2), (1 - w - l, 1), (l, 0))]
                print(f"| {lo} to {hi} | {q.sum():,} | {' | '.join(cells)} |")
        lines.append(f"static const double WDL_{name}[6] = {{{', '.join(f'{v:.1f}' for v in c)}}};")
    print("\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
