// a * b: every point of a plus every point of b
use crate::*;
use std::sync::Arc;

/// what a product has of each dimension, before all of it goes together
#[derive(Default)]
struct Parts { points: Vec<V3>, curves: Vec<Vec<V3>>, flats: Vec<Flat>, solids: Vec<Arc<Solid>>, columns: Vec<Shape> }

/// a * b: every point of a plus every point of b
pub fn product(a: &Shape, b: &Shape, off: f64) -> Shape {
    let (mut out, mut thin): (Parts, Vec<Line>) = (Parts::default(), vec![]);
    out.points = sums(&a.points, &b.points);
    out.of_unlike(a, b, off);
    out.of_unlike(b, a, off);
    for one in a.lines() { for two in b.lines() { match parallelogram(one, two) { Some(flat) => out.flats.push(flat), None => thin.push(longer(one, two)) } } }
    for one in &a.flats { for two in &b.flats {
        if one.plane.rows.z.dot(two.plane.rows.z).abs() > 1.0 - SHARE {
            let others = one.plane.view(&Flat { outline: two.outline.clone(), plane: Plane { rows: two.plane.rows, origin: one.plane.origin } }).convex_pieces();
            let hulls: Vec<Outline> = one.outline.convex_pieces().iter().flat_map(|p| others.iter().map(|q| hull_outline(sums(p, q)))).collect();
            out.flats.push(Flat { outline: joined(&hulls), plane: one.plane.moved(two.plane.origin) });
        } else {
            let [one, two] = [one, two].map(|flat| flat.outline.convex_pieces().iter().map(|piece| piece.iter().map(|&p| flat.plane.in_space(p)).collect()).collect::<Vec<Vec<V3>>>());
            out.solids.extend(side_by_side(one.len() * two.len(), 16, |i| hull_of(sums(&one[i / two.len()], &two[i % two.len()])).into()));
        }
    } }
    if let (Some(one), Some(two)) = (&a.solid, &b.solid) && !one.mesh.triangles.is_empty() && !two.mesh.triangles.is_empty() {
        if let Some(ball) = &b.ball { out.solids.push(times_ball(one, ball, off)) }
        else if let Some(ball) = &a.ball { out.solids.push(times_ball(two, ball, off)) }
        else { out.solids.extend(times_solid(one, two)) }
    }
    out.columns.extend(out.solids.into_iter().map(Shape::from));
    let mut shape = gathered(&out.points, out.curves, &out.flats, &out.columns);
    for line in thin { if !lies_in_one(line, &shape.flats) { shape.curves.push(vec![line.0, line.1]) } }
    shape
}
impl Parts {
    /// the points of one times all of two, its curves times flats and solids, and its flats times solids
    fn of_unlike(&mut self, one: &Shape, two: &Shape, off: f64) {
        for &p in &one.points {
            let Shape { curves, flats, solid, column, .. } = two.placed(&shift(p));
            self.curves.extend(curves);
            self.flats.extend(flats);
            if solid.is_some() { self.columns.push(Shape { solid, column, ..Shape::default() }) }
        }
        for flat in &two.flats { for (from, to) in one.lines() {
            let (start, way) = (flat.placed(&shift(from)), to - from);
            if flat.plane.is_left_by(way) { self.columns.push(start.column(way)) } else { self.flats.push(start.slid(way)) }
        } }
        let Some(solid) = &two.solid else { return };
        for curve in &one.curves {
            match two.ball.and_then(|ball| tube(curve, &ball, off)) {
                Some(mesh) => self.solids.push(mesh.solid().into()),
                None => self.solids.extend(times_pieces(solid, &curve.windows(2).map(<[V3]>::to_vec).collect::<Vec<_>>())),
            }
        }
        for flat in &one.flats { for part in flat.outline.pieces() {
            self.solids.extend(times_pieces(solid, &part.convex_pieces().iter().map(|piece| piece.iter().map(|&p| flat.plane.in_space(p)).collect()).collect::<Vec<_>>()));
        } }
    }
}
fn sums<T: Copy + std::ops::Add<Output = T>>(a: &[T], b: &[T]) -> Vec<T> { a.iter().flat_map(|&p| b.iter().map(move |&q| p + q)).collect() }

