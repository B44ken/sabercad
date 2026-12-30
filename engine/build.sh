#!/bin/sh
# builds the engine: one library, saber/core/libsaber, that Python loads. sh engine/build.sh
# needs blood (the compiler, looked for in PATH and in ~/.blood/bin), and the first time also cmake, a C++ compiler and the internet: it then fetches manifold
# 3.5.2 and what that needs, checks them, builds them as static libraries in manifold/lib (half a minute) and throws the sources away
set -e
cd "$(dirname "$0")"
PATH="$PATH:$HOME/.blood/bin"
need() { command -v "$1" > /dev/null || { echo "build.sh: $1 is missing. $2" >&2; exit 1; }; }
need blood "It is the compiler of the engine"

fetch() {  # folder, checksum, address
    curl -fsSL -o "third/$1.tar.gz" "$3"
    sum=$( (sha256sum "third/$1.tar.gz" 2> /dev/null || shasum -a 256 "third/$1.tar.gz") | cut -d ' ' -f 1)
    [ "$sum" = "$2" ] || { echo "build.sh: $3 is not the file it was: $sum" >&2; exit 1; }
    mkdir "third/$1"
    tar xzf "third/$1.tar.gz" -C "third/$1" --strip-components 1
}

if [ ! -f manifold/lib/libmanifold.a ]; then
    need cmake "pip install cmake is enough"
    need curl "It fetches manifold"
    rm -rf third
    mkdir -p third manifold/lib
    fetch manifold ce5f4d87877daca99a910d0af73c028f2a36b9288dd2bf3cd1cecf8faff9f7c8 \
        https://github.com/elalish/manifold/releases/download/v3.5.2/manifold-3.5.2.tar.gz
    fetch tbb 01598a46c1162c27253a0de0236f520fd8ee8166e9ebb84a4243574f88e6e50a \
        https://github.com/oneapi-src/oneTBB/archive/refs/tags/v2022.3.0.tar.gz
    fetch clipper2 73f5783e0c88299976334f48e3e356c756b96212c652ecc8bceec3bd99455bcb \
        https://github.com/AngusJohnson/Clipper2/archive/46f639177fe418f9689e8ddb74f08a870c71f5b4.tar.gz
    export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-11.0}"
    cmake -S third/manifold -B third/build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DCMAKE_CXX_VISIBILITY_PRESET=hidden -DMANIFOLD_CBIND=ON -DMANIFOLD_PYBIND=OFF -DMANIFOLD_TEST=OFF -DMANIFOLD_PAR=ON \
        -DMANIFOLD_DOWNLOADS=ON -DMANIFOLD_USE_BUILTIN_TBB=ON -DMANIFOLD_USE_BUILTIN_CLIPPER2=ON \
        -DFETCHCONTENT_SOURCE_DIR_TBB="$PWD/third/tbb" -DFETCHCONTENT_SOURCE_DIR_CLIPPER2="$PWD/third/clipper2" > third/log 2>&1 &&
        cmake --build third/build -j 8 >> third/log 2>&1 || { tail -30 third/log >&2; exit 1; }
    for name in manifoldc tbb Clipper2 manifold; do find third/build -name "lib$name.a" -exec cp {} manifold/lib/ \; ; done
    rm -rf third
fi

case "$(uname)" in Darwin) end=dylib ;; *) end=so ;; esac
blood build . --emit cdylib -o "../saber/core/libsaber.$end" "$@"
