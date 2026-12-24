#!/bin/sh
# clang, without packed relocations: those need glibc 2.36, which leaves out Ubuntu 22.04.
# Blood asks for them itself, so the override comes last, and only when linking.
for a; do case $a in -c|-S|-E|-emit-llvm|--version|-dump*|-print*|-###) exec clang "$@";; esac; done
exec clang "$@" -Wno-unused-command-line-argument -Wl,-z,nopack-relative-relocs
