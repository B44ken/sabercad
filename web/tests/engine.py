"""saber/core/engine.py for web/tests/run.py: the same, but node does the work, with web/engine.js"""
import json
import subprocess
from base64 import b64encode
from os import environ
from struct import iter_unpack, pack, unpack
from threading import Lock

node = subprocess.Popen(['node', environ['SERVE']], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
one_at_a_time = Lock()


def call(*what):
    sent = json.dumps(what).encode()
    with one_at_a_time:
        node.stdin.write(pack('<I', len(sent)) + sent)
        node.stdin.flush()
        wrong, size = unpack('<BI', node.stdout.read(5))
        out = node.stdout.read(size)
    if wrong:
        raise ValueError(out.decode())
    return out


def make(what, shapes=(), numbers=(), text='', font=b''):
    return int(call('make', what, list(shapes), [float(x) for x in numbers], text, b64encode(font).decode()))


def ask(what, *shapes):
    return call('ask', what, shapes)


def numbers(what, *shapes):
    return [x for x, in iter_unpack('d', ask(what, *shapes))]


def drop(shape):
    if node.poll() is None:
        call('drop', shape)
