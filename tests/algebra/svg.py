"""SVGPath: every command, holes, curves"""
from saber import *

h = Line(z=3)
heart = 'M0 -3C2 -7 9 -5 8 0C7 4 2 6 0 9C-2 6 -7 4 -8 0C-9 -5 -2 -7 0 -3Z'
circle = 'M0 0a5 5 0 1110 0 5 5 0 11-10 0z'
parts = [
    SVGPath(heart) * h,
    SVGPath('M0 0H10V10H0Z') * h,
    SVGPath('m0 0h10v10h-10z m2 2v6h6v-6z') * h,
    SVGPath('M0 0H10V10H0Z M2 2H8V8H2Z') * h,
    SVGPath('M0 0L10 0 10 10 0 10 0 0') * h,
    SVGPath('M0 0 C 10 0 10 10 20 10') * Sphere(r=1),
    SVGPath('M0 0Q5 0 5 5T10 10') * Sphere(r=1),
    SVGPath('M0 0q5 0 5 5 0 5 5 5') * Disc(r=1) * h,
    SVGPath('M0 0C0 5 5 5 5 0S10-5 10 0') * Sphere(r=1),
    SVGPath('M0 0c0 5 5 5 5 0 0-5 5-5 5 0') * Disc(r=1) * h,
    SVGPath('M.5.5-3 4L9e0 9 2E1-1z') * h,
    SVGPath(circle) * h,
    SVGPath(circle) @ Scale(5) * h,
    SVGPath('M0 0A1 1 0 0 1 20 0Z') * h,
    SVGPath('M0 0A10 5 30 1 0 8 6 5 5 0 0 1 0 0Z') * h,
    SVGPath('M1 2H4V6Z M6 2h3l-3 4z') * h,
]
export(part * (60 * (i % 4), 60 * (i // 4), 0) for i, part in enumerate(parts))
