#!/bin/bash
# engine/manifold/build.sh: makes the static libraries of manifold and TBB for this computer, in lib/native.
# with wasm32 behind it: manifold for the browser, in lib/wasm32. it takes cmake and a C++ compiler, or emcc
set -euo pipefail
name=${1:-native}
out=$(cd "$(dirname "$0")" && pwd)/lib/$name
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"

fetch() {  # name, address, sha256
    curl -fsSL -o "$1.tar.gz" "$2"
    echo "$3  $1.tar.gz" > "$1.sum"
    if command -v sha256sum > /dev/null; then sha256sum -c "$1.sum"; else shasum -a 256 -c "$1.sum"; fi
    mkdir "$1"
    tar xzf "$1.tar.gz" -C "$1" --strip-components 1
}
fetch manifold https://github.com/elalish/manifold/releases/download/v4.0.0/manifold-4.0.0.tar.gz \
    97d9086a644211ae4baca6e4e4fd48ad4aea0450c8e704f058a98b6350457da2

options=(-S manifold -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DMANIFOLD_CBIND=ON -DMANIFOLD_TEST=OFF)
if [ "$name" = wasm32 ]; then
    # our bindings pass every number and every pointer in a list with 64 bits, and in wasm C has only 32 for them
    sed -i.old 's/size_t/uint64_t/g; s/const ManifoldSimplePolygon\* const\* ps/const uint64_t* ps/
        s/reinterpret_cast<const SimplePolygon\* const\*>(ps)/ps/
        s/\*polys\[i\]/*reinterpret_cast<const SimplePolygon*>(static_cast<uintptr_t>(polys[i]))/' \
        manifold/bindings/c/*.cpp manifold/bindings/c/include/manifold/*.h
    emcmake cmake "${options[@]}" -DMANIFOLD_JSBIND=OFF -DMANIFOLD_PAR=OFF -DMANIFOLD_DOWNLOADS=OFF \
        -DCMAKE_CXX_FLAGS="-msimd128 -fno-exceptions"
else
    fetch tbb https://github.com/oneapi-src/oneTBB/archive/refs/tags/v2022.3.0.tar.gz \
        01598a46c1162c27253a0de0236f520fd8ee8166e9ebb84a4243574f88e6e50a
    export MACOSX_DEPLOYMENT_TARGET=11.0
    cmake "${options[@]}" -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_CXX_VISIBILITY_PRESET=hidden \
        -DMANIFOLD_PAR=ON -DMANIFOLD_USE_BUILTIN_TBB=ON -DFETCHCONTENT_SOURCE_DIR_TBB="$PWD/tbb"
fi
cmake --build build --config Release --parallel 4

mkdir -p "$out"
find build \( -name 'libmanifold*.a' -o -name 'libtbb.a' -o -name 'manifold*.lib' -o -name 'tbb*.lib' \) -exec cp {} "$out" \;
if [ "$name" = native ] && ls "$out"/*.a > /dev/null 2>&1; then strip -S -x "$out"/*.a; fi
ls -l "$out"
