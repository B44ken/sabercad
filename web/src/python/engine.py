"""stands in for saber/core/engine.py: the same functions, but the engine is the one in the browser. see run/worker.ts"""
from struct import unpack

import js
from jsffi import to_js

_make, _ask = js.saber.make, js.saber.ask


def make(what, shapes=(), numbers=(), text='', font=b''):
    return checked(_make(what, to_js(list(shapes)), to_js(list(numbers)), text, font.decode()))


def ask(what, *shapes):
    checked(_ask(what, to_js(list(shapes))))
    with open('/answer', 'rb') as opened:
        return opened.read()


def checked(out):
    if isinstance(out, str):
        raise (RuntimeError if out.startswith('a mistake in the engine') else ValueError)(out)
    return out


def numbers(what, *shapes):
    data = ask(what, *shapes)
    return list(unpack(f'<{len(data) // 8}d', data))


def drop(shape):
    """never called: MicroPython doesn't say when a shape is gone. run/worker.ts drops all of them before the next run"""
