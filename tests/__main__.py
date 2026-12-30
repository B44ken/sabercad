"""python3 tests [--accept] [NAME ...]: runs tests/*/NAME.py and example/NAME.py and compares what comes out.

NAME.stl beside it, or in tests/example: the STL it has to write. Closed, as many bodies and tunnels, not through itself, and nowhere further
than 0.04 mm from the one here, both ways, without new lips. The very same triangles need no look.  NAME.txt beside it: what it has to print, and the error it ends with.
--accept: what comes out now is right, and it says how far each new STL is from the old one. Another engine than the one here: PYTHONPATH=its/folder python3 tests"""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from crossing import crossings
from surface import OFF, compare, distance, lips, new, read, same, shape_of

HERE = Path(__file__).resolve().parent
LIMIT = int(os.environ.get('LIMIT', 15))  # seconds for one program


def reference_of(script):
    return HERE / script.parent.name / f'{script.stem}.stl'


def check(script, accept):
    """what is wrong with it, or nothing"""
    paths = [os.environ.get('PYTHONPATH'), str(HERE.parent)]
    env = os.environ | {'PYTHONPATH': os.pathsep.join(filter(None, paths))}
    with tempfile.TemporaryDirectory() as folder:
        try:
            run = subprocess.run([sys.executable, '-B', str(script)], cwd=folder, env=env, capture_output=True, text=True,
                                 timeout=LIMIT)
        except subprocess.TimeoutExpired:
            return f'still runs after {LIMIT} s'
        said, out = script.with_suffix('.txt'), next(Path(folder).glob('*.stl'), None)
        if script.parent.name == 'errors':  # it has to print what is in the .txt
            got = run.stdout + (run.stderr.strip().splitlines()[-1] + '\n' if run.returncode else '')
            if accept:
                said.write_text(got)
            if not said.exists():
                return f'there is no {said.name} to compare with, --accept makes one'
            want = said.read_text()
            lines = [f'  line {i + 1}: {a!r} instead of {b!r}'
                     for i, (a, b) in enumerate(zip(got.split('\n'), want.split('\n'))) if a != b]
            return '' if got == want else '\n'.join(['prints something else', *lines[:5]])
        if run.returncode or not out:
            return (run.stderr.strip().splitlines() or ['wrote no STL'])[-1]
        reference = reference_of(script)
        if reference.exists() and same(out, reference):
            return ''  # it was looked at when it was accepted
        points, triangles = read(out)
        want = read(reference) if not accept and reference.exists() else None
        wrong = []
        closed, bodies, tunnels, volume = shape_of(points, triangles)
        if not closed or volume <= 0:
            wrong.append('not closed' if not closed else 'inside out')
        places = crossings(points, triangles, new=None if want is None else new((points, triangles), want))
        if len(places):
            wrong.append(f'goes through itself in {len(places)} places, one is {places[0].round(2).tolist()}')
        if accept:
            if reference.exists():
                offs = []
                found = compare((points, triangles), read(reference), offs)
                name = f'{script.parent.name}/{script.stem}'
                print(f'{name}: {max(offs, default=0):.3f} mm from the old one', *found, sep=', ')
            shutil.copy(out, reference)
        elif want is None:
            wrong.append('there is no STL to compare with, --accept makes one')
        else:
            wrong += compare((points, triangles), want)
            (start, end), old = lips(points, triangles), lips(*want)
            extra = [m for m in (start + end) / 2 if not (distance(m, old[0], old[1], old[1]) < OFF).any()]
            if extra:
                wrong.append(f'{len(extra)} lips or slits that were not there, one is at {extra[0].round(2).tolist()}')
        return ', '.join(wrong)


def main():
    accept = '--accept' in sys.argv
    names = [a for a in sys.argv[1:] if a != '--accept']
    scripts = [s for s in sorted([*HERE.glob('*/*.py'), *HERE.parent.glob('example/*.py')]) if not names or s.stem in names or f'{s.parent.name}/{s.stem}' in names]
    if not scripts or accept and not names:
        sys.exit('no such test' if not scripts else 'say which: --accept NAME')
    scripts.sort(key=lambda s: -reference_of(s).stat().st_size if reference_of(s).exists() else 0)  # big first
    with ThreadPoolExecutor(min(3, os.cpu_count())) as pool:
        results = list(pool.map(lambda s: check(s, accept), scripts))
    for script, wrong in zip(scripts, results):
        if wrong:
            print(f'{script.parent.name}/{script.stem}: {wrong}')
    print(f'{len(scripts)} programs, {sum(map(bool, results))} bad')
    sys.exit(any(results))


main()
