#!/bin/sh
# web/build.sh: makes web/engine.wasm from engine/
cd "$(dirname "$0")/../engine"
blood build --emit cdylib --target wasm32-unknown -o ../web/engine.wasm
