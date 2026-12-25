# Runs as root in a container, with 40 MB at /s and bclones at /b: owners, and a full disk.
export HOME=/tmp; cd /s || exit 1; bad=0
fail() { echo "FAILED: $1"; bad=1; }
same() { [ "$(stat -c %i "$1")" = "$(stat -c %i "$2")" ]; }
K=node_modules/k; mkdir -p a/$K b/$K c/$K d/$K
for p in a b; do echo same > $p/$K/x; chown 1000:984 $p/$K/x; chmod 6755 $p/$K/x; done
# These two pairs of numbers must not count as the same owner.
echo other > c/$K/y; chown 0:1048576 c/$K/y; echo other > d/$K/y; chown 1:0 d/$K/y
/b save --apply . > /dev/null; same a/$K/x b/$K/x || fail "not shared"; same c/$K/y d/$K/y && fail "shared between owners"
/b undo > /dev/null || fail "undo"; same a/$K/x b/$K/x && fail "still shared"
[ "$(stat -c '%u:%g %a' a/$K/x b/$K/x | sort -u)" = "1000:984 6755" ] || fail "owner or permissions: $(stat -c '%u:%g %a' a/$K/x b/$K/x | xargs)"
rm -r a b c d; mkdir -p a/$K b/$K
for i in 1 2 3 4 5 6; do head -c 2M /dev/urandom > a/$K/$i; cp a/$K/$i b/$K/$i; done
sum() { cat a/$K/* b/$K/* | sha256sum; }; before=$(sum)
export XDG_STATE_HOME=/s/state; mkdir -p state/bclones; : > state/bclones/lock; cat /dev/zero > fill 2> /dev/null
/b save --apply . > /dev/null 2> /tmp/e; [ $? = 2 ] && grep -q "disk is full" /tmp/e || fail "save on a full disk: $(cat /tmp/e)"
XDG_STATE_HOME=/tmp/state /b save --apply . > /dev/null || fail "save on a full disk with its log elsewhere"; [ "$(sum)" = "$before" ] || fail "contents"
XDG_STATE_HOME=/tmp/state /b undo > /dev/null || fail "undo"
rm fill; /b save --apply . > /dev/null || fail "save"; cat /dev/zero > fill 2> /dev/null; rm -f gap; truncate -s -3M fill
out=$(/b undo --json 2> /dev/null); code=$?; left=$(find a -type f -links 2 | wc -l)
[ $code = 1 ] && [ "$left" -gt 0 ] && echo "$out" | grep -q "\"still_shared\":$left," || fail "undo on a full disk: exit $code, $out, really $left"
[ "$(sum)" = "$before" ] && [ -z "$(find . -name '.bclones*')" ] || fail "contents, or temporary files"
rm fill; /b undo > /dev/null || fail "undo with room again"; [ "$(find a -type f -links 2 | wc -l)" = 0 ] && [ "$(sum)" = "$before" ] || fail "not all back"
rm -rf a b state; export XDG_STATE_HOME=/tmp/state2
# Delete: owners, and a full disk on the way back.
mkdir -p keep/s; for i in 1 2 3 4 5 6; do head -c 2M /dev/urandom > keep/s/$i; done; chown 1000:984 keep/s/1; chmod 6755 keep/s/1; chown 1000 keep/s; cp -a keep copy
all() { (cd "$1" && find . -printf '%p %U:%G %m %T@ %s\n' | sort && cat s/*) | sha256sum; }; before=$(all copy)
/b delete --apply copy --keep keep > /dev/null || fail "delete"; [ -e copy ] && fail "not deleted"; cat /dev/zero > fill 2> /dev/null; rm -f gap; truncate -s -5M fill
/b undo > /tmp/o 2> /dev/null; [ $? = 1 ] && grep -q "disk is full" /tmp/o || fail "undo of a delete on a full disk: $(cat /tmp/o)"
[ -z "$(find . -name '.bclones*')" ] || fail "temporary files"; rm fill; /b undo > /dev/null || fail "undo of a delete with room again"; [ "$(all copy)" = "$before" ] || fail "undo of a delete isn't as before"
chown 1:1 copy/s/2; /b delete --apply copy --keep keep > /dev/null && [ ! -e copy ] && /b undo > /dev/null && [ "$(stat -c %u:%g copy/s/2)" = 1:1 ] || fail "a file of another owner, as root"
# Somebody who isn't root can delete a file of root's from a folder, but not make it again.
rm -rf keep copy fill; mkdir -p keep copy u/s; echo root > keep/f; cp keep/f copy/f; ln -s f keep/l; cp -a keep/l copy/l; mkdir keep/d copy/d; chown 1234:1234 . copy u u/s
for what in f l d; do
  out=$(setpriv --reuid 1234 --regid 1234 --clear-groups env HOME=/s/u XDG_STATE_HOME=/s/u/s /b delete --apply --json copy --keep keep); echo "$out" | grep -q "other owner" && [ -L copy/$what -o -e copy/$what ] || fail "root's $what: $out"
  rm -rf copy/$what keep/$what
done
# Folders right below the root, on an overlay.
mkdir /copy_root /keep_root; echo root > /keep_root/f; cp /keep_root/f /copy_root/f
/b delete --apply /copy_root --keep /keep_root > /tmp/o; [ ! -e /copy_root ] && grep -q "overlay file system" /tmp/o || fail "a folder below the root: $(cat /tmp/o)"
/b undo > /dev/null && [ "$(cat /copy_root/f)" = root ] || fail "undo below the root"
[ $bad = 0 ] && echo "all checks passed"; exit $bad
