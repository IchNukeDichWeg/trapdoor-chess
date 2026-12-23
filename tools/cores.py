"""tools/cores.py -- how many CPUs this process may really use.

    python3 tools/cores.py          # the count
    python3 tools/cores.py --all    # and where it comes from

A rented box can be a container on a bigger machine. nproc and os.cpu_count() then
show the CPUs of the machine, but the kernel stops the container once it has used up
its share (the cgroup limit). Workers beyond that share only wait, and a match on
a real clock would measure the waiting. The count here is the smallest of: the CPUs of
the machine, the CPUs this process may run on, and the cgroup limit rounded down.
"""

import os
import sys


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def cgroup_limit(root="/sys/fs/cgroup", proc="/proc/self/cgroup"):
    """CPUs the cgroup allows as a float, None without a limit. The limit can stand
    at any level above this process, so all of them are read and the smallest counts."""
    limits = []
    for line in (_read(proc) or "").splitlines():
        _, _, rest = line.partition(":")
        names, _, path = rest.partition(":")
        if names == "":                                 # version 2
            base, new = root, True
        elif "cpu" in names.split(","):                 # version 1
            base, new = os.path.join(root, "cpu"), False
        else:
            continue
        while True:
            here = os.path.join(base, path.strip("/"))
            if new:
                words = (_read(os.path.join(here, "cpu.max")) or "max").split()
            else:
                words = [_read(os.path.join(here, "cpu.cfs_quota_us")) or "-1",
                         _read(os.path.join(here, "cpu.cfs_period_us")) or "100000"]
            if words[0] not in ("max", "-1"):
                limits.append(int(words[0]) / int(words[1] if len(words) > 1 else 100000))
            if path.strip("/") == "":
                break
            path = os.path.dirname(path.rstrip("/"))
    return min(limits) if limits else None


def cpu_limit():
    n = os.cpu_count() or 2
    if hasattr(os, "sched_getaffinity"):
        n = min(n, len(os.sched_getaffinity(0)))
    limit = cgroup_limit()
    return max(1, min(n, int(limit)) if limit else n)


if __name__ == "__main__":
    if "--all" in sys.argv:
        may = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else "unknown"
        print(f"machine {os.cpu_count()}, allowed {may}, cgroup {cgroup_limit() or 'no limit'}, "
              f"use {cpu_limit()}")
    else:
        print(cpu_limit())
