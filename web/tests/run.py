"""python3 web/tests/run.py [NAME ...]: runs tests/ with the engine for the browser, in node"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
with tempfile.TemporaryDirectory() as folder:
    shutil.copytree(ROOT / 'saber', f'{folder}/saber', ignore=shutil.ignore_patterns('libsaber*', '__pycache__'))
    shutil.copy(HERE / 'engine.py', f'{folder}/saber/core/engine.py')
    env = os.environ | {'PYTHONPATH': folder, 'SERVE': str(HERE / 'serve.js')}
    sys.exit(subprocess.run([sys.executable, ROOT / 'tests', *sys.argv[1:]], env=env).returncode)
