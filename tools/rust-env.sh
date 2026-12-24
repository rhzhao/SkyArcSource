#!/bin/sh
if [ "$(uname -s)" = Darwin ]; then
    export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-13.0}"
fi
# Sourced from the project root. A normal Rust installation is preferred.
if ! command -v cargo >/dev/null 2>&1 && [ -r .local/rust-home ]; then
    home=$(cat .local/rust-home)
    if [ -x "$home/cargo/bin/cargo" ]; then
        export CARGO_HOME="$home/cargo" RUSTUP_HOME="$home/rustup"
        export PATH="$CARGO_HOME/bin:$PATH"
        export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$home/target}"
    fi
fi
if ! command -v cargo >/dev/null 2>&1; then
    echo '需要 Rust 和 Clang 才能重新编译。Apple 芯片 Mac 可直接使用 ./run.sh 和随附的可执行文件。' >&2
    exit 1
fi
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$PWD/target}"
