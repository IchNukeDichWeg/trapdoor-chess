"""tools/levels.py -- how far apart the levels of the Play page are.

    python3 tools/levels.py             # every level against the one below it, about 3 minutes
    python3 tools/levels.py 300 1 2 3   # 300 games for each step of levels 1 to 3

Level 0 is a player that moves at random. The levels have node or depth limits and no clock, so
the load of the computer does not matter. Only two games run at once. Many games are drawn, and
the levels play only each other here: the numbers do not say what rating a level has.
"""

import math
import multiprocessing
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from match import insufficient, td  # noqa: E402
from play import LEVELS, Engine, choose, note, plan  # noqa: E402

ENGINE = os.path.join(ROOT, "build", "trapdoor")
MAX_PLIES = 400


class Side:
    def __init__(self, level, seed):
        self.level, self.rng, self.engine = level, random.Random(seed), Engine(ENGINE)

    def move(self, game, moves, fresh):
        if not self.level:
            return self.rng.choice([td.move_uci(m) for m in game.pos.legal_moves()])
        go, lines, error = plan(self.level, len(moves) // 2)
        seen = {}
        best = self.engine.search({"MultiPV": lines, "Hash": 16}, td.START_FEN, moves, "go" + go,
                                  lambda k: note(seen, k), new_game=fresh)
        return choose(seen, error, self.rng) or best if error else best


def games(job):
    """The points of the higher level in n games, and the openings of 8 plies."""
    low, high, n, seed = job
    sides, points, openings = (Side(high, seed), Side(low, seed + 1)), [], set()
    for i in range(n):
        game, moves = td.Game(), []
        while not (st := game.status()) and not insufficient(game.pos) and len(moves) < MAX_PLIES:
            u = sides[(len(moves) + i) % 2].move(game, moves, len(moves) < 2)
            game.push_uci(u)
            moves.append(u)
        x = {"1-0": 1, "0-1": 0}.get(st[0], 0.5) if st else 0.5
        points.append(1 - x if i % 2 else x)
        openings.add(tuple(moves[:8]))
    for s in sides:
        s.engine.end()
    return low, points, openings


def main():
    args = [int(a) for a in sys.argv[1:]]
    count, levels = (args or [0])[0], args[1:] or [0, *LEVELS]
    steps = list(zip(levels, levels[1:]))
    jobs = [(low, high, (count or (300 if high < 9 else 60)) // 2, 1000 * high + half) for half in (0, 500) for low, high in steps]
    seen = {low: ([], set()) for low, _ in steps}
    with multiprocessing.get_context("spawn").Pool(2) as pool:
        for k, (low, points, openings) in enumerate(pool.imap_unordered(games, jobs), 1):
            seen[low][0].extend(points)
            seen[low][1].update(openings)
            print(f"\r{k} of {len(jobs)} parts " if sys.stderr.isatty() else f"{k} of {len(jobs)} parts\n", end="", file=sys.stderr, flush=True)
    print("\n| Level | against | Games | Score | Elo | Different openings |\n|---|---|---|---|---|---|")
    for low, high in steps:
        points, openings = seen[low]
        n = len(points)
        mean = sum(points) / n
        p = min(max(mean, 0.5 / n), 1 - 0.5 / n)
        slope = 400 / math.log(10) / (p * (1 - p))
        error = 1.96 * math.sqrt(sum((x - mean) ** 2 for x in points)) / n * slope
        print(f"| {high} | {low or 'random moves'} | {n} | {100 * mean:.1f}% | {400 * math.log10(p / (1 - p)):+.0f} +/- {error:.0f} | {len(openings)} |")


if __name__ == "__main__":
    main()
