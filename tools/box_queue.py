"""tools/box_queue.py -- keeps a rented machine busy until a deadline.

    python3 tools/box_queue.py run runs/box/queue.json --until "24.12 13:00"
    python3 tools/box_queue.py status            # from another shell
    python3 tools/box_queue.py stop              # stop everything cleanly, now
    python3 tools/box_queue.py cut NAME          # end one job early, go on with the rest
    python3 tools/box_queue.py retry NAME        # a failed, cut or skipped job once more
    python3 tools/box_queue.py collect           # pack the results into one file

The queue is a JSON file, {"gpu_cpus": 8, "jobs": [...]}, usually written by
tools/box_plan.py. It is read again whenever it changes, so jobs can be added,
removed or moved while the runner works. A job:

    name      letters, digits, . _ -
    cmd       a bash command, run in the repo. {cpus}, {half} and {py} stand for the
              workers of a run without a real clock, for those of a run on a real
              clock (half the threads), and for this Python
    lane      "cpu" (default) or "gpu". One job per lane runs at a time, the two lanes
              side by side
    needs     jobs that must have ended well before; if one did not, this one is skipped
    after     jobs that must have ended, well or not
    hours     the job is ended after this time, all its starts together
    leave     the job ends, or does not start, when fewer hours than this are left before
              the stop. This keeps the time of the last match free
    cut_ok    ending it by `hours` or `leave` counts as ending well (data generation)
    filler    runs only while no other job of its lane can, and gives way to one
    resume    [FILE, COMMAND]: the command to use instead of cmd once FILE exists
    retries   starts again after a failure this often (default 1)
    quiet     minutes without a new line in its log after which a job counts as hanging: it is
              ended and starts again like after a failure (default 20, 0 is never)

The first job in the file that can run starts next, within a second. Every job has
DIR/NAME.log, and DIR/state.json knows where each one stands (DIR is the folder of the
queue file, so runs/box above).

No job can wait for a key: their input is /dev/null, so a question fails at once.
Jobs run in sessions of their own. If the runner dies or its terminal closes, they go
on, and the same `run` command finds them again. After a reboot the jobs that were
running start again; the tools of this repo go on from their last saved step.

At the deadline less --reserve minutes, and at `stop`, the jobs get Ctrl-C (SIGINT),
which every tool here answers by saving its state. What still runs after 2 minutes is
killed. Then the results are packed (see collect) with the rest of the time left to copy
them. All times are Zurich time.
"""

import argparse
import datetime
import fcntl
import glob
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tarfile
import time
import zoneinfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from cores import cpu_limit  # noqa: E402

ZONE = zoneinfo.ZoneInfo("Europe/Zurich")
QUIET = 20          # minutes, see above; every tool here writes a line at least once a minute
GRACE = 120         # seconds between Ctrl-C and the kill
LANES = ("cpu", "gpu")
KEYS = {"name": str, "cmd": str, "lane": str, "needs": list, "after": list, "hours": (int, float), "leave": (int, float), "quiet": (int, float),
        "cut_ok": bool, "filler": bool, "resume": list, "retries": int, "note": str}
ENDED = ("done", "cut", "failed", "skipped")


def clock(t=None):
    return datetime.datetime.fromtimestamp(t or time.time(), ZONE).strftime("%d.%m %H:%M")


def hm(seconds):
    m = max(0, int(seconds)) // 60
    return f"{m // 60}:{m % 60:02d}"


def parse_until(text, now=None):
    """DD.MM HH:MM or DD.MM.YYYY HH:MM in Zurich time, as seconds"""
    now = now or datetime.datetime.now(ZONE)
    m = re.fullmatch(r"(\d\d?)\.(\d\d?)\.?(\d{4})? +(\d\d?):(\d\d)", text.strip())
    if not m:
        raise ValueError(f"{text!r}: a time such as \"24.12 13:00\"")
    d, mo, y, h, mi = (int(x) if x else None for x in m.groups())
    end = datetime.datetime(y or now.year, mo, d, h, mi, tzinfo=ZONE)
    if not y and end < now - datetime.timedelta(days=180):      # across New Year
        end = end.replace(year=end.year + 1)
    return end.timestamp()


