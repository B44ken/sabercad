"""+, - and & that are only worked out when something needs the result. a loop that drills 400 holes is one cut then"""
from itertools import groupby

import numpy as np

from .join import join
from .solids import ADD, CrossSection

STAY = np.eye(4)


class Later:
    """a solid: either done, or a step, which is left + right, left - right, left & right, or left moved by a matrix"""
    boolean = staticmethod(join)

    def __init__(self, done=None, how=None, left=None, right=None, move=STAY):
        self._done, self.how, self.left, self.right, self.move = done, how, left, right, move
        self.uses = 0  # how many steps begin with this one
        self.depth = 0 if left is None else left.depth + 1
        if left is not None:
            left.uses += 1

    def step(self, how, other):
        if how == ADD and other.depth > self.depth:
            self, other = other, self  # so that the long chain is on the left, whichever way round a loop adds
        return type(self)(how=how, left=self, right=other)

    def moved(self, matrix=np.eye(3), way=np.zeros(3)):
        move = np.eye(4)
        move[:3, :3], move[3, :3] = matrix, way
        return type(self)(left=self, move=move) if self._done is None else type(self)(placed(self._done, move))

    @property
    def done(self):
        todo = [self]
        while todo:
            last = todo[-1]
            steps, move, first = [], STAY, last
            while first._done is None and (first is last or first.uses < 2):
                if first.right is not None:
                    steps.append((first.how, first.right, move))
                if first.move is not STAY:
                    move = first.move if move is STAY else first.move @ move
                first = first.left
            if first._done is None:  # others go on from here too, so this much is finished on its own and kept
                todo.append(first)
                continue
            last._done = self.work_out(first._done, steps[::-1], move)
            last.left = last.right = None
            todo.pop()
        return self._done

    def work_out(self, solid, steps, move):
        """moves along the way are passed on to what is added or cut. what only shifts is shifted first, so that numbers stay
        exact. what turns is turned last, as faces along the axes are easier"""
        last = STAY
        if not np.array_equal(move[:3, :3], np.eye(3)):
            last, back = move, np.linalg.inv(move)
            move, steps = STAY, [(how, right, way @ back) for how, right, way in steps]
        solid = placed(solid, move)
        for how, group in groupby(steps, key=lambda step: step[0]):
            solid = self.boolean([solid, *(placed(right.done, way) for _, right, way in group)], how)
        return placed(solid, last)


class LaterOutline(Later):
    """the same for outlines"""
    boolean = staticmethod(CrossSection.batch_boolean)

    def __init__(self, *step, **named):
        super().__init__(*step, **named)
        self.columns = {}  # for each height the solid above it, as equal holes are often drilled many times


def placed(solid, move):
    return solid if move is STAY else solid.transform(move[:, :3].T)
