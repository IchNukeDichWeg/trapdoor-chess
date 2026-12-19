#!/bin/sh
# tools/freeze.sh COMMIT NAME -- build a frozen engine for the anchor ladder.
#
#   sh tools/freeze.sh 4d3b52d m3    ->  engines/m3/trapdoor + engines/m3/INFO
#
# The source comes from git (git archive), not from the working tree, so the
# binary is the committed version even with local edits. It is built with
# `make release` for this machine; binaries are not committed because
# -mcpu=native makes them machine-specific. The bench signature must match
# that commit's tests/bench_signature.txt (when the commit has one), or
# nothing is written. engines/NAME appears only after every check passed.
set -eu

fail() { echo "freeze: $*" >&2; exit 1; }

if [ $# -ne 2 ]; then
    echo "usage: sh tools/freeze.sh COMMIT NAME" >&2
    exit 2
fi
commit=$1
name=$2
case $name in
    ''|.*|*[!A-Za-z0-9._-]*) fail "NAME must be letters, digits, . _ - and not start with a dot" ;;
esac
root=$(cd "$(dirname "$0")/.." && pwd)
out="$root/engines/$name"
full=$(git -C "$root" rev-parse --verify --quiet "$commit^{commit}") || fail "no commit $commit"
[ -e "$out" ] && fail "engines/$name exists; remove it first if you mean to rebuild"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 130' INT TERM
mkdir "$tmp/src" "$tmp/out"
git -C "$root" archive -o "$tmp/src.tar" "$full" || fail "git archive failed"
tar -x -C "$tmp/src" -f "$tmp/src.tar"
echo "building $name from $full"
make -C "$tmp/src" release > "$tmp/build.log" 2>&1 || { cat "$tmp/build.log"; fail "build failed"; }
cp "$tmp/src/build/trapdoor" "$tmp/out/trapdoor"

log=$(printf 'bench\nquit\n' | "$tmp/out/trapdoor") || fail "bench exited with an error"
bench=$(printf '%s\n' "$log" | awk '/^Nodes searched/ {print $3}' | tail -1)
case $bench in
    ''|*[!0-9]*) fail "no bench signature in the engine output" ;;
esac
want=$(git -C "$root" show "$full:tests/bench_signature.txt" 2>/dev/null | tr -d '[:space:]') || want=
if [ -n "$want" ] && [ "$bench" != "$want" ]; then
    fail "bench $bench differs from the commit's signature $want"
fi

{
    echo "name   $name"
    echo "commit $full"
    echo "bench  $bench${want:+ (matches tests/bench_signature.txt)}"
    echo "built  $(TZ=Europe/Zurich date '+%d.%m.%Y %H:%M %Z') on $(uname -sm)"
} > "$tmp/out/INFO"
mkdir -p "$root/engines"
mv "$tmp/out" "$out"
cat "$out/INFO"
