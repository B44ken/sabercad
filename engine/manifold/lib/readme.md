Manifold 4.0.0 with its C functions and TBB 2022.3.0, as static libraries, built for macOS 11 or later on Apple silicon.

From [manifold-4.0.0.tar.gz](https://github.com/elalish/manifold/releases/download/v4.0.0/manifold-4.0.0.tar.gz),
sha256 `97d9086a644211ae4baca6e4e4fd48ad4aea0450c8e704f058a98b6350457da2`, and
[oneTBB v2022.3.0](https://github.com/oneapi-src/oneTBB/archive/refs/tags/v2022.3.0.tar.gz),
sha256 `01598a46c1162c27253a0de0236f520fd8ee8166e9ebb84a4243574f88e6e50a`, both unchanged:

```bash
MACOSX_DEPLOYMENT_TARGET=11.0 cmake -S manifold -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_CXX_VISIBILITY_PRESET=hidden -DMANIFOLD_CBIND=ON -DMANIFOLD_TEST=OFF \
    -DMANIFOLD_PAR=ON -DMANIFOLD_USE_BUILTIN_TBB=ON -DFETCHCONTENT_SOURCE_DIR_TBB="$PWD/tbb"
cmake --build build -j 8
strip -S -x libmanifold.a libmanifoldc.a libtbb.a
```

## For the browser

`wasm32` is the same manifold for `web/engine.wasm`, built with Emscripten 5.0.5, without threads and so without TBB. Our bindings
pass every number and every pointer in a list with 64 bits, and in wasm C has only 32 for them, so its C functions are changed to take 64:

```bash
sed -i '' 's/size_t/uint64_t/g; s/const ManifoldSimplePolygon\* const\* ps/const uint64_t* ps/
    s/reinterpret_cast<const SimplePolygon\* const\*>(ps)/ps/
    s/\*polys\[i\]/*reinterpret_cast<const SimplePolygon*>(static_cast<uintptr_t>(polys[i]))/' \
    manifold/bindings/c/*.cpp manifold/bindings/c/include/manifold/*.h
emcmake cmake -S manifold -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DMANIFOLD_CBIND=ON -DMANIFOLD_JSBIND=OFF \
    -DMANIFOLD_TEST=OFF -DMANIFOLD_PAR=OFF -DMANIFOLD_DOWNLOADS=OFF -DCMAKE_CXX_FLAGS="-msimd128 -fno-exceptions"
cmake --build build -j 8
```

`web/build.sh` makes the engine with it.

Another system gets a folder of its own beside `macos-arm64`, and `package.blood` says which one is used. Linux is not built yet.

Both are under the Apache License 2.0, see `license-manifold.txt` and `license-tbb.txt`.
