"""python -m saber: waits with everything imported. a line {"part", "folder", "quick"} builds parts/<part>.py in a fork and
leaves the files of a version in the folder, with built.json if it went well. a line comes back when it's over"""
import json
import os
import runpy
import shutil
import signal
import sys
from pathlib import Path

from . import dims, params, shown
from .geometry import measure, meshed, numbers, topology
from .pictures import sheet, thumb

BED = 240


def build(part, folder, quick):
    source = Path('parts', f'{part}.py')
    sys.path.insert(0, 'parts')
    runpy.run_path(str(source))
    if not shown:
        raise ValueError('nothing was shown, end the file with show(part, "title")')

    shape, place = shown['shape'], shown['place']
    box = shape.bounding_box()
    if abs(box.min.Z) > 0.01:
        raise ValueError(f'the lowest point is at z = {box.min.Z:.2f}, it has to lie on z = 0')

    mesh, face_of = meshed(shape)
    closed = mesh.copy()
    closed.merge_vertices(merge_norm=True, digits_vertex=4)
    a, b, c = closed.faces.T
    closed.update_faces((a != b) & (b != c) & (c != a))  # at the pole of a ball two corners are one
    warnings = []
    if not closed.is_watertight:
        warnings.append('the surface is not closed')
    if max(box.size) > BED:
        warnings.append('too big for the printer')

    version = {
        'part': part, 'title': shown['title'], 'size': numbers(box.size, 2), 'params': list(params.values()),
        'dims': [measure(label, what, box) for label, what in dims],
    }
    if place:
        matrix = place.wrapped.Transformation()
        rows = [[matrix.Value(row, column) for column in range(1, 5)] for row in range(1, 4)] + [[0, 0, 0, 1]]
        version['place'] = [row[column] for column in range(4) for row in rows]

    mesh.export(folder / 'mesh.glb', include_normals=True)
    mesh.export(folder / 'part.stl')
    (folder / 'topo.json').write_text(json.dumps(topology(shape, face_of)))
    shutil.copy(source, folder / 'part.py')
    thumb(mesh, face_of).save(folder / 'thumb.png')
    if not quick:
        sheet(mesh, face_of).save(folder / 'sheet.png')
    built = {'version': version, 'bodies': len(shape.solids()), 'volume': round(shape.volume), 'warnings': warnings}
    (folder / 'built.json').write_text(json.dumps(built))


for line in sys.stdin:
    if os.fork():
        os.wait()
        print(flush=True)
        continue
    signal.alarm(120)
    job = json.loads(line)
    folder = Path(job['folder'])
    log = os.open(folder / 'log', os.O_CREAT | os.O_WRONLY | os.O_APPEND)
    os.dup2(log, 1)
    os.dup2(log, 2)
    build(job['part'], folder, job['quick'])
    os._exit(0)  # tidying up would take python 0.3 s