def read_queue(path):
    with open(path) as f:
        q = json.load(f)
    jobs, names = q["jobs"], set()
    if not isinstance(jobs, list) or not all(isinstance(j, dict) for j in jobs):
        raise ValueError("jobs is a list of {...}")
    for j in jobs:
        name = j.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            raise ValueError(f"bad job name {name!r}")
        if name in names:
            raise ValueError(f"two jobs are named {name}")
        names.add(name)
        for k, v in j.items():
            if k not in KEYS or not isinstance(v, KEYS[k]):
                raise ValueError(f"{name}: {k} is not a key of a job, or its value has the wrong type")
        if "cmd" not in j:
            raise ValueError(f"{name}: no cmd")
        if j.get("lane", "cpu") not in LANES:
            raise ValueError(f"{name}: no lane {j['lane']}")
        if len(j.get("resume", "ab")) != 2:
            raise ValueError(f"{name}: resume is [FILE, COMMAND]")
    waits = {j["name"]: j.get("needs", []) + j.get("after", []) for j in jobs}
    for name, others in waits.items():
        if missing := [o for o in others if o not in names]:
            raise ValueError(f"{name} waits for {', '.join(missing)}, which is not in the queue")
    left = dict(waits)
    while left:
        free = [n for n, others in left.items() if not any(o in left for o in others)]
        if not free:
            raise ValueError(f"these jobs wait for each other: {', '.join(left)}")
        for n in free:
            del left[n]
    return q


def save(path, obj):
    with open(path + ".tmp", "w") as f:
        json.dump(obj, f, indent=1)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".tmp", path)


def last_line(path):
    """the newest line of a log; a line that a progress bar redrew counts as one"""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 4096))
            text = f.read().decode(errors="replace")
    except OSError:
        return ""
    lines = [l.strip() for l in re.split(r"[\r\n]+", re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)) if l.strip()]
    return lines[-1] if lines else ""


def held(path):
    """whether a process holds the lock of this file"""
    try:
        f = open(path)
    except OSError:
        return False
    with f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
    return False


