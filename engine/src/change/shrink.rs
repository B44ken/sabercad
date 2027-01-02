// a shape without all that is close to its outside, and what a ball inside of it gets to
use crate::*;
use std::sync::Arc;

impl Shape {
    /// shrunk, and then times a ball, or a disc in the plane of a flat: soften does that with the same radius both times
    pub fn shrunk_times(&self, by: f64, radius: f64, off: f64) -> Or<Shape> {
        // a hair less deep, and as much less back: so what is just twice as thick stays
        let (deep, back) = if radius > 0.0 { (0.999 * by, radius - 0.001 * by) } else { (by, 0.0) };
        let out = if let Some(solid) = &self.solid {
            if solid.mesh.triangles.is_empty() { return Ok(self.clone()) } // nothing stays nothing
            let left: Arc<Solid> = if back > 0.0 { opened(solid, deep, back, off) } else { grown(solid, -deep, off) };
            if left.mesh.triangles.is_empty() { Shape::default() } else { left.into() }
        } else {
            let round = |outline: &Outline, by: f64| outline.grown(by, sides(by.abs(), off));
            Shape { flats: self.flats.iter().map(|flat| {
                let left = round(&flat.outline, -deep);
                Flat { outline: if back > 0.0 { round(&left, back) } else { left }, plane: flat.plane }
            }).collect(), ..Shape::default() }
        };
        if out.solid.is_none() && out.area() < SAME * SAME { return bad(format!("nothing is left: the shape is nowhere thicker than {}", short_text(2.0 * by))) }
        Ok(out)
    }
}
