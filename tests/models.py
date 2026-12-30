"""example/ and parts/, twenty scripts by Sonnet that had only the spec to go by. each has to give closed bodies, as many as
expected, that don't go through themselves"""
import contextlib, io, os, runpy, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SEVERAL = dict(electronics_box=2, plant_pot=2, hinge=3, screw_jar=2, snap_box=2)


def check(script):
    from crossing import crossings
    from saber.output import shown
    from saber.core.shape import mesh
    os.chdir(tempfile.mkdtemp())
    start = time.perf_counter()
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(said):
            runpy.run_path(str(script), run_name='__main__')
    except Exception as error:
        return script.stem, 0, f'{type(error).__name__}: {error}'
    took = time.perf_counter() - start
    solids = [part.solid for part in shown['parts']]
    wrong = said.getvalue().split('\n')[:-1]
    bodies = sum(len(solid.decompose()) for solid in solids)
    if bodies != SEVERAL.get(script.stem, 1):
        wrong.append(f'{bodies} bodies')
    for solid in solids:
        points, triangles = mesh(solid)
        a, b = np.stack([triangles, np.roll(triangles, -1, 1)], 2).reshape(-1, 2).T
        if (np.sort(a * len(points) + b) != np.sort(b * len(points) + a)).any() or solid.volume() <= 0:
            wrong.append('not closed')
        places = crossings(points, triangles)
        if len(places):
            wrong.append(f'goes through itself in {len(places)} places, one is {places[0].round(2).tolist()}')
        if script.parent.name == 'parts' and abs(points[:, 2].min()) > 1e-6:
            wrong.append(f'lowest point at z = {points[:, 2].min():.4g}')
    return script.stem, took, ', '.join(wrong)


def run():
    scripts = [*sorted((HERE.parent / 'example').glob('*.py')), *sorted((HERE / 'parts').glob('*.py'))]
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(check, scripts))
    for name, took, wrong in results:
        if wrong:
            print(f'  {name}: {wrong}')
    bad = sum(bool(wrong) for *_, wrong in results)
    slow = max(results, key=lambda result: result[1])
    print(f'models: {len(results)}, {bad} bad, the slowest is {slow[0]} with {slow[1]:.2f} s')
    return bad
