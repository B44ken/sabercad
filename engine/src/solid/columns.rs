// what a flat leaves behind when it moves straight out of its plane. columns that stand side by side and start and end
// together, or a cut that goes all the way through one, are worked out in the plane, which is much less work
use crate::*;
use std::sync::Arc;

#[derive(Clone)]
pub struct Column { pub flat: Flat, pub way: V3 }

impl Flat {
    pub fn column(self, way: V3) -> Shape {
        let solid = Some(Arc::new(self.pushed(way)));
        Shape { solid, column: Some(Column { flat: self, way }).filter(Column::is_straight), ..Shape::default() }
    }
    /// the solid a flat leaves behind when it moves along `way`, which leads out of its plane
    fn pushed(&self, way: V3) -> Solid {
        let rings = &self.outline.rings;
        let mut corners: Vec<V3> = self.outline.corners().map(|p| self.plane.in_space(p)).collect();
        let count = corners.len();
        for i in 0..count { corners.push(corners[i] + way) }
        let mut triangles = vec![];
        for t in triangulated(rings) { triangles.push(flip(t)); triangles.push(t.map(|i| i + count)) }
        let mut first = 0;
        for ring in rings {
            for i in 0..ring.len() {
                let (a, b) = (first + i, first + (i + 1) % ring.len());
                triangles.extend([[a, b, a + count], [b, b + count, a + count]]);
            }
            first += ring.len();
        }
        if way.dot(self.plane.rows.z) < 0.0 { for t in &mut triangles { *t = flip(*t) } }
        Mesh { corners, triangles }.solid()
    }
}
impl Column {
    fn is_straight(&self) -> bool { self.way.cross(self.flat.plane.rows.z).length() < SHARE * self.way.length() }
    pub fn placed(&self, by: &Placing) -> Option<Column> { Some(Column { flat: self.flat.placed(by), way: self.way.at(&by.turn) }).filter(Column::is_straight) }
    /// whether the two can go together in the plane of the first
    fn fits(&self, b: &Column, how: How) -> bool {
        let height = self.way.length();
        let out = self.way * (1.0 / height);
        if b.way.cross(out).length() > SHARE * b.way.length() { return false }
        let start = (b.flat.plane.origin - self.flat.plane.origin).dot(out);
        let end = start + b.way.dot(out);
        let (low, high) = (start.min(end), start.max(end));
        if how == How::Add { low.abs() < SAME && (high - height).abs() < SAME } else { low < SAME && high > height - SAME }
    }
}

/// the solids of all these shapes. first in the plane what can be, then the rest
pub fn solids_together(shapes: &[Shape], how: How) -> Shape {
    let mut left: Vec<&Shape> = shapes.iter().filter(|one| one.solid.is_some()).collect();
    let mut done: Vec<Arc<Solid>> = vec![];
    while !left.is_empty() {
        let first = left.remove(0);
        let (mut outlines, mut rest) = (vec![], vec![]);
        for one in left {
            match (&first.column, &one.column) {
                (Some(column), Some(other)) if (how == How::Add || done.is_empty()) && column.fits(other, how) => outlines.push(column.flat.plane.view(&other.flat)),
                _ => rest.push(one),
            }
        }
        let shape = match &first.column {
            Some(column) if !outlines.is_empty() => Flat { outline: column.flat.outline.combined(&outlines, how), plane: column.flat.plane }.column(column.way),
            _ => first.clone(),
        };
        if done.is_empty() && rest.is_empty() { return shape }
        done.extend(shape.solid);
        left = rest;
    }
    if done.is_empty() { Shape::default() } else { combined(done, how).into() }
}
