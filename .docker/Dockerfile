FROM debian:trixie
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends clang lld curl ca-certificates git xz-utils zstd hyperfine jq strace procps >/dev/null
ENV HOME=/opt/home
RUN mkdir -p /opt/home && cd /tmp && curl -fsSLO https://github.com/anomalyco/blood/raw/v0.0.22/tools/install/install.sh && sh install.sh --version 0.0.22 && chmod -R a+rwX /opt/home
ENV PATH=/opt/home/.blood/bin:/usr/local/bin:/usr/bin:/bin