def job_main(folder, name, cmd):
    """The process around one job. It outlives the runner, holds NAME.lock while the
    job runs and leaves its exit code in NAME.rc."""
    stem = os.path.join(folder, name)
    lock = open(stem + ".lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    # a handler and not SIG_IGN, which the job would inherit
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: None)
    with open(stem + ".log", "ab") as log:
        log.write(f"\n== {clock()} {cmd}\n".encode())
        log.flush()
        p = subprocess.Popen(["bash", "-c", cmd], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        while True:         # the time of this file shows how long the job really ran
            os.utime(stem + ".lock")
            try:
                rc = p.wait(timeout=10)
                break
            except subprocess.TimeoutExpired:
                pass
        log.write(f"\n== {clock()} exit {rc}\n".encode())
    with open(stem + ".rc.tmp", "w") as f:
        f.write(str(rc))
    os.replace(stem + ".rc.tmp", stem + ".rc")


class Runner:
    def __init__(self, a):
        self.queue_path = os.path.abspath(a.queue)
        self.dir = os.path.dirname(self.queue_path)
        self.queue = read_queue(self.queue_path)
        self.seen = os.stat(self.queue_path).st_mtime_ns
        self.control = os.path.join(self.dir, "control")
        os.makedirs(self.control, exist_ok=True)
        self.lock = open(os.path.join(self.dir, "runner.lock"), "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit(f"box_queue: another runner works in {self.dir}")
        for f in os.listdir(self.control):      # orders to a runner that is gone
            os.remove(os.path.join(self.control, f))
        self.state_path = os.path.join(self.dir, "state.json")
        self.state = {"jobs": {}}
        if os.path.exists(self.state_path):
            with open(self.state_path) as f:
                self.state = json.load(f)
        # fixed for the whole campaign: a match on a real clock refuses another count
        cpus = max(1, cpu_limit() - self.queue.get("gpu_cpus", 0))
        self.state.setdefault("cpus", max(1, cpus - 1) if cpus > 2 else cpus)
        self.state.setdefault("half", max(1, cpus // 2))
        self.state.setdefault("start", time.time())
        self.state["end"] = a.until
        self.state["stop_at"] = a.until - a.reserve * 60
        self.children = {}      # Popen objects of this runner, only to reap them
        self.save()

    # -- small things ------------------------------------------------------

    def save(self):
        save(self.state_path, self.state)

    def say(self, text):
        line = f"{clock()} {text}"
        print(("\r\x1b[K" if sys.stdout.isatty() else "") + line, flush=True)
        with open(os.path.join(self.dir, "runner.log"), "a") as f:
            f.write(line + "\n")

    def path(self, name, end):
        return os.path.join(self.dir, name + end)

    def of(self, name):
        return self.state["jobs"].setdefault(name, {"status": "waiting", "seconds": 0, "starts": 0, "fails": 0})

    def used(self, st):
        return st["seconds"] + (time.time() - st["since"] if st["status"] == "running" else 0)

    def running(self, lane=None):
        jobs = {j["name"]: j for j in self.queue["jobs"]}
        return [n for n, st in self.state["jobs"].items() if st["status"] == "running" and
                (lane is None or st["lane"] == lane)], jobs

    # -- one job -----------------------------------------------------------

    def start(self, job):
        name, st = job["name"], self.of(job["name"])
        cmd = job["cmd"]
        if job.get("resume") and os.path.exists(os.path.join(ROOT, job["resume"][0])):
            cmd = job["resume"][1]
        for key, value in (("{cpus}", self.state["cpus"]), ("{half}", self.state["half"]),
                           ("{py}", sys.executable)):
            cmd = cmd.replace(key, str(value))
        if os.path.exists(self.path(name, ".rc")):
            os.remove(self.path(name, ".rc"))
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "job", self.dir, name, cmd],
                             start_new_session=True, stdin=subprocess.DEVNULL)
        self.children[name] = p
        st.update(status="running", since=time.time(), starts=st["starts"] + 1, pid=p.pid,
                  lane=job.get("lane", "cpu"), filler=job.get("filler", False),
                  cut_ok=job.get("cut_ok", False), asked=None)
        self.save()
        # its lock shows that it lives, so wait until it has it
        for _ in range(200):
            if held(self.path(name, ".lock")) or os.path.exists(self.path(name, ".rc")) or p.poll() is not None:
                break
            time.sleep(0.05)
        self.say(f"{st['lane']}: {name} starts" + (f" (start {st['starts']})" if st["starts"] > 1 else "")
                 + (f", {hm(job['hours'] * 3600 - st['seconds'])} left" if "hours" in job else ""))

    def signal(self, st, sig):
        try:
            os.killpg(st["pid"], sig)
        except (ProcessLookupError, PermissionError):
            pass

    def ask(self, name, why):
        """Ctrl-C for the job; `why` decides what its end means"""
        st = self.of(name)
        if st["asked"] is None:
            st["asked"], st["asked_at"] = why, time.time()
            self.save()
            self.signal(st, signal.SIGINT)
            self.say(f"{st['lane']}: {name} is asked to end ({why})")

    def orphans(self, st):
        """processes of a job whose keeper is gone: its number is still a process
        group, but no longer a process"""
        try:
            os.kill(st["pid"], 0)
            return False
        except ProcessLookupError:
            pass
        except PermissionError:
            return False
        try:
            os.killpg(st["pid"], 0)
            return True
        except (ProcessLookupError, PermissionError):
            return False

    def look(self, name):
        """has a running job ended?"""
        st = self.of(name)
        p = self.children.get(name)
        if p and p.poll() is not None:
            del self.children[name]
        if held(self.path(name, ".lock")):
            if st["asked"] and time.time() - st["asked_at"] > GRACE:
                self.say(f"{st['lane']}: {name} did not end, killed")
                self.signal(st, signal.SIGKILL)
                st["asked_at"] = time.time()
            return
        rc = None
        if os.path.exists(self.path(name, ".rc")):
            with open(self.path(name, ".rc")) as f:
                rc = int(f.read())
        elif self.orphans(st):
            self.signal(st, signal.SIGKILL)
        # after a reboot the time in which the machine was off does not count
        try:
            alive = os.stat(self.path(name, ".rc" if rc is not None else ".lock")).st_mtime
        except OSError:
            alive = st["since"]
        st["seconds"] += max(0, min(time.time(), alive) - st["since"])
        st["rc"] = rc
        why, st["asked"] = st.get("asked"), None
        if rc == 0:
            st["status"] = "done"
        elif why in ("deadline", "gives way", "stop"):
            st["status"] = "waiting"        # it goes on when it can
        elif why in ("time is up", "cut"):
            st["status"] = "done" if st["cut_ok"] else "cut"
        elif rc is None:                    # a reboot or a kill from outside
            st["status"], st["kills"] = "waiting", st.get("kills", 0) + 1
            if st["kills"] > 3:
                st["status"] = "failed"
        else:
            st["fails"] += 1
            job = next((j for j in self.queue["jobs"] if j["name"] == name), {})
            st["status"] = "waiting" if st["fails"] <= job.get("retries", 1) else "failed"
        st["ended"] = clock()
        self.save()
        self.say(f"{st['lane']}: {name} {'ended, waits' if st['status'] == 'waiting' else st['status']} "
                 f"after {hm(st['seconds'])}, exit {rc}: {last_line_but_exit(self.path(name, '.log'))[:160]}")

    # -- the queue ---------------------------------------------------------

    def reread(self):
        try:
            now = os.stat(self.queue_path).st_mtime_ns
            if now == self.seen:
                return
            self.seen = now
            self.queue = read_queue(self.queue_path)
            self.say(f"the queue file changed: {len(self.queue['jobs'])} jobs")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            self.say(f"the new queue file is not used: {e}")

    def orders(self):
        for f in sorted(os.listdir(self.control)):
            os.remove(os.path.join(self.control, f))
            what, _, name = f.partition(" ")
            if what == "stop":
                return True
            st = self.state["jobs"].get(name)
            if what == "cut" and st and st["status"] == "running":
                self.ask(name, "cut")
            elif what == "retry" and st and st["status"] in ENDED:
                st.update(status="waiting", fails=0, kills=0, seconds=0)
                self.save()
                self.say(f"{name} waits again")
            else:
                self.say(f"cannot {what} {name}: {st['status'] if st else 'no such job'}")
        return False

    def hangs(self, name, st, job):
        limit = job.get("quiet", QUIET) * 60
        try:
            wrote = os.stat(self.path(name, ".log")).st_mtime
        except OSError:
            wrote = 0
        return limit and time.time() - max(wrote, st["since"]) > limit

    def late(self, job):
        return self.state["stop_at"] - time.time() < job.get("leave", 0) * 3600

    def ready(self, job):
        """whether the job can start now; marks it skipped when it never can"""
        st = self.of(job["name"])
        if st["status"] != "waiting":
            return False
        for n in job.get("needs", []):
            s = self.of(n)["status"]
            if s in ("failed", "skipped", "cut"):
                st.update(status="skipped", ended=clock())
                self.save()
                self.say(f"{job['name']} is skipped: {n} is {s}")
                return False
            if s != "done":
                return False
        if any(self.of(n)["status"] not in ENDED for n in job.get("after", [])):
            return False
        if "hours" in job and st["seconds"] >= job["hours"] * 3600:
            st.update(status="done" if job.get("cut_ok") else "cut", ended=clock())
            self.save()
            return False
        if self.late(job):      # one that never started has made nothing
            st.update(status="done" if job.get("cut_ok") and st["starts"] else "cut", ended=clock())
            self.save()
            self.say(f"{job['name']} does not start: {job['leave']:.1f} h are kept for later jobs")
            return False
        return True

    def step(self):
        """one round: ends what is over, starts what can run"""
        self.reread()
        live, jobs = self.running()
        for name in live:
            self.look(name)
            st, job = self.of(name), jobs.get(name, {})
            if st["status"] == "running" and (self.late(job) or "hours" in job and self.used(st) >= job["hours"] * 3600):
                self.ask(name, "time is up")
            elif st["status"] == "running" and self.hangs(name, st, job):
                self.ask(name, "it hangs")
        lanes = {j.get("lane", "cpu") for j in self.queue["jobs"]}
        for lane in LANES:
            if lane not in lanes:
                continue
            can = [j for j in self.queue["jobs"] if j.get("lane", "cpu") == lane and self.ready(j)]
            real = [j for j in can if not j.get("filler")]
            busy = self.running(lane)[0]
            if busy:
                if real and self.of(busy[0])["filler"]:
                    self.ask(busy[0], "gives way")
            elif real or can:
                self.start((real or can)[0])

    def line(self):
        jobs = [j for j in self.queue["jobs"] if not j.get("filler")]
        over = sum(self.of(j["name"])["status"] in ENDED for j in jobs)
        now, s = time.time(), self.state
        part = (now - s["start"]) / max(1, s["stop_at"] - s["start"])
        text = (f"{clock()} jobs {over}/{len(jobs)}, time {100 * min(1, part):.0f}%, "
                f"{hm(s['stop_at'] - now)} to the stop")
        live, known = self.running()
        for name in live:
            st = self.of(name)
            limit = known.get(name, {}).get("hours")
            text += (f" | {st['lane']} {name} {hm(self.used(st))}{f' of {hm(limit * 3600)}' if limit else ''}: "
                     f"{last_line(self.path(name, '.log'))[:140]}")
        return text

    def run(self):
        s = self.state
        live = [n for n in self.running()[0] if held(self.path(n, ".lock"))]
        self.say(f"{len(self.queue['jobs'])} jobs, {s['cpus']} workers, {s['half']} on a real clock, stop at "
                 f"{clock(s['stop_at'])}, deadline {clock(s['end'])}"
                 + (f", still running: {', '.join(live)}" if live else ""))
        why, shown, idle = None, 0, None
        tty = sys.stdout.isatty()
        try:
            while not why:
                if time.time() >= s["stop_at"]:
                    why = "deadline"
                    break
                if self.orders():
                    why = "stop"
                    break
                self.step()
                live = self.running()[0]
                if not live and not any(self.of(j["name"])["status"] == "waiting" for j in self.queue["jobs"]):
                    if idle is None:        # it stays, because the queue file can still grow
                        self.say("every job has ended: THE BOX IS IDLE, add jobs to the queue file or stop it")
                        idle = time.time()
                else:
                    idle = None
                if time.time() - shown >= (2 if tty else 60):
                    shown = time.time()
                    text = self.line()
                    if tty:
                        print("\r\x1b[K" + text[:os.get_terminal_size().columns - 1], end="", flush=True)
                    else:
                        print(text, flush=True)
                time.sleep(1)
        except KeyboardInterrupt:
            live = self.running()[0]
            self.say(f"the runner stops, its jobs go on: {', '.join(live) or 'none'}. The same command takes "
                     "them back; `stop` ends them too")
            return
        for name in self.running()[0]:
            self.ask(name, why)
        while self.running()[0]:
            time.sleep(0.5)
            for name in self.running()[0]:
                self.look(name)
        self.say(f"stopped ({why})")
        collect(self.dir)
        self.say(f"{hm(s['end'] - time.time())} left to copy the results")


def last_line_but_exit(path):
    """the last line the job itself wrote"""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 8192))
            text = f.read().decode(errors="replace")
    except OSError:
        return ""
    lines = [l.strip() for l in re.split(r"[\r\n]+", text) if l.strip() and not l.startswith("== ")]
    return lines[-1] if lines else ""


