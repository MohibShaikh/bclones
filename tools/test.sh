#!/bin/sh
# Runs every test. usage: tools/test.sh FCLONES. Needs python3, cc, git, and on Linux strace and docker.
# On ARM it leaves out the power cuts, because User-Mode Linux is for x86-64 only. On a Mac also what
# needs a container.
[ -z "$1" ] || set -- "$(realpath "$1")"
cd "$(dirname "$0")/.." || exit 1
[ -x "$1" ] || { echo "usage: tools/test.sh path/to/fclones"; exit 2; }
if [ "$(uname)" = Darwin ]; then t=$(mktemp -d); else t=$(mktemp -d /dev/shm/btest.XXXX); fi
disk=$(mktemp -d "$HOME/bclones-test.XXXX"); trap 'rm -rf "$t" "$disk"' EXIT
export PYTHONDONTWRITEBYTECODE=1
run() { n=$1; shift; "$@" > "$t/$n" 2>&1; echo $? > "$t/$n.exit"; }
run hash python3 tools/hash_test.py ./bclones &
run cache python3 tools/cache_test.py ./bclones 6 &
run waste python3 tools/waste_test.py ./bclones &
run folders python3 tools/folders_test.py ./bclones 600 &
run save-ram python3 tools/save_test.py ./bclones &
run delete python3 tools/delete_test.py ./bclones &
run audit python3 tools/audit_test.py ./bclones &
run limits python3 tools/limits_test.py ./bclones &
run compare python3 tools/compare.py ./bclones "$1" /usr/share/doc &
arch=$(uname -sm | sed "s/Linux x86_64/amd64/; s/Linux aarch64/arm64/")
if [ "$(uname)" = Linux ]; then
  run save-disk env SEED=$$ AT="$disk" python3 tools/save_test.py ./bclones rules moments gaps killed interrupted undo busy &
  run delete-disk env AT="$disk" python3 tools/delete_test.py ./bclones moments gaps undo audited again &
  run root docker run --rm --platform linux/$arch --tmpfs /s:size=40m -v "$PWD/bclones:/b:ro" -v "$PWD/tools/root_test.sh:/t:ro" debian:trixie sh /t &
fi
wait
[ "$arch" != amd64 ] || run power tools/power_test.sh ./bclones
run ignore python3 tools/ignore_test.py ./bclones "$1" 4000
run fuzz python3 tools/fuzz.py ./bclones "$1" 40
bad=0
for f in "$t"/*.exit; do n=$(basename "$f" .exit); r=$(cat "$f"); k=${LINES_SHOWN:-6}; [ "$r" = 0 ] || { bad=1; k=200; }; echo "== $n (exit $r)"; tail -n "$k" "$t/$n"; done
exit $bad
