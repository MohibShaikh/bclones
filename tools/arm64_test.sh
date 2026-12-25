#!/bin/sh
# Runs the tests on ./bclones-arm64 in an emulator. usage: tools/arm64_test.sh FCLONES
# Leaves out what needs strace or a library loaded into the program, and what takes too long here.
# GitHub runs all tests on a real ARM computer.
[ -z "$1" ] || set -- "$(realpath "$1")"
cd "$(dirname "$0")/.." || exit 1
[ -x "$1" ] && [ -x bclones-arm64 ] || { echo "usage: tools/arm64_test.sh path/to/fclones, after ./build.sh arm64"; exit 2; }
exec docker run --rm --shm-size=4g -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD:/p:ro" -v "$(realpath "$1"):/f/fclones:ro" -w /p "$(ARM64=1 ./dev.sh --image)" sh -c '
printf "#!/bin/sh\nexec /usr/bin/qemu-aarch64 -L /usr/aarch64-linux-gnu /p/bclones-arm64 \"\$@\"\n" > /tmp/b; chmod +x /tmp/b
run() { n=$1; shift; "$@" > "/tmp/$n.log" 2>&1; echo $? > "/tmp/$n.exit"; }
run hash python3 tools/hash_test.py /tmp/b &
run cache python3 tools/cache_test.py /tmp/b 2 &
run waste python3 tools/waste_test.py /tmp/b &
run folders python3 tools/folders_test.py /tmp/b 100 &
run delete env ROUNDS=100 python3 tools/delete_test.py /tmp/b rules trees undo large &
run save python3 tools/save_test.py /tmp/b rules stores left_alone python python_audited python_again damaged undo answers &
run limits python3 tools/limits_test.py /tmp/b &
wait
run compare python3 tools/compare.py /tmp/b /f/fclones /usr/share/doc &
run ignore python3 tools/ignore_test.py /tmp/b /f/fclones 1000 &
run fuzz python3 tools/fuzz.py /tmp/b /f/fclones 150 &
wait
bad=0
for f in /tmp/*.exit; do n=$(basename $f .exit); r=$(cat $f); k=2; [ "$r" = 0 ] || { bad=1; k=40; }; echo "== $n (exit $r)"; tail -n $k "/tmp/$n.log"; done
exit $bad'