def collect(folder):
    """Packs what a rented machine must not take with it: the state and logs of the
    queue, campaigns/, the nets, the curves of the training and the records of the
    matches. Self-play data is too big for that, so it is only listed with its size."""
    out = os.path.join(folder, f"results_{datetime.datetime.now(ZONE):%d%m_%H%M}.tar.gz")
    files = set()
    for pattern in ("campaigns/*.json", "nets/*.nnue", "runs/*.json", "runs/*.jsonl", "runs/*/curve.csv",
                    "runs/*/*.log", "runs/*/*.json", "runs/*/*.jsonl", "runs/*/*.nnue", "data/*/meta.json",
                    "data/*.json", "build/box.json"):
        files |= set(glob.glob(os.path.join(ROOT, pattern)))
    files |= {p for p in glob.glob(os.path.join(folder, "*")) if p.endswith((".json", ".log", ".jsonl"))}
    with tarfile.open(out + ".part", "w:gz", compresslevel=3) as tar:
        for p in sorted(files):
            name = os.path.relpath(p, ROOT)
            tar.add(p, name if not name.startswith("..") else os.path.basename(p),
                    filter=lambda t: (setattr(t, "uname", ""), setattr(t, "gname", ""), t)[2])
    os.replace(out + ".part", out)
    h = hashlib.sha256()
    with open(out, "rb") as f:
        while block := f.read(1 << 24):
            h.update(block)
    print(f"results: {os.path.relpath(out, ROOT)}, {os.path.getsize(out) / 1e6:.1f} MB, {len(files)} files, "
          f"sha256 {h.hexdigest()}")
    for d in sorted(glob.glob(os.path.join(ROOT, "data", "*", ""))):
        size = sum(e.stat().st_size for e in os.scandir(d) if e.is_file())
        print(f"not packed: {os.path.relpath(d, ROOT)}, {size / 1e9:.2f} GB")
    return out


