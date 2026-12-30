"""how round is round, also after scaling. a round shape remembers how it was made, and what is made from it does too. when a
matrix makes it so large that its circles need more sides, all of that is done again"""
from functools import lru_cache, wraps
from typing import NamedTuple

import numpy as np

ROUND = 0.02  # mm that a curve may be off at its final size
larger = 1.0  # how much larger what is drawn now will become
fine = np.inf  # and how much larger it could become without being drawn any finer


class Recipe(NamedTuple):
    make: object
    args: list
    named: dict
    scale: float  # how much larger this makes its shapes


def off():
    fine_up_to(larger)
    return ROUND / larger


def fine_up_to(scale):
    global fine
    fine = min(fine, scale)


def draw(make, args, named, scale):
    """also notes how fine it is"""
    global fine
    before, fine = fine, np.inf
    try:
        out = make(*args, **named)
        out.fine = min(fine, out.fine, *(getattr(arg, 'fine', np.inf) for arg in args)) / scale
    finally:
        fine = min(before, fine)
    return out


def remember(make, always=False):
    @wraps(make)
    def made(*args, **named):
        recipes = [getattr(arg, 'recipe', None) or arg for arg in args]
        if not always and not any(isinstance(arg, Recipe) for arg in recipes):
            return make(*args, **named)
        scale = np.linalg.norm(args[1], 2) if make.__name__ == 'turned' else 1.0
        out = draw(make, args, named, scale)
        out.recipe = Recipe(make, recipes, named, scale)
        return out
    return made


def is_round(make):
    return remember(make, always=True)


def shared(make):
    """for numbers: the same ones give the same shape, not only an equal one, so that 400 equal holes are made once"""
    kept = lru_cache(100)(lambda larger, *numbers: make(*numbers))
    return lambda *numbers: kept(larger, *numbers)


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
            done[id(recipe), scale] = made = draw(recipe.make, args, recipe.named, recipe.scale)
            made.recipe = recipe
        finally:
            larger = before
    return done[id(start[0]), start[1]]
