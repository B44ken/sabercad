"""the library in Blood that holds all shapes and does all the work. here a shape is only its number"""
import sys
from ctypes import POINTER, PyDLL, c_char_p, c_double, c_int64, c_size_t, c_uint64, create_string_buffer
from os.path import abspath, dirname, exists
from struct import iter_unpack

root = dirname(dirname(dirname(abspath(__file__))))
name = 'libsaber.' + {'darwin': 'dylib', 'win32': 'dll'}.get(sys.platform, 'so')
file = f'{root}/saber/core/{name}'
if not exists(file):
    raise ImportError(f"saber's engine is not built yet. This builds it:\n"
                      f'cd {root}/engine; manifold/get.sh; blood build --emit cdylib -o ../saber/core/{name}')
library = PyDLL(file)  # one call at a time, whatever thread it comes from
LIST = [POINTER(c_double), c_size_t]
SHAPES = [POINTER(c_uint64), c_size_t]
TEXT = [c_char_p, c_size_t]
library.saber_open.restype = c_uint64
library.saber_make.argtypes, library.saber_make.restype = [c_uint64, *TEXT, *SHAPES, *LIST, *TEXT, *TEXT], c_int64
library.saber_ask.argtypes, library.saber_ask.restype = [c_uint64, *TEXT, *SHAPES], c_int64
library.saber_answer.argtypes, library.saber_answer.restype = [c_uint64, *TEXT], None
library.saber_drop.argtypes, library.saber_drop.restype = [c_uint64, c_uint64], None
graph = library.saber_open()


def make(what, shapes=(), numbers=(), text='', font=b''):
    """the number of a new shape"""
    what, text = what.encode(), text.encode()
    out = library.saber_make(graph, what, len(what), (c_uint64 * len(shapes))(*shapes), len(shapes),
                             (c_double * len(numbers))(*numbers), len(numbers), text, len(text), font, len(font))
    return checked(out)


def ask(what, *shapes):
    """something about shapes, as bytes"""
    what = what.encode()
    out = library.saber_ask(graph, what, len(what), (c_uint64 * len(shapes))(*shapes), len(shapes))
    return answer(checked(out))


def checked(out):
    if out == -1 or out == 0 and library.blood_last_trap_code():
        raise RuntimeError('a mistake in the engine of saber itself, please report it. Python has to start again')
    if out < 0:
        raise ValueError(answer(-out).decode())
    return out


def numbers(what, *shapes):
    return [x for x, in iter_unpack('d', ask(what, *shapes))]


def answer(size):
    out = create_string_buffer(size)
    library.saber_answer(graph, out, size)
    return out.raw


def drop(shape):
    library.saber_drop(graph, shape)
