#!/bin/sh
# Cuts the power of a small virtual computer right after save, delete or undo, and looks at the files.
# usage: power_test.sh BCLONES. Needs docker, which gets the kernel for it from Debian.
b=$(realpath "$1"); docker image inspect bclones-uml > /dev/null 2>&1 || printf 'FROM debian:trixie\nRUN apt-get update -qq && apt-get install -y -qq --no-install-recommends user-mode-linux e2fsprogs > /dev/null\n' | docker build -q -t bclones-uml - > /dev/null || exit 2
exec docker run --rm --network none --tmpfs /w:size=1200m,exec --tmpfs /dev/shm:size=1g,exec -v "$b:/b:ro" bclones-uml timeout -k 1 400 sh -c '
cat > /w/init <<"I"
#!/bin/sh
mount -t proc p /proc; mount -t sysfs s /sys 2> /dev/null; mount /dev/ubda /mnt; export HOME=/mnt/h PATH=/usr/sbin:/usr/bin:/sbin:/bin; cd /mnt
K=node_modules/k
if [ -e step ]; then
  n=0; bad=0; ps="old new"; [ $(cat step) = delete ] && ps=new
  for i in 1 2 3 4 5; do for p in $ps; do n=$((n + 1)); [ "$(sha256sum < $p/$K/$i 2> /dev/null)" = "$(cat sum$i)" ] || bad=$((bad + 1)); done; done
  echo "RESULT $(cat step): $bad of $n files are damaged"
else
  mkdir -p old/$K new/$K h; for i in 1 2 3 4 5; do head -c 200000 /dev/urandom > old/$K/$i; sha256sum < old/$K/$i > sum$i; done; echo MODE > step; sync
  # The new files are only in memory, and have a second name, so that save keeps them.
  for i in 1 2 3 4 5; do cp old/$K/$i new/$K/$i; ln new/$K/$i new/$K/again$i; done
  case MODE in
  save | undo) /b save --apply . > /dev/null || echo "RESULT save failed";;
  *) /b delete --apply old --keep new > /dev/null && [ ! -e old ] || echo "RESULT delete failed";;
  esac
  [ MODE = undo ] || [ MODE = back ] && { sync; /b undo > /dev/null || echo "RESULT undo failed"; }
  sleep WAIT
fi
echo READY; sleep 1000
I
# Runs it until it says READY, and pulls the plug. Fails if it never did: on a busy computer,
# User-Mode Linux sometimes does not start.
boot() {
  : > /w/out$1
  linux.uml ubd0=/w/disk$1 root=/dev/root rootfstype=hostfs rootflags=/ rw init=/w/i$1 mem=192M con=null con0=fd:0,fd:1 quiet < /dev/null > /w/out$1 2>&1 & p=$!
  t=0; until grep -aq READY /w/out$1 || [ $t = 250 ]; do sleep 0.1; t=$((t + 1)); done
  for q in /proc/[0-9]*; do grep -aq "ubd0=/w/disk$1\b" $q/cmdline 2> /dev/null && kill -9 ${q#/proc/} 2> /dev/null; done
  wait $p 2> /dev/null; grep -aq READY /w/out$1
}
one() {
  n=$1$2; sed "s/MODE/$1/g; s/WAIT/$2/" /w/init > /w/i$n; chmod +x /w/i$n
  for try in 1 2 3 4 5 6; do
    rm -f /w/disk$n; truncate -s 48M /w/disk$n; mke2fs -q -t ext4 /w/disk$n; boot $n && break; echo "did not start, $1 $2, try $try"
  done
  for try in 1 2 3 4 5 6; do boot $n && break; echo "did not start again, $1 $2, try $try"; done
  r=$(tr -d "\r" < /w/out$n | grep -a -m 1 RESULT); echo "power lost $2 s after $1: ${r:-no result}"
  case $r in *": 0 of 10"* | *": 0 of 5"*) ;; *) touch /w/bad; [ -n "$r" ] || { grep -m 1 "model name" /proc/cpuinfo; grep -aiE "fail|errno|error|panic|signal|segfault|READY" /w/out$n | head -12; } ;; esac
}
# Three at a time: when the computer is busy, they often crash while they start.
for mode in save undo delete back; do for wait in 0 2 7; do one $mode $wait & done; wait; done
[ ! -e /w/bad ]'
