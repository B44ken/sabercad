#!/bin/sh
# web/build.sh: makes web/engine.wasm from engine/
cd "$(dirname "$0")/../engine"
blood build --emit cdylib --target wasm32-unknown --wasm-stack-size 8388608 -o ../web/engine.wasm
