"""Saber: 3D models for printing, as algebra on sets of points. What every name means is in __init__.pyi"""
from types import ModuleType as _Module

from .change.operations import hull, revolve, shrink, soften, twist
from .core.matrix import Facing, I, Matrix, Mirror, Scale, Turn
from .core.shape import Shape, precision
from .make.primitives import *
from .make.svg import SVGPath
from .output import dim, export, param, submit

__all__ = [name for name, value in globals().items() if name[0] != '_' and not isinstance(value, _Module)]
