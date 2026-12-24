#!/bin/sh
# Makes dist/bclones-VERSION-linux-x86_64.tar.gz and its checksum. Builds ./bclones anew from a
# clean copy, twice, so that the package is what the source makes.
set -e
cd "$(dirname "$0")"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
for i in 1 2; do
  mkdir "$t/$i"; cp -r src tools package.blood package.lock build.sh dev.sh "$t/$i/"
  "$t/$i/dev.sh" ./build.sh > "$t/log" 2>&1 || { cat "$t/log"; exit 1; }
done
cmp "$t/1/bclones" "$t/2/bclones"
cp "$t/1/bclones" bclones
v=$(./bclones --version | cut -d' ' -f2)
n=bclones-$v-linux-x86_64
rm -rf "dist/$n"; mkdir -p "dist/$n"
cp -r bclones README.md LICENSE THIRD-PARTY.md docs skills "dist/$n/"
tar czf "dist/$n.tar.gz" --owner=0 --group=0 -C dist "$n"
rm -r "dist/$n"
cd dist && sha256sum "$n.tar.gz" > "$n.tar.gz.sha256"
ls -la "$n".*
