"""what SVGPath refuses"""
from saber import *


for wrong in [
    lambda: SVGPath('M0 0L5'),
    lambda: SVGPath('L5 5'),
    lambda: SVGPath('M0 0 X'),
    lambda: SVGPath('M0 0 a5 5 0 2 0 9 9'),
    lambda: SVGPath('M0 0H9V9Z M20 0H30'),
    lambda: SVGPath('M0 0'),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')
    else:
        print('no error')
