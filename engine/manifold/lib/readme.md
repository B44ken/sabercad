Here lie Manifold 4.0.0 with its C functions and TBB 2022.3.0, as static libraries: `native` for this computer, `wasm32` for the
browser, without threads and so without TBB. They aren't in git.

```bash
engine/manifold/get.sh           # fetches them from our latest release
engine/manifold/build.sh         # or makes them, with cmake and a C++ compiler
```

Both take `wasm32` for the ones for the browser. `build.sh` is the whole recipe, and the releases are made with it.

Both are under the Apache License 2.0, see `license-manifold.txt` and `license-tbb.txt`.
