#!/bin/sh
# Makes dist/bclones-VERSION-{linux-x86_64,linux-arm64,macos-arm64}.tar.gz and their checksums from the
# last commit. Builds twice from clean copies, once with an empty compiler cache, and compares. Leaves
# ./bclones and ./bclones-arm64: run the tests on those. The program for the Mac is the one that GitHub
# built from this commit, twice too, and tested. Needs an x86-64 computer with docker, and gh.
set -e
cd "$(dirname "$0")"
fail() { echo "release.sh: $1" >&2; exit 1; }
[ "$(uname -m)" = x86_64 ] || fail "needs an x86-64 computer"
[ -z "$(git status --porcelain)" ] || fail "commit or remove your changes first"
run=$(gh run list --workflow test --commit "$(git rev-parse HEAD)" --status success --limit 1 --json databaseId -q '.[].databaseId')
[ -n "$run" ] || fail "GitHub has no finished test run of this commit"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
gh run download "$run" -n program-mac -D "$t/mac"
for i in 1 2; do
  mkdir "$t/$i"; git archive HEAD | tar x -C "$t/$i"
  [ $i = 1 ] || export FRESH=1
  ARM64=1 "$t/$i/dev.sh" sh -c './build.sh && ./build.sh arm64' > "$t/log" 2>&1 || { cat "$t/log"; exit 1; }
done
for b in bclones bclones-arm64; do cmp "$t/1/$b" "$t/2/$b"; cp "$t/1/$b" .; done
# The processor is in bytes 18 and 19 of the program: 62 is x86-64, and 183 is ARM.
cpu() { od -An -tu2 -j18 -N2 "$1" | tr -d ' '; }
[ "$(cpu bclones)" = 62 ] && [ "$(cpu bclones-arm64)" = 183 ] || fail "a program is for the wrong processor"
[ "$(od -An -tx4 -N8 "$t/mac/bclones" | xargs)" = "feedfacf 0100000c" ] || fail "the program for the Mac isn't for Apple silicon"
v=$(sed -n 's/^pub const VERSION: str = "\(.*\)"$/\1/p' src/options.blood)
[ -n "$v" ] || fail "no version in src/options.blood"
[ "$(./bclones --version)" = "bclones $v" ] || fail "./bclones doesn't say that it is $v"
[ "$(ARM64=1 ./dev.sh qemu-aarch64 -L /usr/aarch64-linux-gnu ./bclones-arm64 --version)" = "bclones $v" ] || fail "./bclones-arm64 doesn't say that it is $v"
when=$(git log -1 --format=%ct)
pack() {
  n=bclones-$v-$2
  rm -rf "dist/$n"; mkdir -p "dist/$n"
  git archive HEAD README.md LICENSE THIRD-PARTY.md docs skills | tar x -C "dist/$n"; cp "$1" "dist/$n/bclones"
  # The same commit always makes the same package.
  tar cf - --sort=name --mtime="@$when" --owner=0 --group=0 --numeric-owner --mode=u=rwX,go=rX -C dist "$n" | gzip -n > "dist/$n.tar.gz"
  rm -r "dist/$n"
  (cd dist && sha256sum "$n.tar.gz" > "$n.tar.gz.sha256")
}
pack bclones linux-x86_64
pack bclones-arm64 linux-arm64
grep -aqF "$v" "$t/mac/bclones" || fail "the program for the Mac isn't $v"
pack "$t/mac/bclones" macos-arm64
ls -la dist/bclones-"$v"-*
