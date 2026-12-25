#!/bin/sh
# Runs a command in the Blood container, as you, with a persistent cache. Builds the container first.
# With ARM64=1 it is the one that also builds for ARM and has an emulator.
d=$(cd "$(dirname "$0")" && pwd)
have() { docker image inspect "$1" > /dev/null 2>&1; }
have bclones-dev || docker build -t bclones-dev "$d/.docker"
i=bclones-dev
if [ -n "$ARM64" ]; then i=bclones-arm64; have $i || docker build -t $i -f "$d/.docker/arm64.Dockerfile" "$d/.docker"; fi
exec docker run --rm -u "$(id -u):$(id -g)" -v "$d:$d" -w "$d" -v bclones-home:/opt/home $i "$@"
