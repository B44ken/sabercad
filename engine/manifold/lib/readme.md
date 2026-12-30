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

Another system gets a folder of its own beside `macos-arm64`, and `package.blood` says which one is used. Linux is not built yet.

Both are under the Apache License 2.0, see `license-manifold.txt` and `license-tbb.txt`.
