// a flat outline from its corners
use crate::*;

pub fn polygon(corners: &[V3]) -> Or<Outline> {
    if corners.len() < 3 { return bad("a polygon needs three corners") }
    if corners.iter().any(|p| p.z.abs() > SAME) { return bad("the corners of a polygon all have z = 0. @ and * put it elsewhere") }
    let mut ring: Vec<V2> = corners.iter().map(|p| v2(p.x, p.y)).collect();
    let area: f64 = around(&ring).map(|(p, q)| p.cross(q) / 2.0).sum();
    if area < 0.0 { ring.reverse() }
    let outline = outline_of(vec![ring]);
    if outline.area() < SAME * SAME { return bad("this polygon has no area") }
    if (outline.area() - area.abs()).abs() > SAME * outline.around() { return bad("the outline of this polygon crosses itself") }
    Ok(outline)
}
