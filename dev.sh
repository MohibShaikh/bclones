#!/bin/sh
# Runs a command in the Blood container, as you, with a persistent cache. Builds the container first.
d=$(cd "$(dirname "$0")" && pwd)
docker image inspect bclones-dev > /dev/null 2>&1 || docker build -t bclones-dev "$d/.docker"
exec docker run --rm -u "$(id -u):$(id -g)" -v "$d:$d" -w "$d" -v bclones-home:/opt/home bclones-dev "$@"
