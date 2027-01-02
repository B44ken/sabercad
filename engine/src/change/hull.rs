// the smallest shape without dents around others
use crate::*;

pub fn hull_shape(shapes: &[&Shape]) -> Or<Shape> {
    let corners: Vec<V3> = shapes.iter().flat_map(|shape| shape.corners()).collect();
    if corners.is_empty() { return bad("nothing is left of this shape") }
    let middle = corners.iter().fold(ZERO, |sum, &p| sum + p) * (1.0 / corners.len() as f64);
    let ways = eigen(&corners.iter().fold(IDENTITY.scaled(0.0), |all, &p| all.plus(&Matrix::outer(p - middle, p - middle)))).1;
    // the squares of the spread are too coarse for this, so how far the corners reach along each way
    let reach = corners.iter().fold(ZERO, |most, &p| { let d = p - middle; most.high(v3(d.dot(ways.x).abs(), d.dot(ways.y).abs(), d.dot(ways.z).abs())) });
    if reach.y < SAME { return bad("hull: all of this lies on one line") }
    if reach.z > SAME { return Ok(hull_of(corners).into()) }
    let out = ways.z;
    let most = if out.x.abs() == out.largest() { out.x } else if out.y.abs() == out.largest() { out.y } else { out.z };
    let plane = Plane { rows: frame(out * most.signum()), origin: middle };
    Ok(Flat { outline: hull_outline(corners.iter().map(|&p| plane.seen(p - middle))), plane }.into())
}
