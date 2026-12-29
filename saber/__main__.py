"""python -m saber model.py ...: writes stl/model.stl for each. without files it is the worker in worker.py"""
import os
import runpy
import sys
import time
from pathlib import Path


def run(source, folder):
    """in a fork, so that models can't affect each other. what the small layer can't do carries on as `python model.py`"""
    library = str(Path(__file__).parents[1])
    os.environ |= {'SABER_EXPORT': str(folder), 'PYTHONPATH': os.pathsep.join([library, *filter(None, [os.environ.get('PYTHONPATH')])])}
    sys.argv, sys.orig_argv = [source], [sys.executable, source]
    sys.path[0] = str(Path(source).resolve().parent)
    runpy.run_path(source, run_name='__main__')
    sys.stdout.flush()
    os._exit(0)


def files(sources):
    folder = Path(os.environ.get('SABER_EXPORT') or 'stl')
    failed = False
    for source in sources:
        start = time.perf_counter()
        out = folder / f'{Path(source).stem}.stl'
        written = lambda: out.stat().st_mtime_ns if out.exists() else None
        before = written()
        problem = None
        if not Path(source).is_file():
            problem = 'there is no such file'
        elif not os.fork():
            run(source, folder.absolute())
        elif os.wait()[1]:
            problem = 'it failed'
        elif written() == before:
            problem = 'nothing was shown, end the file with show(part, "title")'
        if problem:
            failed = True
            print(f'{source}: {problem}', file=sys.stderr, flush=True)
        else:
            print(f'{out}  {(time.perf_counter() - start) * 1000:.0f} ms', flush=True)
    os._exit(failed)  # nothing is left to tidy up


if sys.argv[1:]:
    files(sys.argv[1:])
else:
    from .worker import work
    work()
