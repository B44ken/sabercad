#!/bin/sh
# engine/build.sh: builds the engine and puts it where Python looks for it. with "web" it makes web/engine.wasm
set -e
cd "$(dirname "$0")"
if [ "$1" = web ]; then
  RUSTFLAGS="-C link-arg=-zstack-size=8388608 -C target-feature=+simd128" cargo build --release --target wasm32-unknown-unknown
  cp target/wasm32-unknown-unknown/release/saber.wasm ../web/engine.wasm
else
  cargo build --release
  case $(uname) in Darwin) end=dylib ;; *) end=so ;; esac
  cp target/release/libsaber.$end ../saber/core/
fi
