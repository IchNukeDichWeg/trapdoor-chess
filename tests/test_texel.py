"""tests/test_texel.py -- the data reader and the tuner.

    python3 tests/test_texel.py build/trapdoor build/texel

Makes a small data file, then: the tuner's own test (the eval trace agrees
with the eval on every position, and the fit finds hidden weights again), a
real fit that lowers the training loss and writes a full table, scored opening
positions, which must change nothing, and damaged files, which must all be
refused.
"""

import os
import re
import subprocess
import sys
import tempfile

N_WEIGHTS = 598


def main():
    engine, texel = sys.argv[1:3]
    fails = []

    def check(what, ok, detail=""):
        if not ok:
            fails.append(what)
            print(f"  FAIL {what} {detail}")

    def run(*args):
        return subprocess.run([texel, *args], capture_output=True, text=True, timeout=300)

    with tempfile.TemporaryDirectory() as tmp:
        data, table = os.path.join(tmp, "a.tdd"), os.path.join(tmp, "w.h")
        subprocess.run([engine, f"datagen {data} 300 3 300"], capture_output=True, timeout=300)
        r = run("--selftest", data)
        check("self-test", r.returncode == 0 and "selftest:" in r.stdout, r.stdout[-300:] + r.stderr)
        summary = r.stdout.splitlines()[-1] if r.stdout else ""

        r = run("--out", table, data)
        check("fit", r.returncode == 0, r.stderr)
        row = re.search(r"^all\s+\d+\s+([\d.]+)\s+([\d.]+)", r.stdout, re.M)
        check("training loss goes down", row and float(row[2]) < float(row[1]), r.stdout[-600:])
        text = open(table).read() if os.path.exists(table) else ""
        numbers = re.findall(r"-?\d+", re.sub(r"/\*.*?\*/|#define.*", "", text))
        check("the table has every weight", len(numbers) == N_WEIGHTS, f"{len(numbers)} numbers")

        scored = os.path.join(tmp, "b.tdd")
        subprocess.run([engine, f"datagen {scored} 300 3 300 openings"], capture_output=True,
                       timeout=300)
        # without the times: they differ on a busy machine
        out = [re.sub(r"[\d.]+ s\b", "", run("--selftest", f).stdout.replace(f, ""))
               for f in (data, scored)]
        check("scored openings are skipped like other openings", out[0] == out[1] and
              open(data, "rb").read() != open(scored, "rb").read(), out[1][-300:])

        raw = open(data, "rb").read()
        at = 16 + 40 * 100      # one record in the middle
        damaged = {
            "other magic": b"X" + raw[1:],
            "other record size": raw[:8] + b"\x20" + raw[9:],
            "cut inside a record": raw[:-7],
            "a missing piece": raw[:at] + bytes([raw[at] & 0xFE if raw[at] & 1 else raw[at] | 1]) + raw[at + 1:],
            "an impossible result": raw[:at + 35] + bytes([raw[at + 35] | 6]) + raw[at + 36:],
            "other countdown": raw[:at + 34] + bytes([raw[at + 34] ^ 3]) + raw[at + 35:],
        }
        for what, b in damaged.items():
            path = os.path.join(tmp, "bad.tdd")
            with open(path, "wb") as f:
                f.write(b)
            r = run(path)
            check(f"refuses a file with {what}", r.returncode == 1 and r.stderr.startswith("texel:"),
                  f"exit {r.returncode}: {r.stderr}")
    print(f"texel: {summary.removeprefix('selftest: ')}; {len(damaged)} damaged files, "
          f"{len(fails)} checks failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
