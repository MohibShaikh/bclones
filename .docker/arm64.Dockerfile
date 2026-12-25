# Builds for ARM, and runs the result in an emulator. dev.sh gives the name of the other image.
ARG BASE
FROM $BASE
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends gcc-aarch64-linux-gnu libc6-dev-arm64-cross qemu-user python3 > /dev/null
