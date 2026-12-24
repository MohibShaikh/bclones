#!/bin/sh
# Runs every test. usage: tools/test.sh FCLONES. Needs python3, cc, git, strace and docker.
cd "$(dirname "$0")/.." || exit 1
[ -x "$1" ] || { echo "usage: tools/test.sh path/to/fclones"; exit 2; }
t=$(mktemp -d /dev/shm/btest.XXXX); trap 'rm -rf "$t"' EXIT
run() { n=$1; shift; "$@" > "$t/$n" 2>&1; echo $? > "$t/$n.exit"; }
run hash python3 tools/hash_test.py ./bclones &
run cache python3 tools/cache_test.py ./bclones 6 &
run waste python3 tools/waste_test.py ./bclones &
run save-ram python3 tools/save_test.py ./bclones &
run save-disk env SEED=$$ AT="$HOME/.cache" python3 tools/save_test.py ./bclones rules moments killed interrupted undo busy &
run root docker run --rm --tmpfs /s:size=40m -v "$PWD/bclones:/b:ro" -v "$PWD/tools/root_test.sh:/t:ro" debian:trixie sh /t &
run power tools/power_test.sh ./bclones &
run limits python3 tools/limits_test.py ./bclones &
run compare python3 tools/compare.py ./bclones "$1" /usr/share/doc &
wait
run ignore python3 tools/ignore_test.py ./bclones "$1" 4000
run fuzz python3 tools/fuzz.py ./bclones "$1" 40
bad=0
for f in "$t"/*.exit; do n=$(basename "$f" .exit); r=$(cat "$f"); [ "$r" = 0 ] || bad=1; echo "== $n (exit $r)"; tail -n "${LINES_SHOWN:-6}" "$t/$n"; done
exit $bad
