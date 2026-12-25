#!/bin/sh
# Runs a command in the Blood container, as you, with a persistent cache. Builds the container first,
# and again when its Dockerfile changes. With ARM64=1 it is the one that also builds for ARM and has an
# emulator. With FRESH=1 the cache starts empty and is thrown away. "--image" prints the image's name.
set -e
d=$(cd "$(dirname "$0")" && pwd)
hash() { cat "$@" | sha256sum | cut -c1-12; }
have() { docker image inspect "$1" > /dev/null 2>&1; }
v=$(hash "$d/.docker/Dockerfile"); i=bclones-dev:$v
have $i || docker build -t $i "$d/.docker" >&2
if [ -n "$ARM64" ]; then
  a=bclones-arm64:$(hash "$d/.docker/Dockerfile" "$d/.docker/arm64.Dockerfile")
  have $a || docker build -t $a --build-arg BASE=$i -f "$d/.docker/arm64.Dockerfile" "$d/.docker" >&2
  i=$a
fi
if [ "$1" = --image ]; then echo $i; exit; fi
home=bclones-home-$v:/opt/home; [ -z "$FRESH" ] || home=/opt/home
exec docker run --rm -u "$(id -u):$(id -g)" -v "$d:$d" -w "$d" -v $home $i "$@"
