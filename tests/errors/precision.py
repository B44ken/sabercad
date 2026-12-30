"""precision: before any shape, and more than 0"""
from saber import *


for wrong in [
    lambda: precision(0),
    lambda: precision(-0.1),
    lambda: precision('fine'),
]:
    try:
        wrong()
    except (TypeError, ValueError) as error:
        print(f'{type(error).__name__}: {error}')

precision(0.1)
precision(0.05)  # as often as you like before the first shape
Cube(1)
precision(0.01)
