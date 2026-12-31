#!/bin/sh
# Needs Blood 0.0.22, clang and lld, or on a Mac the Xcode Command Line Tools. Makes ./bclones for this computer, or with "arm64" as the
# first argument ./bclones-arm64 for Linux on ARM, which also needs its C library and gcc.
set -e
cd "$(dirname "$0")"
blood pkg fetch
[ "$(uname)" = Darwin ] || export BLOOD_CC="$PWD/tools/cc.sh"
case ${1:-} in
  "") blood build bclones.main -o bclones;;
  # Any 64-bit ARM processor, so also a Raspberry Pi 4.
  arm64) BLOOD_CPU=generic blood build bclones.main --target linux-arm64 -o bclones-arm64;;
  *) echo "usage: ./build.sh [arm64]"; exit 2;;
esac
