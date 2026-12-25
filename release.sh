#!/bin/sh
# Makes dist/bclones-VERSION-linux-{x86_64,arm64}.tar.gz and their checksums. Builds anew from clean
# copies, twice, so that the packages are what the source makes. Leaves ./bclones and
# ./bclones-arm64 for the tests.
set -e
cd "$(dirname "$0")"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
for i in 1 2; do
  mkdir "$t/$i"; cp -r .docker src tools package.blood package.lock build.sh dev.sh "$t/$i/"
  for a in "" arm64; do ARM64=1 "$t/$i/dev.sh" ./build.sh $a > "$t/log" 2>&1 || { cat "$t/log"; exit 1; }; done
done
for b in bclones bclones-arm64; do cmp "$t/1/$b" "$t/2/$b"; cp "$t/1/$b" .; done
v=$(./bclones --version | cut -d' ' -f2)
pack() {
  n=bclones-$v-linux-$2
  rm -rf "dist/$n"; mkdir -p "dist/$n"
  cp -r README.md LICENSE THIRD-PARTY.md docs skills "dist/$n/"; cp "$1" "dist/$n/bclones"
  tar czf "dist/$n.tar.gz" --owner=0 --group=0 -C dist "$n"
  rm -r "dist/$n"
  (cd dist && sha256sum "$n.tar.gz" > "$n.tar.gz.sha256")
}
pack bclones x86_64
pack bclones-arm64 arm64
ls -la dist/bclones-"$v"-*
