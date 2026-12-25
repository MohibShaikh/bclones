# Builds for ARM, and runs the result in an emulator.
FROM bclones-dev
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends gcc-aarch64-linux-gnu libc6-dev-arm64-cross qemu-user python3 > /dev/null
