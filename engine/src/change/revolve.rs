// a flat turned around the z axis
use crate::*;

pub fn revolved_shape(shape: &Shape, angle: f64, off: f64) -> Or<Shape> {
    let [flat] = &shape.flats[..] else { return bad(WHERE) };
    if !GROUND.same(&flat.plane) { return bad(WHERE) }
    let outline = GROUND.view(flat);
    let (left, right) = outline.corners().fold((f64::INFINITY, 0.0), |(left, right), p| (less(left, p.x), more(right, p.x)));
    if left < -SAME { return bad(format!("the flat has to lie at x >= 0, and this one reaches x = {}", short_text(left))) }
    Ok(revolved(&outline, sides(right, off), angle).into())
}
const WHERE: &str = "revolve takes a flat in the plane z = 0. Turn and move the result instead";
