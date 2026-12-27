#!/usr/bin/env bash
# tools/box_setup.sh -- a fresh Ubuntu machine (x86-64) to a tested engine.
#
#   git clone https://github.com/IchNukeDichWeg/trapdoor-chess.git && cd trapdoor-chess
#   bash tools/box_setup.sh             # everything
#   bash tools/box_setup.sh --no-torch  # without PyTorch, for a box that trains no net
#   bash tools/box_setup.sh --no-tests  # skips make test, for a second box of the same kind
#
# 1. Prints how many CPUs and how much memory the box really gives (the cgroup limit, not
#    nproc). Look at it first: a box with far fewer CPUs than the offer said goes back.
# 2. Installs compilers, tmux and a Python environment in .venv.
# 3. Builds the engine with gcc, with clang, and with clang and a profile. Each has to
#    give the bench of tests/bench_signature.txt. The fastest becomes build/trapdoor.
# 4. Runs the suites of make test.
# 5. Measures speed, data, match and training rates (tools/box_rates.py) into
#    build/box.json, which tools/box_plan.py turns into hours per job.
#
# It can run again at any time. Run it inside tmux.
set -euo pipefail
cd "$(dirname "$0")/.."

torch=1 tests=1 bad=
for a in "$@"; do
    case $a in
        --no-torch) torch=0 ;;
        --no-tests) tests=0 ;;
        *) sed -n '2,20p' "$0"; exit 2 ;;
    esac
done
[ "$(uname -s)" = Linux ] || { echo "box_setup: this is for Linux" >&2; exit 1; }
say() { printf '\n== %s %s\n' "$(TZ=Europe/Zurich date '+%d.%m.%Y %H:%M')" "$*"; }
root=; [ "$(id -u)" = 0 ] || root=sudo

say "1/5 the machine"
if command -v python3 > /dev/null; then echo "CPUs: $(python3 tools/cores.py --all)"; else echo "CPUs: nproc $(nproc), limit after step 2"; fi
grep -m1 'model name' /proc/cpuinfo || true
for f in avx2 bmi2 avx512f avx512_vnni avx_vnni; do
    if grep -qw "$f" /proc/cpuinfo; then echo "  $f yes"; else echo "  $f no"; fi
done
free -g | sed -n 2p
for f in /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory/memory.limit_in_bytes; do
    [ ! -r "$f" ] || echo "memory limit of the container: $(cat "$f")"
done
df -h . | tail -1
[ "$(df --output=avail -BG . | tail -1 | tr -dc 0-9)" -ge 60 ] || echo "WARNING: under 60 GB free; data and packs of a day need that much"
if command -v nvidia-smi > /dev/null; then nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || true; else echo "no NVIDIA GPU"; fi
grep -qw avx2 /proc/cpuinfo || { echo "box_setup: no AVX2, the net would run in plain C. Take another box." >&2; exit 1; }

say "2/5 packages"
export DEBIAN_FRONTEND=noninteractive
$root apt-get update -qq
$root apt-get install -y -qq build-essential clang lld llvm python3-venv tmux git tzdata rsync > /dev/null
# older sanitizer runtimes stop at once where the kernel randomizes addresses more
[ "$(cat /proc/sys/vm/mmap_rnd_bits 2> /dev/null || echo 0)" -le 28 ] || $root sysctl -q -w vm.mmap_rnd_bits=28 2> /dev/null || true
# a login that ends must not take the tmux server with it
if command -v loginctl > /dev/null; then $root loginctl enable-linger "$(id -un)" 2> /dev/null || echo "no linger here (a container): tmux alone has to do"; fi
py=$PWD/.venv/bin/python
if [ ! -x "$py" ]; then
    python3 -m venv .venv
    if ! "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then     # Ubuntu 22.04
        "$py" -m pip install -q uv
        "$py" -m uv python install -q 3.12
        "$py" -m uv venv -q --seed --clear --python 3.12 .venv312
        rm -rf .venv && ln -s .venv312 .venv
    fi
fi
"$py" -m pip install -q -r requirements.txt
if [ $torch = 1 ] && ! "$py" -c 'import torch' 2> /dev/null; then
    if command -v nvidia-smi > /dev/null; then
        "$py" -m pip install -q torch
    else
        "$py" -m pip install -q torch --index-url https://download.pytorch.org/whl/cpu
    fi
fi
cpus=$("$py" tools/cores.py)
echo "CPUs: $("$py" tools/cores.py --all)"

say "3/5 builds"
want=$(tr -d '[:space:]' < tests/bench_signature.txt)
build() {   # NAME TARGET FILE CC
    make -s BUILD="build/$1" CC="$4" PYTHON="$py" "$2" > "build/$1.log" 2>&1 || { echo "  $1: the build failed, see build/$1.log"; return 0; }
    got=$(printf 'bench\nquit\n' | "build/$1/$3" | awk '/^Nodes searched/ {print $3}')
    if [ "$got" = "$want" ]; then echo "  $1: bench $got"; cp "build/$1/$3" "build/$1.engine"; else echo "  $1: WRONG BENCH $got, not $want"; fi
}
mkdir -p build
rm -f build/*.engine
build gcc release trapdoor gcc &
build clang release trapdoor "clang -fuse-ld=lld" &
build clang-pgo pgo trapdoor-pgo "clang -fuse-ld=lld" &
wait
best= ; cc=cc
for e in gcc clang clang-pgo; do
    [ -x "build/$e.engine" ] || continue
    if [ -z "$best" ]; then best=$e; continue; fi
    line=$("$py" tools/speed.py "build/$best.engine" "build/$e.engine" --fens tests/fixtures/speed_fens.txt --nodes 50000 --rounds 8 2> /dev/null | grep 'B / A')
    echo "  $e against $best: ${line#B / A speed: }"
    case $line in *"speed: +"*) best=$e ;; esac
done
[ -n "$best" ] || { echo "box_setup: no build gives the bench $want" >&2; exit 1; }
case $best in clang*) cc="clang -fuse-ld=lld" ;; gcc) cc=gcc ;; esac
make -s -j"$cpus" CC="$cc" PYTHON="$py" release debug sanitize race plain texel relabel nnuedata
cp "build/$best.engine" build/trapdoor      # newer than its sources, so make leaves it alone
echo "$best" > build/compiler
echo "  build/trapdoor is the $best build"

if [ $tests = 1 ]; then
    say "4/5 tests"
    # a failure is told at the end; the rates do not depend on it
    "$py" tools/run_tests.py --make "CC='$cc' PYTHON=$py" || bad="tests failed, see above and build/tests"
    "$py" tools/box_selftest.py || bad="$bad box_selftest.py failed"
    cmp -s "build/$best.engine" build/trapdoor || { echo "box_setup: the tests replaced build/trapdoor" >&2; exit 1; }
else
    say "4/5 tests skipped"
fi

say "5/5 rates"
"$py" tools/box_rates.py
[ -z "$bad" ] || { say "NOT READY: $bad"; exit 1; }
say "ready. Next: $py tools/box_plan.py --until 'DD.MM HH:MM'"
