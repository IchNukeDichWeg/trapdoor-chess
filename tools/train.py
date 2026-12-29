"""tools/train.py -- trains a net for src/nnue.c.

    python3 tools/train.py pack data/v1 data/v1.pack
    python3 tools/train.py run data/v1.pack --name v1
    python3 tools/train.py run data/v1.pack --name v1 --resume
    python3 tools/train.py compare data/v1.pack nets/v1_XXXXXXXXXXXX.nnue
    python3 tools/train.py join BEFORE.nnue AFTER.nnue --name both

Needs PyTorch and `make nnuedata`.

pack  reads the files of tools/datagen.py once and writes the positions worth
      training on (tools/nnuedata.c says which) to PACK.train and PACK.val.
run   trains. runs/NAME/ gets last.pt after every epoch, the loss curve and
      the best weights; Ctrl-C keeps them and --resume goes on from the last
      finished epoch. At the end the best weights are written to
      nets/NAME_HASH.nnue and checked: the engine's score must match the
      float model.
compare  prints the validation loss of nets and of the hand-written eval. The target must
      be the same for all of them. --results takes only the results of the games instead, so
      it also ranks nets that were trained with another --td, --reach or --far.
join  writes one net that scores the positions before the drop like BEFORE and those after it like
      AFTER. The narrower one is filled up to the H of the other with neurons that count for nothing.

Loss: the squared difference of two win rates, sigmoid(score / K) and the
target. K is --k. The target blends the search score and the game result; --reach is
the weight of the score when the search saw past the drop, --far when it did
not. A lower validation loss is not more Elo: only a match decides.

The forward pass rounds the weights and the first layer like the engine does,
and after every step the weights are clipped to what the file can hold. Without
the rounding the 8-bit weights moved the score by 11 cp on average; with it
the engine and the float model differ by about 1 cp.
"""

import argparse
import concurrent.futures
import ctypes
import glob
import hashlib
import json
import math
import os
import struct
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "build", "libnnuedata.so")

# src/nnue.h; the engine checks them against the header of every net
MAGIC, FEATURE_SET = b"TDNNUE1\0", 1
INPUTS, COUNTS, STACKS, L1, L2 = 11 * 768, 25, 8, 16, 32
QA, QU, QB, QC = 255, 127, 64, 512
PRE_BUCKETS = 4                 # king buckets before the drop
PRE_STACKS = 4                  # stacks before the drop
SCALE = 400                     # cp per 1.0 of output
GROUPS = 14                     # ND_GROUPS of tools/nnuedata.c

SAMPLE_BYTES = 32
PACK_FORMAT = 3                 # 3: scored opening positions
SKIPPED = ["read", "games", "copied games", "opening", "in check", "capture or promotion",
           "short mate", "doomed king", "repeated opening position", "train", "val"]
FT_CLIP, BIAS_CLIP = 1.98, 4.0
L1_CLIP, SMALL_CLIP = 127 / QB, 8.0
VAL_LIMIT = 1_000_000           # positions scored after every epoch
MIN_SEEN = 10_000               # training positions a countdown needs for a row of
                                # its own, or 1 in 6,000 if that is fewer
CHECK_POSITIONS, CHECK_CP = 20_000, 4.0   # export check: mean difference allowed


def library():
    if not os.path.exists(LIB):
        sys.exit(f"{LIB} is missing: run make nnuedata")
    lib = ctypes.CDLL(LIB)
    p, i, f, s = ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_char_p
    lib.nd_pack.argtypes, lib.nd_pack.restype = [s, s, s, p, ctypes.c_double], s
    lib.nd_eval.argtypes, lib.nd_eval.restype = [s, p, p, i, p], s
    lib.nd_batch.argtypes, lib.nd_batch.restype = [p, p, i, p, f, f, p, p, p, p, p], None
    lib.nd_groups.argtypes, lib.nd_groups.restype = [p, p, i, p], None
    lib.nd_sum.argtypes, lib.nd_sum.restype = [p, p, p, i, i, i, i], None
    lib.nd_sum_back.argtypes, lib.nd_sum_back.restype = [p, p, p, i, i, i, i, i], None
    lib.nd_init()
    return lib