def status(folder):
    with open(os.path.join(folder, "state.json")) as f:
        st = json.load(f)
    q = read_queue(os.path.join(folder, "queue.json")) if os.path.exists(os.path.join(folder, "queue.json")) \
        else {"jobs": [{"name": n} for n in st["jobs"]]}
    on = held(os.path.join(folder, "runner.lock"))
    print(f"{clock()}, the runner {'works' if on else 'IS NOT RUNNING'}, stop at {clock(st['stop_at'])}")
    for j in q["jobs"]:
        s = st["jobs"].get(j["name"], {"status": "waiting", "seconds": 0})
        t = s["seconds"] + (time.time() - s["since"] if s["status"] == "running" else 0)
        print(f"  {j['name']:24s} {'filler, ' if j.get('filler') else ''}{s['status']:8s} {hm(t):>6s}"
              f"{' of ' + hm(j['hours'] * 3600) if 'hours' in j else '':9s} "
              f"{last_line_but_exit(os.path.join(folder, j['name'] + '.log'))[:110]}")


def main():
    if sys.argv[1:2] == ["job"]:
        job_main(*sys.argv[2:5])
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("run")
    p.add_argument("queue")
    p.add_argument("--until", required=True, help='the deadline, "DD.MM HH:MM" in Zurich time')
    p.add_argument("--reserve", type=float, default=25, help="minutes kept free before it, to copy the results")
    for what in ("status", "stop", "cut", "retry", "collect"):
        p = sub.add_parser(what)
        if what in ("cut", "retry"):
            p.add_argument("name")
        p.add_argument("--dir", default=os.path.join(ROOT, "runs", "box"), help="the folder of the queue file")
    a = ap.parse_args()
    if a.what == "run":
        try:
            a.until = parse_until(a.until)
            if a.until - a.reserve * 60 <= time.time():
                sys.exit("box_queue: that deadline, less --reserve, is already over")
            Runner(a).run()
        except (ValueError, KeyError, OSError) as e:
            sys.exit(f"box_queue: {e}")
    elif a.what == "status":
        status(a.dir)
    elif a.what == "collect":
        collect(a.dir)
    else:
        if not held(os.path.join(a.dir, "runner.lock")):
            sys.exit(f"box_queue: no runner works in {a.dir}")
        order = a.what + (f" {a.name}" if a.what != "stop" else "")
        open(os.path.join(a.dir, "control", order), "w").close()
        print(f"the runner in {os.path.relpath(a.dir, ROOT)} will do it within a second or two")


if __name__ == "__main__":
    main()
