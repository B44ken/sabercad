"""python3 tests/mistakes.py: shows that the comparison finds mistakes"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from surface import compare, read, records, same

HERE = Path(__file__).resolve().parent
PLATE = 'Square(20) * Line(z=4)'
CUP = 'Disc(10) * Line(z=12) - Disc({}) * Line(z=12) * (0, 0, 2)'
TWO = PLATE + ' + Cube(5) * (20, 0, {})'
CASES = [
    ('nothing changed', PLATE, PLATE),
    ('a hole of 1 mm is missing', PLATE + ' - Disc(d=1) * Line(z=9) * (3, 4, -2)', PLATE),
    ('a part is moved by 0.1', TWO.format(0), TWO.format(.1)),
    ('a wall is 0.1 thinner', CUP.format(8), CUP.format(8.1)),
    ('an inner cavity is left out', 'Cube(10) - Cube(4)', 'Cube(10)'),
]


def with_a_line(mesh):
    """the same surface, but one edge is halved on one side only, so a triangle that is only a line closes the gap"""
    points, triangles = mesh
    a, b, c = triangles[0]
    m = len(points)
    points = np.vstack([points, (points[a] + points[b]) / 2])
    return points, np.vstack([triangles[1:], (a, m, c), (m, b, c), (a, b, m)])


def mesh(shape, folder):
    code = f'from saber import *\nexport({shape}, file="a.stl")'
    env = os.environ | {'PYTHONPATH': os.environ.get('PYTHONPATH') or str(HERE.parent)}
    subprocess.run([sys.executable, '-B', '-c', code], cwd=folder, env=env, check=True, capture_output=True)
    return read(Path(folder, 'a.stl'))


bad = 0
with tempfile.TemporaryDirectory() as folder:
    for what, right, wrong in CASES:
        found = compare(mesh(wrong, folder), mesh(right, folder))
        bad += bool(found) == (what == 'nothing changed')
        print(f'{what}: {", ".join(found) or "no difference"}')
    # such a triangle has no inside, and once every point counted as lying on it
    sharp, round_ = (with_a_line(mesh(shape, folder)) for shape in ('Cube(10)', 'soften(Cube(10), 1)'))
    found = compare(sharp, round_)
    bad += not (any('missing' in f for f in found) and any('should not' in f for f in found))
    print(f'an edge is sharp instead of round, beside a triangle that is only a line: {", ".join(found) or "no difference"}')
    # the same triangles in another order are the same file, one corner moved is not
    one = Path(folder, 'a.stl').read_bytes()
    data = records(Path(folder, 'a.stl'))[::-1].copy()
    data['c'] = data['c'][:, [1, 2, 0]]
    Path(folder, 'b.stl').write_bytes(one[:84] + data.tobytes())
    data['c'][0, 0] += .1
    Path(folder, 'c.stl').write_bytes(one[:84] + data.tobytes())
    found = [same(Path(folder, 'a.stl'), Path(folder, name)) for name in ('b.stl', 'c.stl')]
    bad += found != [True, False]
    print(f'other order is the same, one moved corner is not: {found}')
sys.exit(bool(bad))
