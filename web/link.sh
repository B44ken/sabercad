#!/bin/sh
# what blood calls instead of wasm-ld, see build.sh: emcc has the C and C++ libraries that manifold needs
set -e
here=$(dirname "$0")
llvm=$(em-config LLVM_ROOT)
for last in "$@"; do
    case $last in @*) objects=${last#@} ;; esac
    if [ "$before" = -o ]; then out=$last; fi
    before=$last
done
work=$(mktemp -d)
trap 'rm -r "$work"' EXIT

# blood brings small C functions of its own, malloc among them. weak ones give way to those of emcc, and there has to be one malloc
grep '\.o"*$' "$objects" | xargs "$llvm/llvm-link" -S -o "$work/all.ll"
sed -E '/@"?(blood|__blood|saber|qfn)/! s/^define hidden /define weak hidden /' "$work/all.ll" > "$work/engine.ll"
printf '#include <stdlib.h>\nvoid *const first[] = {malloc, calloc, realloc, free, posix_memalign};\n' > "$work/first.c"

emcc -O3 -msimd128 -Wno-override-module "$work/first.c" -Wl,--undefined=first -lc "$work/engine.ll" \
    "$here/../engine/manifold/lib/wasm32/libmanifoldc.a" "$here/../engine/manifold/lib/wasm32/libmanifold.a" \
    --no-entry -sSTANDALONE_WASM -sALLOW_MEMORY_GROWTH -sMAXIMUM_MEMORY=4GB -sSTACK_SIZE=8MB \
    -sEXPORTED_FUNCTIONS=_saber_open,_saber_make,_saber_ask,_saber_answer,_saber_drop,_malloc,_free -o "$work/engine.wasm"
mv "$work/engine.wasm" "$out"
