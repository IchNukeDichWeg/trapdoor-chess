"""tools/box_plan.py -- turns a deadline into a queue for tools/box_queue.py.

    python3 tools/box_plan.py --until "24.12 13:00"                  # writes runs/box/queue.json
    python3 tools/box_plan.py --until "24.12 13:00" --show           # only the table
    python3 tools/box_plan.py --until "24.12 13:00" --show --cpus 96 --gpu    # for a box not rented yet
    python3 tools/box_plan.py --until "22:00" --smoke DIR            # minutes instead of hours, for a dry run

The rates come from build/box.json (tools/box_rates.py). For a box that nobody has
measured they are the estimates of ESTIMATE below, and the table says so.

One round is: self-play data, two nets from it, a match for each on a real clock, the
better one becomes the base. With less than ROUND_TWO hours there is one round, else
two, the second with the winner of the first. While a net trains on the GPU the CPUs
play the search campaign; it gives way when a net is ready to be tested. Then the
numbers of the search are tuned, and the last hours belong to a match of fixed size of
everything together against the frozen reference engine. More self-play data fills
whatever is left, for the round after this one.

The reference engine is engines/base/trapdoor: the old search and the old net, but with
the current rules. Build it with tools/freeze.sh before the queue starts.
"""

import argparse
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import box_queue  # noqa: E402
from cores import cpu_limit  # noqa: E402

NET = "nets/v12k200_df2c80e038b1.nnue"
OPENINGS = "openings/trapdoor_2-6_seed3_bal200.epd"
CAMPAIGN = "m10"
ROUND_TWO = 14      # hours from which a second round of data pays
GPU_CPUS = 8        # threads kept for the trainer while the CPUs play
EPOCHS = 20
MOST = (90e6, 450e6)    # searched positions of a first round, and of all rounds: v1 and v2
                    # together (212M training positions) were no better than v2 alone (152M)
PACK = 1.5e6        # records per second (ESTIMATE until measured)
USED = 0.60         # training positions per searched one (v2: 0.61 of all records)
REAL_GAMES_H = 320  # games per hour and worker at 5+0.05 (Apple M5 Pro: 0.8 games/s, 9 workers)

# per CPU thread, for a server CPU with two threads per core. ESTIMATES from the rates of
# the Apple M5 Pro in docs/results.md, nothing here was measured on such a machine
ESTIMATE = {"positions": 120, "match_games_h": 690}
ESTIMATE_TRAIN = {"cuda": {256: 2_000_000, 512: 1_300_000}, "cpu": {256: 3_000, 512: 1_700}}   # cpu: per thread

# the numbers the tuning starts from: NAME=START,MIN,MAX,STEP
PARAMS = ["MarginPct=80,25,300,6", "TimeMoves=22,5,100,2", "TimeNext=60,10,200,6", "TimeDrop=30,0,200,10"]


def rates(a):
    path = os.path.join(ROOT, "build", "box.json")
    if not a.cpus and os.path.exists(path):
        with open(path) as f:
            r = json.load(f)
        return {"cpus": r["cpus"], "positions": r["positions"], "match_games_h": r["match_games_h"],
                "pack": r.get("pack", PACK), "gpu": r.get("device") == "cuda", 256: r.get("train_256"), 512: r.get("train_512")}, True
    cpus = a.cpus or cpu_limit()
    train = ESTIMATE_TRAIN["cuda" if a.gpu else "cpu"]
    many = 1 if a.gpu else cpus
    return {"cpus": cpus, "positions": ESTIMATE["positions"] * cpus,
            "match_games_h": ESTIMATE["match_games_h"] * cpus, "pack": PACK, "gpu": a.gpu, **{h: v * many for h, v in train.items()}}, False


def share_of_jobs(r):
    """the rates belong to all threads; the queue keeps some for the trainer and one for itself"""
    left = max(1, r["cpus"] - (GPU_CPUS if r["gpu"] else 0))
    part = (left - 1 if left > 2 else left) / r["cpus"]
    return {**r, "positions": r["positions"] * part, "match_games_h": r["match_games_h"] * part}


