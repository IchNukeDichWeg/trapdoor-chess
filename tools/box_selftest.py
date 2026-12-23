"""tools/box_selftest.py -- checks tools/box_queue.py and tools/cores.py, about 25 seconds.

    python3 tools/box_selftest.py

Runs real queues of small shell jobs in a temporary folder: the order, the two lanes,
needs and after, the filler, a time budget, a failure, a change of the file while the
runner works, a runner killed with SIGKILL whose jobs go on, a job killed with
everything around it, and the stop at the deadline with the packed results.
"""

import datetime
import json
import os
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import box_queue  # noqa: E402
import cores  # noqa: E402

TOOL = os.path.join(ROOT, "tools", "box_queue.py")
fails = 0


def check(what, ok, detail=""):
    global fails
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} {what}{': ' + str(detail) if detail and not ok else ''}", flush=True)


class Box:
    def __init__(self, jobs, **more):
        self.dir = tempfile.mkdtemp(prefix="trapdoor_box_")
        self.trace = os.path.join(self.dir, "trace")
        self.write(jobs, **more)

    def write(self, jobs, **more):
        # T in a command writes a word with the time into one common file
        t = f'T() {{ echo "$1 $(date +%s)" >> {self.trace}; }}; '
        for j in jobs:
            j["cmd"] = t + j["cmd"] if not j["cmd"].startswith("T()") else j["cmd"]
        path = os.path.join(self.dir, "queue.json")
        with open(path + ".new", "w") as f:
            json.dump({"jobs": jobs, **more}, f)
        os.replace(path + ".new", path)

    def run(self, seconds):
        """the runner, set to stop after so many seconds"""
        stop = time.time() + seconds
        end = (int(stop) // 60 + 2) * 60
        until = datetime.datetime.fromtimestamp(end, box_queue.ZONE).strftime("%d.%m.%Y %H:%M")
        self.p = subprocess.Popen([sys.executable, TOOL, "run", os.path.join(self.dir, "queue.json"), "--until",
                                   until, "--reserve", str((end - stop) / 60)],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def wait(self, seconds=60):
        try:
            self.out = self.p.communicate(timeout=seconds)[0]
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.out = "HANGS\n" + self.p.communicate()[0]
        return self.out

    def order(self, *words):
        return subprocess.run([sys.executable, TOOL, *words, "--dir", self.dir], capture_output=True, text=True)

    def jobs(self):
        return json.load(open(os.path.join(self.dir, "state.json")))["jobs"]

    def until(self, test, seconds=20):
        t0 = time.time()
        while time.time() - t0 < seconds:
            try:
                if test():
                    return True
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(0.1)
        return False

    def marks(self):
        try:
            return [l.split()[0] for l in open(self.trace)]
        except OSError:
            return []

    def at(self, word):
        return next(int(l.split()[1]) for l in open(self.trace) if l.split()[0] == word)


def test_order():
    box = Box([
        {"name": "one", "cmd": "T one; sleep 2; T one_end"},
        {"name": "fails", "cmd": "T fails; exit 3", "after": ["one"]},
        {"name": "child", "cmd": "T child", "needs": ["fails"]},
        {"name": "late", "cmd": "T late", "after": ["fails", "train"]},
        {"name": "long", "cmd": "T long; trap 'T long_int; exit 1' INT; while :; do sleep 0.2; done",
         "hours": 2 / 3600, "cut_ok": True},
        {"name": "next", "cmd": "T next; echo workers {cpus} {half}", "needs": ["long"]},
        {"name": "train", "lane": "gpu", "cmd": "T train; sleep 9; T train_end"},
        {"name": "fill", "filler": True, "cmd": "T fill; trap 'exit 130' INT; while :; do sleep 0.2; done"},
    ], gpu_cpus=0)
    box.run(40)
    check("all but the filler end", box.until(lambda: box.jobs()["late"]["status"] == "done", 35), box.jobs())
    got, m = box.jobs(), box.marks()
    check("a failed job had its second try, its child is skipped",
          got["fails"]["status"] == "failed" and m.count("fails") == 2 and got["child"]["status"] == "skipped", got)
    check("the time budget ends a job with Ctrl-C, and cut_ok lets the next one run",
          "long_int" in m and got["long"]["status"] == "done" and got["next"]["status"] == "done", got)
    check("both lanes run side by side", box.at("train") <= box.at("one_end"))
    check("no gap between jobs", box.at("fails") - box.at("one_end") <= 2)
    check("the filler fills the wait and gives way", "fill" in m and m.index("fill") < m.index("late")
          and got["fill"]["starts"] >= 1, m)
    log = open(os.path.join(box.dir, "next.log")).read()
    state = json.load(open(os.path.join(box.dir, "state.json")))
    check("the worker counts are filled in", f"workers {state['cpus']} {state['half']}" in log, log)
    box.order("stop")
    out = box.wait()
    check("stop ends the filler and the runner", "stopped (stop)" in out and box.p.returncode == 0, out)
    check("nothing runs afterwards", box.jobs()["fill"]["status"] == "waiting")


def test_kill():
    box = Box([
        {"name": "work", "cmd": "T work; sleep 6; T work_end"},
        {"name": "steps", "cmd": "T steps; sleep 60"},
        {"name": "added", "cmd": "T no"},
    ])
    box.run(60)
    box.until(lambda: "work" in box.marks())
    box.p.send_signal(signal.SIGKILL)
    box.wait()
    time.sleep(1)
    box.run(60)
    check("after a kill of the runner its job goes on and ends once",
          box.until(lambda: box.jobs()["work"]["status"] == "done") and box.marks().count("work") == 1
          and box.jobs()["work"]["starts"] == 1, box.marks())
    second = subprocess.run([sys.executable, TOOL, "run", os.path.join(box.dir, "queue.json"), "--until",
                             datetime.datetime.fromtimestamp(time.time() + 7200, box_queue.ZONE).strftime("%d.%m %H:%M")],
                            capture_output=True, text=True)
    check("a second runner is refused", "another runner" in second.stderr, second.stderr)
    box.until(lambda: "steps" in box.marks())
    pid = box.jobs()["steps"]["pid"]
    os.kill(pid, signal.SIGKILL)        # the keeper alone: its children stay behind
    check("a killed job starts again", box.until(lambda: box.jobs()["steps"]["starts"] == 2), box.jobs())
    try:
        os.killpg(pid, 0)
        left = True
    except (ProcessLookupError, PermissionError):
        left = False
    check("and what was left of it is gone", not left)
    q = json.load(open(os.path.join(box.dir, "queue.json")))["jobs"]
    open(os.path.join(box.dir, "queue.json"), "w").write("{ broken")
    check("a broken file changes nothing", box.until(lambda: "is not used" in open(
        os.path.join(box.dir, "runner.log")).read()))
    q[2] = {"name": "added", "cmd": "T added"}
    box.write(q)
    box.until(lambda: "the queue file changed" in open(os.path.join(box.dir, "runner.log")).read())
    box.order("cut", "steps")
    check("cut ends a job, and the changed file counts", box.until(lambda: "added" in box.marks())
          and box.jobs()["steps"]["status"] == "cut" and "no" not in box.marks(), box.marks())
    check("status shows it", "cut" in box.order("status").stdout)
    box.order("stop")
    box.wait()


def test_reboot():
    """a job that was running when the machine went down an hour ago"""
    box = Box([{"name": "data", "cmd": "T data; sleep 30", "hours": 0.5, "cut_ok": True}])
    open(os.path.join(box.dir, "data.lock"), "w").close()
    long_ago = time.time() - 3600
    os.utime(os.path.join(box.dir, "data.lock"), (long_ago, long_ago))
    json.dump({"jobs": {"data": {"status": "running", "since": long_ago - 60, "seconds": 0, "starts": 1, "fails": 0,
                                 "pid": 99999999, "lane": "cpu", "filler": False, "cut_ok": True, "asked": None}}},
              open(os.path.join(box.dir, "state.json"), "w"))
    box.run(30)
    check("the time a machine was off does not count", box.until(lambda: "data" in box.marks())
          and 55 < box.jobs()["data"]["seconds"] < 65, box.jobs())
    box.order("stop")
    box.wait()


def test_leave():
    """time kept for the last job: one job gives it up, one never starts"""
    box = Box([{"name": "long", "cmd": "T long; sleep 60", "leave": 26 / 3600, "cut_ok": True},
               {"name": "late", "cmd": "T late", "leave": 26 / 3600, "cut_ok": True, "after": ["long"]},
               {"name": "last", "cmd": "T last", "after": ["late"]}])
    box.run(30)
    check("leave: the last job runs", box.until(lambda: "last" in box.marks(), 20), box.jobs())
    check("leave: the long job ended well", box.jobs()["long"]["status"] == "done", box.jobs())
    check("leave: the late job never started", "late" not in box.marks() and box.jobs()["late"]["status"] == "cut", box.jobs())
    box.order("stop")
    box.wait()


def test_hang():
    """a job that says nothing is started again, one that asks for a key fails, and the queue goes on"""
    box = Box([{"name": "mute", "cmd": "T mute; [ -e $0.x ] || { touch " + "MARK; sleep 60; }", "quiet": 0.05},
               {"name": "asks", "cmd": "T asks; python3 -c 'input()'", "retries": 0, "after": ["mute"]},
               {"name": "next", "cmd": "T next", "after": ["asks"]}])
    mark = os.path.join(box.dir, "mark")
    q = json.load(open(os.path.join(box.dir, "queue.json")))["jobs"]
    q[0]["cmd"] = q[0]["cmd"].replace("$0.x", mark).replace("MARK", mark)
    box.write(q)
    box.run(40)
    check("a hanging job and a question do not stop the queue", box.until(lambda: "next" in box.marks(), 25), box.jobs())
    check("the hanging job started twice", box.marks().count("mute") == 2 and box.jobs()["mute"]["status"] == "done", box.jobs())
    check("the question failed", box.jobs()["asks"]["status"] == "failed", box.jobs())
    box.order("stop")
    box.wait()


def test_deadline():
    box = Box([{"name": "save", "cmd": "[ -e {d}/saved ] && T again; trap 'touch {d}/saved; T saved; exit 130' INT; "
                                       "T begins; while :; do sleep 0.2; done"}])
    q = json.load(open(os.path.join(box.dir, "queue.json")))["jobs"]
    q[0]["cmd"] = q[0]["cmd"].replace("{d}", box.dir)
    q[0]["resume"] = [os.path.join(box.dir, "saved"), q[0]["cmd"].replace("T begins", "T resumed")]
    box.write(q)
    box.run(5)
    t0 = time.time()
    out = box.wait()
    check("the deadline stops the job in time", "stopped (deadline)" in out and time.time() - t0 < 12
          and box.marks() == ["begins", "saved"], f"{out} {box.marks()}")
    packed = [f for f in os.listdir(box.dir) if f.startswith("results_")]
    names = tarfile.open(os.path.join(box.dir, packed[0])).getnames() if packed else []
    check("the results are packed", "state.json" in names and "save.log" in names
          and any(n.startswith("nets/") for n in names), names)
    box.run(5)
    box.wait()
    check("a later deadline goes on with the resume command", box.marks()[2:4] == ["again", "resumed"], box.marks())


def test_rules():
    def bad(jobs):
        path = os.path.join(tempfile.mkdtemp(prefix="trapdoor_box_"), "q.json")
        json.dump({"jobs": jobs}, open(path, "w"))
        try:
            box_queue.read_queue(path)
            return ""
        except ValueError as e:
            return str(e)
    a = {"name": "a", "cmd": "x"}
    check("mistakes in a queue are found", all(w in bad(j) for w, j in (
        ("two jobs", [a, a]), ("not in the queue", [{**a, "needs": ["b"]}]), ("not a key", [{**a, "need": []}]),
        ("each other", [{**a, "needs": ["b"]}, {"name": "b", "cmd": "x", "after": ["a"]}]), ("no cmd", [{"name": "a"}]),
        ("bad job name", [{"name": "a b", "cmd": "x"}]), ("no lane", [{**a, "lane": "tpu"}]))) and not bad([a]))
    now = datetime.datetime(2026, 12, 30, 12, 0, tzinfo=box_queue.ZONE)
    want = datetime.datetime(2027, 1, 2, 12, 0, tzinfo=datetime.timezone.utc).timestamp()
    check("the deadline is Zurich time, also across New Year", box_queue.parse_until("02.01 13:00", now) == want)
    # the CPU limit of a container, both versions of cgroup
    d = tempfile.mkdtemp(prefix="trapdoor_box_")

    def put(name, text):
        os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
        open(os.path.join(d, name), "w").write(text)
        return os.path.join(d, name)
    put("two/cpu.max", "3250000 100000\n")
    put("two/a/b/cpu.max", "max 100000\n")
    v2 = put("p2", "0::/a/b\n")
    put("one/cpu/cpu.cfs_quota_us", "1600000\n")
    put("one/cpu/cpu.cfs_period_us", "100000\n")
    v1 = put("p1", "5:cpu,cpuacct:/docker/x\n1:name=systemd:/x\n")
    none = put("p0", "0::/\n")
    got = [cores.cgroup_limit(os.path.join(d, r), p) for r, p in (("two", v2), ("one", v1), ("empty", none))]
    check("the CPU limit of a container", got == [32.5, 16.0, None], got)


TESTS = {t.__name__: t for t in (test_rules, test_order, test_kill, test_reboot, test_leave, test_hang, test_deadline)}

if __name__ == "__main__":
    if len(sys.argv) > 1:
        TESTS[sys.argv[1]]()
        sys.exit(bool(fails))
    # they mostly wait, so all of them run at once
    procs = [(name, subprocess.Popen([sys.executable, os.path.abspath(__file__), name],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for name in TESTS]
    for name, p in procs:
        out = p.communicate()[0]
        fails += p.returncode != 0
        print(f"{name}\n{out}", end="", flush=True)
    print("box: " + ("FAILED" if fails else "all checks pass"))
    sys.exit(bool(fails))
