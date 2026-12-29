"""python -m saber: waits with everything imported. a line {"part", "folder", "quick"} builds parts/<part>.py in a fork and
leaves the files of a version in the folder, with built.json if it went well. a line comes back when it's over.
what the small layer can't build goes on to a second one of these, on build123d, which starts when it is first needed"""
import json
import os
import runpy
import shutil
import signal
import subprocess
import sys
from pathlib import Path

from . import ON_BUILD123D, _say, dims, params, shown
from .geometry import matrix, measure, meshed, numbers, topology, write_glb
from .kernel import Mistake, write_stl
from .pictures import closed, sheet, thumb
from .space import Unsupported

BED = 240
AGAIN = 3  # what a fork ends with when build123d has to do it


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
    warnings = []
    solid = closed(mesh)
    if not solid:
        warnings.append('the surface is not closed')
    if max(box.size) > BED:
        warnings.append('too big for the printer')

    version = {
        'part': part, 'title': shown['title'], 'size': numbers(box.size, 2), 'params': list(params.values()),
        'dims': [measure(label, what, box) for label, what in dims],
    }
    if place:
        version['place'] = matrix(place)

    write_glb(folder / 'mesh.glb', mesh)
    write_stl(folder / 'part.stl', mesh.vertices, mesh.faces)
    (folder / 'topo.json').write_text(json.dumps(topology(shape, face_of)))
    shutil.copy(source, folder / 'part.py')
    thumb(mesh, face_of, solid).save(folder / 'thumb.png', compress_level=3)
    if not quick:
        sheet(mesh, face_of, solid).save(folder / 'sheet.png', compress_level=3)
    built = {'version': version, 'bodies': len(shape.solids()), 'volume': round(shape.volume), 'warnings': warnings}
    (folder / 'built.json').write_text(json.dumps(built))


def work():
    second = None
    for line in sys.stdin:
        if os.fork():
            if os.waitstatus_to_exitcode(os.wait()[1]) == AGAIN:
                second = second or subprocess.Popen([sys.executable, '-m', 'saber'], env=os.environ | {'SABER_BUILD123D': '1'},
                                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                second.stdin.write(line)
                second.stdin.flush()
                second.stdout.readline()
            print(flush=True)
            continue
        signal.alarm(120)
        job = json.loads(line)
        folder = Path(job['folder'])
        log = os.open(folder / 'log', os.O_CREAT | os.O_WRONLY | os.O_APPEND)
        os.dup2(log, 1)
        os.dup2(log, 2)
        try:
            build(job['part'], folder, job['quick'])
            if not ON_BUILD123D and Unsupported.last:
                raise Unsupported.last
        except (Exception, Unsupported) as problem:
            if ON_BUILD123D or isinstance(problem, Mistake):
                raise
            (folder / 'built.json').unlink(missing_ok=True)
            _say(type(problem), problem)
            os._exit(AGAIN)
        os._exit(0)  # tidying up would take python 0.3 s