def cpu_sum(torch, lib, threads):
    """F.embedding_bag(idx, table, mode="sum", padding_idx=INPUTS) with all threads forward and
    backward. PyTorch's own took a third of a training step on a CPU with 56 cores."""
    pool = concurrent.futures.ThreadPoolExecutor(threads)

    def each(f, jobs):
        for done in [pool.submit(f, *j) for j in jobs]:
            done.result()

    class Sum(torch.autograd.Function):
        @staticmethod
        def forward(ctx, idx, table):
            ctx.save_for_backward(idx)
            ctx.rows = table.shape[0]
            n, h = len(idx), table.shape[1]
            out, table = torch.empty(n, h), table.contiguous()
            cuts = [n * t // threads for t in range(threads + 1)]
            each(lib.nd_sum, [(idx.data_ptr(), table.data_ptr(), out.data_ptr(), h, INPUTS, a, b)
                              for a, b in zip(cuts, cuts[1:])])
            return out

        @staticmethod
        def backward(ctx, grad):
            idx, = ctx.saved_tensors
            n, h = grad.shape
            grad, back = grad.contiguous(), torch.zeros(ctx.rows, h)
            each(lib.nd_sum_back, [(idx.data_ptr(), grad.data_ptr(), back.data_ptr(), h, INPUTS, n, t, threads)
                                   for t in range(threads)])
            return None, back

    return Sum.apply


class Progress:
    """One line that moves on a terminal, one line every 5 % elsewhere."""

    def __init__(self, label, total):
        self.label, self.total, self.t0 = label, total, time.time()
        self.last = 0.0
        self.shown = -1

    def show(self, done, extra=""):
        now, tty = time.time(), sys.stdout.isatty()
        step = int(20 * done / self.total)
        if (tty and now - self.last < 0.2 and done < self.total) or (not tty and step == self.shown):
            return
        self.last, self.shown = now, step
        el = now - self.t0
        left = el / done * (self.total - done) if done else 0
        line = (f"{self.label} {done:,}/{self.total:,} ({100 * done / self.total:.0f} %) "
                f"{done / el if el else 0:,.0f}/s, {el / 60:.1f} min, {left / 60:.1f} min left{extra}")
        print(("\r\x1b[K" if tty else "") + line, end="" if tty else "\n", flush=True)
        if tty and done >= self.total:
            print()


# ---- pack ----------------------------------------------------------------

def cmd_pack(a):
    if not 0 <= a.td < 1:
        sys.exit("--td is a share, from 0 to under 1")
    files = []
    for d in a.data:
        there = sorted(glob.glob(os.path.join(d, "shard_*.tdd")))
        if not there:
            sys.exit(f"{d}: no shard_*.tdd files")
        files += there
    outs = [a.pack + ".train", a.pack + ".val"]
    # the .json is written last, so without it the other two are from a run that was killed
    if os.path.exists(a.pack + ".json"):
        sys.exit(f"{a.pack}.json exists; give another name")
    parts = [o + ".part" for o in outs]
    for part in parts:
        open(part, "wb").close()      # an interrupted run leaves one behind
    lib = library()
    if not lib.nd_begin():
        sys.exit("no memory")
    counts = np.zeros(len(SKIPPED), dtype=np.uint64)
    bar = Progress("pack: files", len(files))
    for n, path in enumerate(files, 1):
        why = lib.nd_pack(path.encode(), parts[0].encode(), parts[1].encode(), counts.ctypes.data, a.td)
        if why:
            sys.exit(f"\n{path}: {why.decode()}")
        bar.show(n)
    lib.nd_end()
    got = dict(zip(SKIPPED, (int(c) for c in counts)))
    for part, o, key in zip(parts, outs, ("train", "val")):
        if os.path.getsize(part) != got[key] * SAMPLE_BYTES:
            sys.exit(f"{part} has the wrong size")
    digest = hashlib.sha256()
    for part in parts:
        with open(part, "rb") as f:
            while block := f.read(1 << 24):
                digest.update(block)
    for part, o in zip(parts, outs):
        os.rename(part, o)
    with open(a.pack + ".json.part", "w") as f:
        json.dump({"format": PACK_FORMAT, "from": [os.path.basename(os.path.normpath(d)) for d in a.data],
                   "td": a.td, "counts": got, "sha256": digest.hexdigest()}, f, indent=1)
    os.replace(a.pack + ".json.part", a.pack + ".json")
    for k, v in got.items():
        print(f"  {k:22s} {v:13,}")


def open_pack(name):
    if not os.path.exists(name + ".json"):
        sys.exit(f"{name}.json is missing: run the pack command first")
    meta = json.load(open(name + ".json"))
    if meta["format"] != PACK_FORMAT:
        sys.exit(f"{name} has format {meta['format']}, not {PACK_FORMAT}: pack again")
    sets = []
    for part in ("train", "val"):
        raw = np.fromfile(f"{name}.{part}", dtype=np.uint8)
        if len(raw) != meta["counts"][part] * SAMPLE_BYTES:
            sys.exit(f"{name}.{part} has the wrong size")
        sets.append(raw)
    return sets[0], sets[1], meta["sha256"]


class Batches:
    """Batches in the given order, prepared by a few threads ahead of use."""

    def __init__(self, lib, raw, a):
        self.lib, self.raw, self.a = lib, raw, a
        ks = getattr(a, "score_k", None) or [a.k] * GROUPS
        self.k = np.array(ks, dtype=np.float32)

    def make(self, idx):
        n = len(idx)
        idx = np.ascontiguousarray(idx, dtype=np.int64)
        us, them = (np.empty((n, 32), dtype=np.int32) for _ in range(2))
        count, stack = (np.empty(n, dtype=np.int32) for _ in range(2))
        target = np.empty(n, dtype=np.float32)
        self.lib.nd_batch(self.raw.ctypes.data, idx.ctypes.data, n, self.k.ctypes.data, self.a.reach,
                          self.a.far,
                          *(x.ctypes.data for x in (us, them, count, stack, target)))
        return us, them, count, stack, target

    def go(self, order, size):
        parts = [order[i:i + size] for i in range(0, len(order), size)]
        with concurrent.futures.ThreadPoolExecutor(getattr(self.a, "readers", 4)) as pool:
            queue = []
            for part in parts:
                queue.append(pool.submit(self.make, part))
                if len(queue) >= 3 * getattr(self.a, "readers", 4):
                    yield queue.pop(0).result()
            while queue:
                yield queue.pop(0).result()


def fit_k(lib, raw, k):
    """The width of the sigmoid that best turns the search scores into the
    game results, for every group of positions; k where there are too few."""
    n = len(raw) // SAMPLE_BYTES
    idx = np.sort(np.random.default_rng(2).choice(n, min(n, 4_000_000), replace=False))
    group = np.empty(len(idx), dtype=np.int32)
    lib.nd_groups(raw.ctypes.data, idx.ctypes.data, len(idx), group.ctypes.data)
    rows = raw.reshape(-1, SAMPLE_BYTES)[idx]
    score = rows[:, 24:26].copy().view("<i2")[:, 0].astype(np.float64)
    result, keep = rows[:, 29] / 2, rows[:, 30] == 0
    widths, out = np.geomspace(40, 1500, 120), []
    for g in range(GROUPS):
        m = keep & (group == g) & (np.abs(score) < 3000)
        if m.sum() < 5000:
            out.append(float(k))
            continue
        # evenly over the whole pack: the first ones would all be from one directory
        some = np.flatnonzero(m)[::max(1, int(m.sum()) // 300_000)]
        s, r = score[some], result[some]
        out.append(float(min(widths, key=lambda w: np.logaddexp(0, -s / w) @ r +
                                                   np.logaddexp(0, s / w) @ (1 - r))))
    return out


# ---- model ----------------------------------------------------------------

def build_model(torch, h, factor=False, bag=None):
    """bag: cpu_sum(), for training on a CPU. Then rows are also picked with a product and
    not by index, because the gradient of an index runs on one core there."""
    nn, F = torch.nn, torch.nn.functional

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.ft = nn.Parameter(torch.randn(INPUTS + 1, h) * 0.05)
            # one row per (piece, square) that all king buckets of a phase add to
            # their own, so a rare row learns from the common ones; the file
            # gets the sum (merge)
            self.shared = nn.Parameter(torch.zeros(2 * 768, h)) if factor else None
            self.register_buffer("shared_row", torch.arange(INPUTS) % 768 +
                                 768 * (torch.arange(INPUTS) >= PRE_BUCKETS * 768), persistent=False)
            self.bias = nn.Parameter(torch.full((h,), 0.1))
            self.count = nn.Parameter(torch.zeros(COUNTS, h))
            # every stack starts with the same weights
            self.w1 = nn.Parameter((torch.rand(L1, 2 * h) * 2 - 1).mul(h ** -0.5).repeat(STACKS, 1, 1))
            self.b1 = nn.Parameter(torch.full((STACKS, L1), 0.2))
            self.w2 = nn.Parameter((torch.rand(L2, L1) * 2 - 1).mul(L1 ** -0.5).repeat(STACKS, 1, 1))
            self.b2 = nn.Parameter(torch.full((STACKS, L2), 0.2))
            self.w3 = nn.Parameter(((torch.rand(L2) * 2 - 1) * L2 ** -0.5).repeat(STACKS, 1))
            self.b3 = nn.Parameter(torch.zeros(STACKS))
            with torch.no_grad():
                self.ft[INPUTS].zero_()
                if factor:
                    self.ft.mul_(0.2)     # most of a rare row comes from the shared one

        def table(self):
            if self.shared is None:
                return self.ft
            own = (self.ft[:INPUTS] + self.shared[self.shared_row]).clamp(-FT_CLIP, FT_CLIP)
            return torch.cat([own, self.ft[INPUTS:]])

        @torch.no_grad()
        def merge(self):
            self.ft.copy_(self.table())
            if self.shared is not None:
                self.shared.zero_()

        @staticmethod
        def steps(x, scale):
            """x as the file will hold it, with the gradient of x"""
            return x + (torch.round(x * scale) / scale - x).detach()

        def half(self, idx, row):
            table = self.steps(self.table(), QA)
            v = (bag(idx, table) if bag else F.embedding_bag(idx, table, mode="sum", padding_idx=INPUTS)) + row
            x = v.clamp(0, 1) ** 2
            # the engine rounds down to whole steps of 1 / QU
            return x + (torch.floor(x * (QA * QA / 512)) / QU - x).detach()

        def forward(self, us, them, count, stack):
            if bag:
                return self.forward_cpu(us, them, count, stack)
            n, row = len(stack), self.steps(self.bias, QA) + self.steps(self.count, QA)[count]
            pick = torch.arange(n, device=stack.device)
            x = torch.cat([self.half(us, row), self.half(them, row)], 1)
            h1 = (x @ self.steps(self.w1, QB).reshape(STACKS * L1, -1).T).view(n, STACKS, L1)[pick, stack]
            h1 = (h1 + self.b1[stack]).clamp(0, 1)
            h2 = (h1 @ self.w2.reshape(STACKS * L2, -1).T).view(n, STACKS, L2)[pick, stack]
            h2 = (h2 + self.b2[stack]).clamp(0, 1)
            return (h2 * self.w3[stack]).sum(1) + self.b3[stack]

        def forward_cpu(self, us, them, count, stack):
            n = len(stack)
            c, s = F.one_hot(count.long(), COUNTS).float(), F.one_hot(stack.long(), STACKS).float()
            row, of = self.steps(self.bias, QA) + c @ self.steps(self.count, QA), s.unsqueeze(2)
            x = torch.cat([self.half(us, row), self.half(them, row)], 1)
            h1 = ((x @ self.steps(self.w1, QB).reshape(STACKS * L1, -1).T).view(n, STACKS, L1) * of).sum(1)
            h1 = (h1 + s @ self.b1).clamp(0, 1)
            h2 = ((h1 @ self.w2.reshape(STACKS * L2, -1).T).view(n, STACKS, L2) * of).sum(1)
            h2 = (h2 + s @ self.b2).clamp(0, 1)
            return (h2 * (s @ self.w3)).sum(1) + s @ self.b3

        @torch.no_grad()
        def clip(self):
            self.ft.clamp_(-FT_CLIP, FT_CLIP)
            self.ft[INPUTS].zero_()
            self.count.clamp_(-FT_CLIP, FT_CLIP)
            self.bias.clamp_(-BIAS_CLIP, BIAS_CLIP)
            self.w1.clamp_(-L1_CLIP, L1_CLIP)
            self.w2.clamp_(-SMALL_CLIP, SMALL_CLIP)
            self.w3.clamp_(-SMALL_CLIP, SMALL_CLIP)

    return Net()


def write_net(w, path):
    """w: the float weights as numpy arrays. Returns the path, which gets the
    first 12 digits of the file's hash, so two nets never share a name."""
    h = w["bias"].shape[0]

    def q(x, scale, kind):
        v, info = np.rint(x.astype(np.float64) * scale), np.iinfo(kind)
        if v.min() < info.min or v.max() > info.max:
            raise ValueError("a weight does not fit the file")
        return v.astype(kind).tobytes()

    body = [q(w["ft"][:INPUTS], QA, "<i2"), q(w["bias"], QA, "<i2"), q(w["count"], QA, "<i2")]
    for s in range(STACKS):
        body += [q(w["w1"][s], QB, "i1"), q(w["b1"][s], QU * QB, "<i4"),
                 q(w["w2"][s], QC, "<i2"), q(w["b2"][s], QU * QB * QC, "<i4"),
                 q(w["w3"][s], QC, "<i2"), q(w["b3"][s:s + 1], QU * QB * QC, "<i4")]
    body = b"".join(body)
    data = struct.pack("<8s6IiIQ", MAGIC, FEATURE_SET, h, INPUTS, STACKS, L1, L2, SCALE, 0,
                       fnv1a(body)) + body
    out = f"{path}_{hashlib.sha256(data).hexdigest()[:12]}.nnue"
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    return out


def net_width(path):
    with open(path, "rb") as f:
        return struct.unpack("<8s6IiIQ", f.read(48))[2]


def read_net(path, hidden):
    """The float weights of a net file, with the names of the model. A larger --hidden adds
    first-layer columns with small random weights that no later layer reads yet, so the
    scores are the same until training changes them."""
    raw = open(path, "rb").read()
    head, at = struct.unpack("<8s6IiIQ", raw[:48]), 48
    h, w = head[2], {}
    if head[:2] != (MAGIC, FEATURE_SET) or head[3:8] != (INPUTS, STACKS, L1, L2, SCALE) or fnv1a(raw[48:]) != head[-1]:
        sys.exit(f"{path}: not a net of this shape, or damaged")
    if hidden < h:
        sys.exit(f"--init: {path} has H {h}, more than --hidden")

    def take(kind, scale, *shape):
        nonlocal at
        x = np.frombuffer(raw, kind, math.prod(shape), at).reshape(shape)
        at += x.nbytes
        return (x / scale).astype(np.float32)

    w["ft"], w["bias"], w["count"] = take("<i2", QA, INPUTS, h), take("<i2", QA, h), take("<i2", QA, COUNTS, h)
    parts = [[take("i1", QB, L1, 2 * h), take("<i4", QU * QB, L1), take("<i2", QC, L2, L1),
              take("<i4", QU * QB * QC, L2), take("<i2", QC, L2), take("<i4", QU * QB * QC, 1)[0]]
             for _ in range(STACKS)]
    for k, x in zip(("w1", "b1", "w2", "b2", "w3", "b3"), zip(*parts)):
        w[k] = np.stack(x)
    more, rng = hidden - h, np.random.default_rng(3)
    if more:
        w["ft"] = np.hstack([w["ft"], rng.normal(0, 0.05, (INPUTS, more)).astype(np.float32)])
        w["bias"] = np.append(w["bias"], np.full(more, 0.1, np.float32))
        w["count"] = np.hstack([w["count"], np.zeros((COUNTS, more), np.float32)])
        gap = np.zeros((STACKS, L1, more), np.float32)
        w["w1"] = np.concatenate([w["w1"][:, :, :h], gap, w["w1"][:, :, h:], gap], 2)
    w["ft"] = np.vstack([w["ft"], np.zeros((1, hidden), np.float32)])     # the empty row
    return w


def fnv1a(data):
    h = 0xCBF29CE484222325
    for b in data:
        h = (h ^ b) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return h


# ---- train ----------------------------------------------------------------

def init_name(path):
    return os.path.basename(path if path.endswith(".nnue") else os.path.dirname(os.path.abspath(path)))


def rate(step, total, a):
    """learning rate: a short warm-up, then a half cosine down to lr / 100"""
    warm = min(1000, total // 20)
    if step < warm:
        return a.lr * (step + 1) / warm
    t = (step - warm) / max(1, total - warm)
    return a.lr * (0.01 + 0.99 * 0.5 * (1 + math.cos(math.pi * t)))


def save(torch, obj, path):
    torch.save(obj, path + ".tmp")
    os.replace(path + ".tmp", path)


def fill_counts(rows, raw):
    """The countdown rows with too few positions in the samples raw take over
    the row two plies later, which has the same side to move. The random
    openings leave the first plies out of the data, and a row that stays zero is
    worth up to 180 cp of error there (docs/plan_m6.md). Scored openings do not
    change that for 21-24: each position is used once, and only 1, 20, 400 and
    7,602 exist at 24, 23, 22 and 21. Changes rows, returns the filled ones."""
    seen = np.bincount(raw.reshape(-1, SAMPLE_BYTES)[:, 26], minlength=COUNTS)
    need = min(MIN_SEEN, seen.sum() // 6000)
    filled = [c for c in range(3, COUNTS) if seen[c] < max(need, 1)]
    for c in filled:
        rows[c] = rows[c - 2]
    return filled


def of_phase(raw, phase):
    """the numbers of the samples a run uses. The two halves of the net have no weight in
    common but the bias, so each can be trained alone."""
    count = raw.reshape(-1, SAMPLE_BYTES)[:, 26]
    return np.arange(len(count)) if phase == "all" else np.flatnonzero((count > 0) == (phase == "before"))


def other_half(w, phase):
    """the weights that the samples of a phase never use, as views of w: feature rows, countdown
    rows and stacks"""
    ft, late = PRE_BUCKETS * 768, phase == "after"
    return ([w["ft"][:ft] if late else w["ft"][ft:INPUTS], w["count"][1:] if late else w["count"][:1]] +
            [w[k][:PRE_STACKS] if late else w[k][PRE_STACKS:] for k in ("w1", "b1", "w2", "b2", "w3", "b3")])


def cmd_run(a):
    import torch
    F = torch.nn.functional
    device = a.device or ("mps" if torch.backends.mps.is_available()
                          else "cuda" if torch.cuda.is_available() else "cpu")
    if a.threads:
        torch.set_num_threads(a.threads)
    if not 0 < a.hidden <= 1024 or a.hidden % 32:
        sys.exit("--hidden must be a multiple of 32, at most 1024 (src/nnue.h)")
    out_dir = os.path.join(ROOT, "runs", a.name)
    last = os.path.join(out_dir, "last.pt")
    if os.path.exists(last) and not a.resume and not a.probe:
        sys.exit(f"{last} exists: add --resume, or use another --name")
    if a.resume and not os.path.exists(last):
        sys.exit(f"{last} does not exist: nothing to resume")
    lib = library()
    train, val, pack_hash = open_pack(a.pack)
    ids, val_ids = of_phase(train, a.phase), of_phase(val, a.phase)
    n_train, n_val = len(ids), len(val_ids)
    if a.limit:
        n_train = min(n_train, a.limit)
    per_epoch = n_train // a.batch
    if not per_epoch:
        sys.exit("fewer positions than one batch")
    if a.calibrate:
        a.score_k = fit_k(lib, train, a.k)
        print("score to win rate, K by group: " + " ".join(f"{x:.0f}" for x in a.score_k))
    val_order = val_ids[np.random.default_rng(0).permutation(n_val)[:VAL_LIMIT]]
    if not a.probe:
        os.makedirs(out_dir, exist_ok=True)
    torch.manual_seed(a.seed)
    bag = cpu_sum(torch, lib, torch.get_num_threads()) if device == "cpu" else None
    net = build_model(torch, a.hidden, a.factor, bag).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=a.wd)
    recipe = {k: getattr(a, k) for k in ("hidden", "batch", "epochs", "lr", "wd", "k", "reach",
                                         "far", "seed", "limit")}
    recipe["score_k"] = getattr(a, "score_k", None)
    recipe["factor"], recipe["phase"] = a.factor, a.phase
    recipe["init"] = init_name(a.init) if a.init else None
    recipe["pack"] = pack_hash      # not the name: the file behind it can change
    start, best, best_w, curve = 0, float("inf"), None, []
    saved = 0
    if a.resume:
        ck = torch.load(last, map_location="cpu", weights_only=True)
        ck["recipe"].setdefault("score_k", None)     # runs from before --calibrate
        ck["recipe"].setdefault("factor", False)
        ck["recipe"].setdefault("init", None)
        ck["recipe"].setdefault("phase", "all")
        if ck["recipe"] != recipe:
            sys.exit(f"--resume needs the settings of the first run: {ck['recipe']}")
        net.load_state_dict(ck["net"])
        opt.load_state_dict(ck["opt"])
        start, best, best_w, curve = ck["epoch"], ck["best"], ck["best_w"], ck["curve"]
        saved = start
    print(f"{device}, {n_train:,} positions to train on, {len(val_order):,} to validate, "
          f"H {a.hidden}, epochs {start + 1} to {a.epochs}", flush=True)

    def to_device(batch):
        return [torch.from_numpy(x).to(device) for x in batch]

    def loss_of(batch):
        us, them, count, stack, target = batch
        return (torch.sigmoid(net(us, them, count, stack) * (SCALE / a.k)) - target) ** 2

    source, val_source = Batches(lib, train, a), Batches(lib, val, a)
    keep_half = False
    if a.init:
        if a.init.endswith(".nnue"):
            w = {k: torch.from_numpy(v) for k, v in read_net(a.init, a.hidden).items()}
        else:
            w = torch.load(a.init, map_location="cpu", weights_only=True)["best_w"]
        if a.factor:                        # the rows are complete, nothing is left to share
            w["shared"] = w.get("shared", torch.zeros(2 * 768, a.hidden))
        elif "shared" in w:
            sys.exit("--init: that run used --factor, so this one needs it too")
        # both halves use the bias, and a wider one has no place in the old half
        keep_half = a.phase != "all" and not (a.init.endswith(".nnue") and net_width(a.init) != a.hidden)
        net.bias.requires_grad_(not keep_half)
    if a.init and not a.resume:
        net.load_state_dict(w)
        with torch.no_grad():
            parts = [loss_of(to_device(x)).sum().item() for x in val_source.go(val_order, a.batch)]
        print(f"starts from {init_name(a.init)}: val {sum(parts) / len(val_order):.6f}",
              flush=True)
    if a.probe:
        probe(a, net, opt, loss_of, to_device, source, n_train, device)
        return
    try:
        for epoch in range(start, a.epochs):
            order = ids[np.random.default_rng([a.seed, epoch]).permutation(n_train)]
            bar = Progress(f"epoch {epoch + 1}/{a.epochs}, positions", per_epoch * a.batch)
            total = torch.zeros((), device=device)
            shown, seen = "", 0
            for b, batch in enumerate(source.go(order[:per_epoch * a.batch], a.batch)):
                for g in opt.param_groups:
                    g["lr"] = rate(epoch * per_epoch + b, a.epochs * per_epoch, a)
                loss = loss_of(to_device(batch)).mean()
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
                net.clip()
                total += loss.detach()
                seen += 1
                if b % 100 == 99:
                    shown = f", loss {total.item() / seen:.6f}"
                bar.show((b + 1) * a.batch, shown)
            train_loss = total.item() / seen
            with torch.no_grad():
                parts = [loss_of(to_device(x)).sum().item() for x in val_source.go(val_order, a.batch)]
            val_loss = sum(parts) / len(val_order)
            if not math.isfinite(val_loss):
                sys.exit("the loss is not a number; stopped, last.pt is from the epoch before")
            curve.append((epoch + 1, train_loss, val_loss))
            if val_loss < best:
                best = val_loss
                best_w = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
            save(torch, {"net": net.state_dict(), "opt": opt.state_dict(), "epoch": epoch + 1,
                         "best": best, "best_w": best_w, "curve": curve, "recipe": recipe}, last)
            saved = epoch + 1
            with open(os.path.join(out_dir, "curve.csv"), "w") as f:
                f.write("epoch,train,val\n" + "".join(f"{e},{t:.6f},{v:.6f}\n" for e, t, v in curve))
            print(f"epoch {epoch + 1}: train {train_loss:.6f}, val {val_loss:.6f}"
                  f"{', best so far' if val_loss == best else ''}, "
                  f"left {(time.time() - bar.t0) * (a.epochs - epoch - 1) / 60:.0f} min", flush=True)
    except KeyboardInterrupt:
        sys.exit(f"\nstopped; epochs 1 to {saved} are in {os.path.relpath(last, ROOT)}, "
                 f"--resume goes on from there" if saved else "\nstopped, nothing saved yet")

    if keep_half:       # weight decay has shrunk what no sample used
        net.load_state_dict(w)
        net.merge()
        old = [x.detach().cpu().clone() for x in other_half(net.state_dict(), a.phase)]
    net.load_state_dict(best_w)
    net.merge()
    best_w = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
    if keep_half:
        for x, y in zip(other_half(best_w, a.phase), old):
            x.copy_(y)
        print("the other half of the net is that of " + init_name(a.init))
    # after the drop the countdown is 0, so such samples say nothing about the other rows;
    # with every position the slice is a view, not a copy of gigabytes
    rows = train.reshape(-1, SAMPLE_BYTES)
    filled = [] if a.phase == "after" else fill_counts(
        best_w["count"], rows[:n_train] if a.phase == "all" else rows[ids[:n_train]])
    if filled:
        print(f"countdown {', '.join(map(str, filled))}: too few positions, "
              f"took over the row two plies later")
    net.load_state_dict(best_w)
    path = write_net({k: v.numpy() for k, v in best_w.items()}, os.path.join(ROOT, "nets", a.name))
    print(f"wrote {os.path.relpath(path, ROOT)}")
    # the file in the engine's own code against the float model
    idx = val_order[:CHECK_POSITIONS]
    got = engine_scores(lib, path, val, idx)
    with torch.no_grad():
        want = np.concatenate([net(*to_device(x)[:4]).cpu().numpy() * SCALE
                               for x in val_source.go(idx, a.batch)])
    keep = np.abs(want) < 3000        # the engine caps its score
    keep &= ~doomed(val, idx)
    diff = np.abs(got - want)[keep]
    print(f"engine against float model: mean {diff.mean():.2f} cp, 99 % {np.percentile(diff, 99):.1f}, "
          f"largest {diff.max():.1f}, over {keep.sum():,} positions")
    if diff.mean() > CHECK_CP:
        sys.exit("FAIL: the engine does not compute what was trained")
    report(lib, a, val, [None, path])


def probe(a, net, opt, loss_of, to_device, source, n_train, device):
    """The speed of the training loop on this machine. The first steps do not
    count: they allocate memory and, on a GPU, compile."""
    order = np.random.default_rng(1).integers(0, n_train, 200_000_000 // a.batch * a.batch)   # any phase: only the speed counts
    t0, steps, loss = 0.0, -10, None
    for batch in source.go(order, a.batch):
        loss = loss_of(to_device(batch)).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        net.clip()
        steps += 1
        if steps == 0:
            loss.item()         # waits for the device
            t0 = time.time()
        elif steps > 0 and steps % 10 == 0 and time.time() - t0 >= a.probe:
            break
    loss.item()
    print(f"probe: {device}, {steps * a.batch / (time.time() - t0):,.0f} positions/s")


# ---- compare ---------------------------------------------------------------

def engine_scores(lib, path, raw, idx):
    idx = np.ascontiguousarray(idx, dtype=np.int64)
    out = np.empty(len(idx), dtype=np.int32)
    why = lib.nd_eval(path.encode() if path else None, raw.ctypes.data, idx.ctypes.data, len(idx),
                      out.ctypes.data)
    if why:
        sys.exit(why.decode())
    return out


def doomed(raw, idx):
    """positions where eval() may answer without the net (src/eval.c)"""
    cd = raw.reshape(-1, SAMPLE_BYTES)[idx, 26]
    return (cd > 0) & (cd <= 3)


def report(lib, a, raw, nets):
    idx = np.random.default_rng(0).permutation(len(raw) // SAMPLE_BYTES)[:VAL_LIMIT]
    count, target = [], []
    for _, _, c, _, t in Batches(lib, raw, a).go(idx, 65536):
        count.append(c)
        target.append(t)
    count, target = np.concatenate(count), np.concatenate(target)
    phases = [("all", count >= 0), ("before the drop", count > 0), ("24-13", count > 12), ("12-5", (count > 4) & (count < 13)),
              ("4-1", (count > 0) & (count < 5)), ("after the drop", count == 0)]
    print("validation loss x 1000 by countdown")
    print(f"  {'':34s}" + "".join(f"{name:>16s}" for name, _ in phases))
    for path in nets:
        # the scores in double: a score of 15000 cp overflows nothing there
        p = 1 / (1 + np.exp(-engine_scores(lib, path, raw, idx).astype(np.float64) / a.k))
        err = 1000 * (p - target) ** 2
        name = os.path.basename(path) if path else "hand-written eval"
        print(f"  {name:34s}" + "".join(f"{err[m].mean():16.3f}" for _, m in phases))


def by_results(lib, a, raw, nets):
    """Which net tells the results of held-out games best? Each net gets its own K in each of the
    14 groups, so neither the size of its centipawns nor its training target counts. The error
    margin comes from 200 blocks of neighbouring positions, because the positions of a game
    share its result. The first net is the one the others are compared with."""
    idx = np.arange(len(raw) // SAMPLE_BYTES)[::max(1, len(raw) // SAMPLE_BYTES // VAL_LIMIT)]
    rows = raw.reshape(-1, SAMPLE_BYTES)[idx]
    keep = (rows[:, 30] == 0) & ~doomed(raw, idx)
    idx, rows = idx[keep], rows[keep]
    if len(idx) < 20_000:       # 100 for each block, more than most games have
        sys.exit("--results needs at least 20,000 positions with a game result in the validation part")
    group, result, widths = np.empty(len(idx), dtype=np.int32), rows[:, 29] / 2, np.geomspace(40, 1500, 80)
    lib.nd_groups(raw.ctypes.data, idx.ctypes.data, len(idx), group.ctypes.data)
    block, first = np.arange(len(idx)) * 200 // len(idx), None
    size = np.bincount(block)
    print(f"distance from the results of {len(idx):,} held-out positions x 1000, best K per group, lower is better")
    for path in nets:
        score = engine_scores(lib, path, raw, idx).astype(np.float64)
        err = np.empty(len(idx))
        for g in range(GROUPS):
            m = np.flatnonzero(group == g)
            if len(m):
                err[m] = min(((1 / (1 + np.exp(-score[m] / w)) - result[m]) ** 2 for w in widths), key=np.mean)
        first = err if first is None else first
        d = np.bincount(block, 1000 * (err - first)) / size
        name = os.path.basename(path) if path else "hand-written eval"
        print(f"  {name:34s}{1000 * err.mean():9.3f}  {d.mean():+7.3f} +/- {1.96 * d.std(ddof=1) / len(d) ** 0.5:.3f}")


def join(before, after):
    """float weights of a net with the half before the drop of one net file and the half after it of another"""
    h = max(net_width(before), net_width(after))
    w, late = read_net(before, h), read_net(after, h)
    for x, y in zip(other_half(w, "before"), other_half(late, "before")):
        x[...] = y
    for x in w, late:       # to whole steps of the file: the bias of a neuron that read_net adds is not one
        x["bias"] = np.rint(x["bias"] * QA) / QA
    w["count"][0] += late["bias"] - w["bias"]      # the halves share the bias, row 0 makes up for it
    return w


def cmd_join(a):
    print("wrote", write_net(join(a.before, a.after), os.path.join(ROOT, "nets", a.name)))


def cmd_compare(a):
    if a.results:
        if a.calibrate:
            sys.exit("--results fits its own K, without --calibrate")
        _, val, _ = open_pack(a.pack)
        return by_results(library(), a, val, a.nets or [None])
    lib = library()
    train, val, _ = open_pack(a.pack)
    if a.calibrate:
        a.score_k = fit_k(lib, train, a.k)
    report(lib, a, val, [None] + a.nets)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("pack")
    s.add_argument("data", nargs="+", help="directories of tools/datagen.py")
    s.add_argument("pack", help="the output, without an ending")
    s.add_argument("--td", type=float, default=0, help="the share of the later scores of the game in every score "
                   "(0 = none; 0.7 was nearest to deep searches). Wants run --reach 0.95 --far 0.95")
    s.set_defaults(f=cmd_pack)
    s = sub.add_parser("run")
    s.add_argument("pack")
    s.add_argument("--name", required=True)
    s.add_argument("--hidden", type=int, default=256, help="H, a multiple of 32")
    s.add_argument("--epochs", type=int, default=20)
    s.add_argument("--batch", type=int, default=16384)
    s.add_argument("--lr", type=float, default=1e-3)
    s.add_argument("--wd", type=float, default=0.01)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--factor", action="store_true", help="share first-layer rows between king buckets")
    s.add_argument("--limit", type=int, default=0, help="only the first N training positions")
    s.add_argument("--init", metavar="LAST.PT", help="start from the best weights of another run with the same --hidden, "
                   "or from a net file (.nnue, --hidden may be larger), not from random ones; wants a smaller --lr and fewer --epochs")
    s.add_argument("--phase", choices=("all", "before", "after"), default="all",
                   help="only positions before or after the drop. The other half of the net stays that of --init, and is useless without it or with a larger --hidden")
    s.add_argument("--resume", action="store_true")
    s.add_argument("--probe", type=float, metavar="SECONDS", default=0,
                   help="only measure the speed for so long; writes nothing")
    s.add_argument("--readers", type=int, default=4, help="threads that prepare batches")
    s.add_argument("--threads", type=int, default=0,
                   help="CPU threads of PyTorch; it does not see the limit of a container by itself")
    s.add_argument("--device", choices=("mps", "cuda", "cpu"))
    s.set_defaults(f=cmd_run)
    c = sub.add_parser("compare")
    c.add_argument("pack")
    c.add_argument("nets", nargs="*")
    c.add_argument("--results", action="store_true",
                   help="against the game results only, with the best K for each net: ranks nets of different targets")
    c.set_defaults(f=cmd_compare)
    j = sub.add_parser("join")
    j.add_argument("before", metavar="BEFORE.nnue")
    j.add_argument("after", metavar="AFTER.nnue")
    j.add_argument("--name", required=True)
    j.set_defaults(f=cmd_join)
    for s in (s, c):
        s.add_argument("--reach", type=float, default=0.75)
        s.add_argument("--far", type=float, default=0.5)
        s.add_argument("--calibrate", action="store_true",
                       help="fit the cp to win rate of the scores per countdown and piece count")
        s.add_argument("--k", type=float, default=200, help="cp to win rate: sigmoid(cp / K)")
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