class Plan:
    def __init__(self, r, hours, smoke, tag):
        self.r, self.hours, self.smoke, self.jobs, self.rows = r, hours, smoke, [], []
        self.seed = 101 + 10 * (ord(tag) - ord("a"))    # the same seed would give the same games
        self.keep = 0       # hours that jobs before the last ones must leave
        self.half = max(1, (r["cpus"] - (GPU_CPUS if r["gpu"] else 0)) // 2)
        self.data = "data" if not smoke else os.path.join(smoke, "data")
        self.runs = "runs/box" if not smoke else os.path.join(smoke, "box")
        self.records = 0
        # without a GPU the trainer needs the CPUs, so nothing can play beside it
        self.trainer = "gpu" if r["gpu"] else "cpu"

    def add(self, name, cmd, hours, what, limit=1.0, lane="cpu", **more):
        """hours: what it should take; limit: hours * limit is when it is ended"""
        job = {"name": name, "cmd": cmd, "lane": lane, **more}
        if hours and limit:
            job["hours"] = round(hours * limit, 3)
        if self.keep and hours and "leave" not in job:
            job["leave"] = round(self.keep, 3)
        self.jobs.append(job)
        self.rows.append((name, lane + (", filler" if more.get("filler") else ""), hours, what))

    def train_hours(self, records, sizes=(256, 512)):
        """packing, then one net after the other"""
        return records / self.r["pack"] / 3600 + sum(
            records * USED * EPOCHS / self.r[h] / 3600 * 1.05 for h in sizes)

    def real(self, pairs):
        return 2 * pairs / (REAL_GAMES_H * self.half)

    def generate(self, name, net, hours, filler=False, **more):
        nodes = 10000 if not self.smoke else 200
        cmd = (f"{{py}} tools/datagen.py {self.data}/{name} --games 20000000 --nodes {nodes} --seed {self.seed + int(name[1:])} "
               f"--net {net} --workers {{cpus}} --balanced --stop-decided --skip-forced")
        made = self.r["positions"] * 3600 * (hours or 0)
        if not filler:
            self.records += made
        self.add(f"data-{name}", cmd, hours, f"about {made / 1e6:,.0f}M searched positions" if hours else
                 "self-play data for a later round", cut_ok=True, filler=filler,
                 retries=20 if filler else 1, **more)

    def train(self, tag, sources, h, needs):
        """packs once per round, then trains one net"""
        pack, name = f"{self.data}/{tag}.pack", f"{tag}h{h}"
        if self.smoke:
            name = "smoke_" + name
        dirs = " ".join(f"{self.data}/{s}" for s in sources)
        if not any(j["name"] == f"pack-{tag}" for j in self.jobs):
            self.add(f"pack-{tag}", f"[ -e {pack}.json ] || {{py}} tools/train.py pack {dirs} {pack}",
                     max(0.02, self.records / self.r["pack"] / 3600), "", limit=None, lane=self.trainer, after=needs)     # data that ended badly is still data
        used = self.records * USED
        hours = used * EPOCHS / self.r[h] / 3600 * 1.05
        epochs = EPOCHS if not self.smoke else 2
        batch = "" if not self.smoke else " --batch 1024"
        cmd = (f"{{py}} tools/train.py run {pack} --name {name} --hidden {h} --epochs {epochs} --factor{batch} "
               f"--readers {max(2, GPU_CPUS - 2)} --threads {GPU_CPUS if self.r['gpu'] else self.r['cpus']}")
        self.add(f"train-{tag}h{h}", cmd, hours, f"{used / 1e6:,.0f}M positions, {epochs} epochs", limit=None, lane=self.trainer,
                 needs=[f"pack-{tag}"], resume=[f"runs/{name}/last.pt", cmd + " --resume"])
        return name

    def play(self, name, net_a, net_b, pairs, what, engine_b="build/trapdoor", options="", **more):
        """a match on a real clock, because the nets differ in speed too"""
        clock = "5+0.05" if not self.smoke else "0.2+0.01"
        cmd = (f"{{py}} tools/match.py build/trapdoor {engine_b} --openings {OPENINGS} --clock {clock} "
               f"--pairs {pairs} --workers {{half}} --a-opt EvalFile={net_a}{options} --b-opt EvalFile={net_b} "
               f"--state {self.runs}/{name}.jsonl --json {self.runs}/{name}.json")
        self.add(name, cmd, self.real(pairs), what, limit=None, **more)

    def nets(self, tag, sources, sizes, base, pairs, needs):
        """trains and tests the nets of a round; the winner is NEXT"""
        names = [self.train(tag, sources, h, needs) for h in sizes]
        items, waits = [], []
        for h, name in zip(sizes, names):
            newest = f"$(ls -t nets/{name}_*.nnue | head -1)"
            self.play(f"net-{tag}h{h}", newest, base, pairs, f"{pairs:,} pairs against the base net",
                      needs=[f"train-{tag}h{h}"])
            items.append(f"{self.runs}/net-{tag}h{h}.json={newest}")
            waits.append(f"net-{tag}h{h}")
        best = f"{self.runs}/{tag}.nnue"
        self.add(f"pick-{tag}", f"{{py}} tools/box_step.py best-net {best} {base} {' '.join(items)}", 0.0,
                 "the better net, or the old one", after=waits)
        return best

    def search(self, hours, after):
        """the campaign fills the time in which the nets train on the GPU, and has its own hours at the end"""
        extra = "" if not self.smoke else (f" --state {self.runs}/search.json --only LMRStat,SingNeg"
                                             f" $([ -e {self.runs}/search.json ] || echo --max-pairs 20)")
        cmd = f"{{py}} tools/campaign.py --campaign {CAMPAIGN} --workers {{cpus}}{extra}"
        self.state = f"campaigns/{CAMPAIGN}_search.json" if not self.smoke else f"{self.runs}/search.json"
        if self.trainer == "gpu":
            self.add("search", cmd, None, "the campaign, whenever the CPUs would wait", filler=True)
        self.add("search-rest", cmd, hours, "the campaign, what is left of it", cut_ok=True, after=[after])

    def finish(self, net, tune_hours, final_pairs, after):
        spsa = f"{self.runs}/spsa.json"
        pairs = max(1000, int(tune_hours * self.r["match_games_h"] / 2 * 0.9) // 1000 * 1000) if not self.smoke else 40
        clock = "" if not self.smoke else " --clock 0.2+0.01 --nodes-time 100"
        words = " ".join(f"--param {p}" for p in PARAMS)
        tune = (f"{{py}} tools/spsa.py build/trapdoor --openings {OPENINGS} --opt EvalFile={net} {words} "
                f"--pairs {pairs} --workers {{cpus}} --state {spsa}{clock}")
        self.add("tune", tune, tune_hours, f"{len(PARAMS)} numbers, {pairs:,} pairs", limit=1.5, after=after,
                 cut_ok=True, retries=3, leave=self.keep + 1.15 * self.real(1500 if not self.smoke else 4))
        self.play("tuned", net, net, 1500 if not self.smoke else 4, "the tuned numbers against the old ones",
                  options=f" $({{py}} tools/box_step.py options {spsa})", needs=["tune"])
        # tuned numbers that are no clear gain stay out of the last match
        gate = f"$({{py}} tools/box_step.py options {self.state} $({{py}} tools/box_step.py passed {self.runs}/tuned.json {spsa}))"
        self.play("final", net, NET, final_pairs, "everything against the reference, fixed size",
                  engine_b="engines/base/trapdoor" if not self.smoke else "build/trapdoor", options=" " + gate, after=["tuned"], leave=0)
        self.add("report", f"{{py}} tools/box_step.py verdict {self.runs}/net-*.json {self.runs}/tuned.json "
                 f"{self.runs}/final.json", 0.0, "one line per match", after=["final"])


def build(r, hours, smoke=None, two=None, tag="b"):
    r = share_of_jobs(r)
    p = Plan(r, hours, smoke, tag)
    two = hours >= ROUND_TWO if two is None else two
    pairs = 1000 if not smoke else 4
    final = 5000 if not smoke else 4
    if not smoke and p.real(final) > 0.12 * hours:      # a small box: a wider error margin
        final = max(1000, int(0.12 * hours * REAL_GAMES_H * p.half / 2) // 500 * 500)
    p.keep = 1.25 * p.real(final) + 0.05
    # what the matches and the tuning take is known, the data gets most of the rest
    tune = min(2.0, 0.1 * hours)
    rest = max(0.5, (hours - tune - p.real(final) - p.real(1500) - 2 * (1 + two) * p.real(pairs)) * 0.95)
    k = p.train_hours(r["positions"] * 3600)        # hours of training for the data of one hour
    most = [m / r["positions"] / 3600 for m in MOST]
    share = 0.75 * rest         # data and training; the search tests get a quarter, or what the caps leave.
                                # Training counts in full on a GPU too: the next data waits for its net
    if two:         # b1 is short: its net only has to learn the current rules. b2 trains on b1 too
        first = min(0.2 * share / (1 + k), most[0])
        second = min((share - first * (1 + 2 * k)) / (1 + k), most[1] - first)
    else:
        first, second = min(share / (1 + k), most[1]), 0
    search = rest - first * (1 + k * (1 + two)) - second * (1 + k)
    if smoke:
        first, second, search = 0.006, 0.006, 0.02
    d1, d2, d3 = (f"{tag}{i}" for i in (1, 2, 3))
    p.generate(d1, NET, first)
    best = p.nets(d1, [d1], (256, 512), NET, pairs, [f"data-{d1}"])
    last = f"pick-{d1}"
    if two:
        p.generate(d2, best, second, after=[last])
        best = p.nets(d2, [d1, d2], (256, 512), best, pairs, [f"data-{d2}"])
        last = f"pick-{d2}"
    p.search(search, last)
    p.finish(best, tune if not smoke else 0.05, final, [last, "search-rest"])
    p.generate(d3, best, None, filler=True, after=[last])
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--until", required=True, help='the deadline, "DD.MM HH:MM" in Zurich time')
    ap.add_argument("--start", help="when the queue starts, for a table of a later day; default now")
    ap.add_argument("--reserve", type=float, default=25, help="minutes kept free for the copy, as in box_queue.py")
    ap.add_argument("--cpus", type=int, help="plan for so many threads with the estimates, not with build/box.json")
    ap.add_argument("--gpu", action="store_true", help="with --cpus: the box has a GPU")
    ap.add_argument("--show", action="store_true", help="print the table and write nothing")
    ap.add_argument("--smoke", metavar="DIR", help="a queue of minutes in DIR, to see every job run once")
    ap.add_argument("--rounds", type=int, choices=(1, 2), help="instead of the choice by hours")
    ap.add_argument("--tag", default="b", help="a letter for the names of the data and nets; a second plan needs another one")
    a = ap.parse_args()
    if not re.fullmatch("[a-z]", a.tag):
        sys.exit("box_plan: --tag is one small letter")
    start = box_queue.parse_until(a.start) if a.start else time.time()
    hours = (box_queue.parse_until(a.until) - start) / 3600 - a.reserve / 60
    if hours <= 0.5 and not a.smoke:
        sys.exit("box_plan: less than half an hour is left")
    r, measured = rates(a)
    if not r[256]:
        sys.exit("box_plan: the training speed is not measured (tools/box_rates.py with PyTorch)")
    p = build(r, hours, os.path.abspath(a.smoke) if a.smoke else None, a.rounds and a.rounds == 2, a.tag)
    print(f"{r['cpus']} threads, {'a GPU' if r['gpu'] else 'no GPU'}, {hours:.1f} h to use, rates "
          f"{'MEASURED on this box' if measured else 'ESTIMATED, nothing measured'}: {r['positions']:,} positions/s, "
          f"{r['match_games_h']:,} games/h, training {r[256]:,} and {r[512]:,} positions/s")
    print("| Job | Runs on | Hours | What |\n|---|---|---|---|")
    for name, lane, h, what in p.rows:
        print(f"| {name} | {lane} | {'rest' if h is None else f'{h:.2f}'} | {what} |")
    cpu = sum(h or 0 for _, lane, h, _ in p.rows if lane == "cpu")
    gpu = sum(h or 0 for _, lane, h, _ in p.rows if lane == "gpu")
    print(f"CPU jobs {cpu:.1f} h of {hours:.1f} h" + (f"; `search` gets about {gpu:.1f} h more while the nets train"
                                                      if gpu else ""))
    if a.show:
        return
    folder = os.path.join(ROOT, "runs", "box") if not a.smoke else os.path.join(os.path.abspath(a.smoke), "box")
    if not a.smoke and not os.path.exists(os.path.join(ROOT, "engines", "base", "trapdoor")):
        sys.exit("box_plan: engines/base/trapdoor is missing, and the last match needs it: sh tools/freeze.sh COMMIT base")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "queue.json")
    if os.path.exists(os.path.join(folder, "state.json")) and not a.smoke:
        sys.exit(f"box_plan: {os.path.relpath(folder, ROOT)} has a queue that was started; edit its queue.json, or move "
                 "the folder away and use another --tag")
    old = [d for d in ([] if a.smoke else (f"data/{a.tag}1", f"runs/{a.tag}1h256")) if os.path.exists(os.path.join(ROOT, d))]
    if old:
        sys.exit(f"box_plan: {', '.join(old)} is there from an earlier plan and would be used again; take another --tag")
    box_queue.save(path, {"gpu_cpus": GPU_CPUS if r["gpu"] else 0, "jobs": p.jobs})
    box_queue.read_queue(path)
    shown = os.path.relpath(path, ROOT) if not a.smoke else path
    print(f"\nwritten: {shown}. Start it inside tmux:\n  {os.path.relpath(sys.executable, ROOT) if '.venv' in sys.executable else 'python3'} "
          f"tools/box_queue.py run {shown} --until \"{a.until}\"")


if __name__ == "__main__":
    main()
