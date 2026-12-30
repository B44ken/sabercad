#!/bin/sh
# web/build.sh: makes web/engine.wasm from engine/. it takes blood and emcc, and once engine/manifold/get.sh wasm32
cd "$(dirname "$0")/../engine"
BLOOD_WASM_LD=$PWD/../web/link.sh blood build --emit cdylib --target wasm32-unknown -o ../web/engine.wasm
