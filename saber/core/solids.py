"""all that saber takes from manifold3d. another engine needs these classes with the methods that saber calls on them.
Manifold: a closed mesh. CrossSection: an outline. Mesh64: corners and triangles, to make a Manifold from"""
from manifold3d import CrossSection, FillRule, JoinType, Manifold, Mesh64, OpType, triangulate

ADD, CUT, COMMON = OpType.Add, OpType.Subtract, OpType.Intersect
