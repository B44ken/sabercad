"""how round is round, also after scaling. a round shape remembers how it was made, and what is made from it does too. when a
matrix makes it larger all of that is done again with finer circles"""
from functools import wraps
from typing import NamedTuple

import numpy as np

ROUND = 0.02  # mm that a curve may be off at its final size
larger = 1.0  # how much larger what is drawn now will become


class Recipe(NamedTuple):
    make: object
    args: list
    named: dict
    scale: float  # how much larger this makes its shapes


def off():
    return ROUND / larger


def remember(make, always=False):
    @wraps(make)
    def made(*args, **named):
        out = make(*args, **named)
        recipes = [getattr(arg, 'recipe', None) or arg for arg in args]
        if always or any(isinstance(arg, Recipe) for arg in recipes):
            scale = np.linalg.norm(args[1], 2) if make.__name__ == 'turned' else 1.0
            out.recipe = Recipe(make, recipes, named, scale)
        return out
    return made


def is_round(make):
    return remember(make, always=True)


def drawn_again(shape, scale):
    """by hand and not by recursion, as a loop can make thousands of steps"""
    global larger
    before, start = larger, (shape.recipe, scale)
    done, todo = {}, [start]
    while todo:
        recipe, scale = todo[-1]
        inner = scale * recipe.scale
        missing = [(arg, inner) for arg in recipe.args if isinstance(arg, Recipe) and (id(arg), inner) not in done]
        if missing:
            todo += missing
            continue
        todo.pop()
        args = [done[id(arg), inner] if isinstance(arg, Recipe) else arg for arg in recipe.args]
        try:
            larger = scale
            done[id(recipe), scale] = made = recipe.make(*args, **recipe.named)
            made.recipe = recipe
        finally:
            larger = before
    return done[id(start[0]), start[1]]
