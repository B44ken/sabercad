// what goes to the printer: whether it can be printed, and the STL file
use crate::*;
use std::sync::Arc;

/// a mistake if there is nothing solid, or something is left over that has no volume
pub fn printable(shape: &Shape) -> Or<()> {
    let Some(solid) = shape.solid.as_ref().filter(|solid| solid.volume() >= SAME * SAME * SAME) else {
        return bad(format!("nothing solid to print: {} has no volume. flat * Line(z=5) has", shape.kind().name()));
    };
    let left = if shape.flats.iter().any(|flat| !flat.covered(solid)) { "a flat" } else if !shape.curves.is_empty() { "a curve" } else if !shape.points.is_empty() { "points" } else { return Ok(()) };
    bad(format!("{left} is left over next to the solid. It has no volume, so it cannot be printed"))
}
impl Flat {
    /// whether the solid touches all of the flat, on one side or the other
    fn covered(&self, solid: &Arc<Solid>) -> bool {
        let back = self.plane.rows.flipped();
        let seen = solid.placed(&Placing { turn: back, move_by: ZERO - self.plane.origin.at(&back) });
        let left = self.outline.minus(&seen.sliced(SAME)).minus(&seen.sliced(-SAME));
        left.area() < SAME * self.outline.around() // rounding leaves a sliver along the border
    }
}

/// the file for the printer: of each triangle the way out and the corners. It holds f32, where two corners of a sliver can
/// become one. Such a triangle is left out, and its other two edges cancel, so nothing opens. Three corners on a line stay
pub fn stl(mesh: &Mesh) -> Vec<u8> {
    let small = |p: V3| [p.x as f32, p.y as f32, p.z as f32];
    let mut out = vec![0; 84];
    out.reserve(50 * mesh.triangles.len());
    out[..5].copy_from_slice(b"saber");
    for &t in &mesh.triangles {
        let [a, b, c] = t.map(|i| small(mesh.corners[i]));
        if a == b || b == c || c == a { continue }
        let across = mesh.across(t);
        for x in [small(across * (1.0 / across.length().max(SAME * SAME))), a, b, c].as_flattened() { out.extend(x.to_le_bytes()) }
        out.extend([0, 0]);
    }
    let count = (out.len() - 84) / 50;
    out[80..84].copy_from_slice(&(count as u32).to_le_bytes());
    out
}
