# sabercad

sabercad is a Python library for algebraic 3D modelling.

```py
cylinder = Disc(r=4) * Line(z=8)
```

## install & use
you might not have [blood](https://blood-lang.org).

```bash
cd engine
blood build --emit cdylib -o ../saber/core/libsaber.dylib
cd ..
pip install -e .
```