/// from where to where
type Line = (V3, V3);
impl Shape { fn lines(&self) -> impl Iterator<Item = Line> + '_ { self.curves.iter().flat_map(|curve| curve.windows(2).map(|two| (two[0], two[1]))) } }
/// two parallel lines make a longer one
fn longer(a: Line, b: Line) -> Line { if (a.1 - a.0).dot(b.1 - b.0) > 0.0 { (a.0 + b.0, a.1 + b.1) } else { (a.0 + b.1, a.1 + b.0) } }
/// none if they are parallel
fn parallelogram(one: Line, two: Line) -> Option<Flat> {
    let (a, b) = (one.1 - one.0, two.1 - two.0);
    let out = a.cross(b);
    if out.length() < SHARE * a.length() * b.length() { return None }
    let plane = Plane { rows: frame(out), origin: one.0 + two.0 };
    Some(Flat { outline: hull_outline([ZERO, a, a + b, b].map(|p| plane.seen(p))), plane })
}
impl Flat {
    /// a flat and all it passes on its way, which stays in the plane
    fn slid(&self, way: V3) -> Flat {
        let by = self.plane.seen(way);
        let hulls: Vec<Outline> = self.outline.convex_pieces().iter().map(|piece| hull_outline(piece.iter().flat_map(|&p| [p, p + by]))).collect();
        Flat { outline: joined(&hulls), plane: self.plane }
    }
}
fn lies_in_one(line: Line, flats: &[Flat]) -> bool {
    flats.iter().any(|flat| {
        let (from, to, out) = (line.0 - flat.plane.origin, line.1 - flat.plane.origin, flat.plane.rows.z);
        if from.dot(out).abs().max(to.dot(out).abs()) > SAME { return false }
        let (a, b) = (flat.plane.seen(from), flat.plane.seen(to));
        // a line on the border of the flat has half of the strip inside. a hair less is allowed, and so wide a strip has that
        // when the line lies SAME outside
        let hair = 0.01;
        let beside = v2(a.y - b.y, b.x - a.x) * (SAME / (2.0 * hair) / (b - a).length());
        let strip = hull_outline([a + beside, a - beside, b + beside, b - beside]);
        strip.common(&flat.outline).area() > (0.5 - hair) * strip.area()
    })
}

/// if the second one has dents: the first one times all of its surface, and what is left is the second one, moved to a place in the first
fn times_solid(a: &Arc<Solid>, b: &Arc<Solid>) -> Vec<Arc<Solid>> {
    if b.is_convex() { return times_pieces(a, std::slice::from_ref(&b.mesh.corners)) }
    if a.is_convex() { return times_pieces(b, std::slice::from_ref(&a.mesh.corners)) }
    let mut out = times_pieces(a, &b.mesh.triangles.iter().map(|t| t.map(|i| b.mesh.corners[i]).into()).collect::<Vec<_>>());
    for body in a.pieces() { out.push(b.placed(&shift(body.mesh.corners[0]))) }
    out
}
/// a solid times a connected set that is given as convex pieces
fn times_pieces(solid: &Arc<Solid>, pieces: &[Vec<V3>]) -> Vec<Arc<Solid>> {
    let bodies: Vec<(bool, Arc<Solid>)> = solid.pieces().into_iter().map(|body| (body.is_convex(), body)).collect();
    if bodies.iter().any(|one| !one.0) && pieces.iter().all(|piece| piece.len() == 2) { // lines, and dents
        return side_by_side(pieces.len(), 1, |i| pushed_along(&solid.placed(&shift(pieces[i][0])), pieces[i][1] - pieces[i][0]));
    }
    bodies.iter().flat_map(|(convex, body)| {
        // neighbors overlap, so it is one body: anything else is a crumb without volume
        if *convex { vec![largest_piece(&union_of(side_by_side(pieces.len(), 1, |i| hull_of(sums(&body.mesh.corners, &pieces[i])).into())))] }
        else { side_by_side(pieces.len(), 1, |i| times_convex(body, &pieces[i])) }
    }).collect()
}
impl Outline {
    /// convex pieces, as corners in the plane
    fn convex_pieces(&self) -> Vec<Vec<V2>> {
        self.pieces().into_iter().flat_map(|part| {
            if part.is_convex() { return part.rings }
            let corners = part.rings.concat();
            triangulated(&part.rings).iter().map(|t| t.map(|i| corners[i]).into()).collect()
        }).collect()
    }
}
