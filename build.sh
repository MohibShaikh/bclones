#!/bin/sh
# Needs Blood 0.0.22, clang and lld. Makes ./bclones.
set -e
cd "$(dirname "$0")"
blood pkg fetch
BLOOD_CC="$PWD/tools/cc.sh" blood build bclones.main -o bclones
