#!/bin/bash
# engine/manifold/get.sh: fetches the static libraries of manifold for this computer from our latest release, into lib/native.
# with wasm32 behind it: those for the browser, into lib/wasm32
set -euo pipefail
name=${1:-native}
case $name-$(uname -sm) in
    wasm32-*) file=manifold-wasm32 ;;
    *Darwin\ arm64) file=manifold-macos-arm64 ;;
    *Linux\ x86_64) file=manifold-linux-x86_64 ;;
    *Linux\ aarch64) file=manifold-linux-arm64 ;;
    *MINGW*\ x86_64) file=manifold-windows-x86_64 ;;
    *) echo "there are none for $(uname -sm), engine/manifold/build.sh makes them"; exit 1 ;;
esac
cd "$(dirname "$0")/lib"
trap 'rm -f "$file.tar.gz" "$file.tar.gz.sha256"' EXIT
from=https://github.com/B44ken/sabercad/releases/latest/download
curl -fsSL --remote-name-all "$from/$file.tar.gz" "$from/$file.tar.gz.sha256"
if command -v sha256sum > /dev/null; then sha256sum -c "$file.tar.gz.sha256"; else shasum -a 256 -c "$file.tar.gz.sha256"; fi
mkdir -p "$name"
tar xzf "$file.tar.gz" -C "$name"
