// planes in space, and flats: outlines that lie in one
use crate::*;

/// where the outline's x, its y and the way out of the plane go, always at right angles and of length 1
#[derive(Clone, Copy)]
pub struct Plane { pub rows: Matrix, pub origin: V3 }
#[derive(Clone)]
pub struct Flat { pub outline: Outline, pub plane: Plane }
pub const GROUND: Plane = Plane { rows: IDENTITY, origin: ZERO };

impl Plane {
    pub fn in_space(&self, at: V2) -> V3 { self.rows.x * at.x + self.rows.y * at.y + self.origin }
    /// a way in space as the plane's x and y
    pub fn seen(&self, way: V3) -> V2 { v2(way.dot(self.rows.x), way.dot(self.rows.y)) }
    /// whether a way leaves the plane
    pub fn is_left_by(&self, way: V3) -> bool { way.dot(self.rows.z).abs() > SHARE * way.length() }
    pub fn moved(&self, by: V3) -> Plane { Plane { rows: self.rows, origin: self.origin + by } }
    pub fn same(&self, b: &Plane) -> bool { self.rows.z.dot(b.rows.z).abs() > 1.0 - SHARE && (b.origin - self.origin).dot(self.rows.z).abs() < SAME }
    /// the plane after a matrix. what that does beyond turning goes into the outline: where its x and y go
    pub fn turned(&self, by: &Matrix) -> (Plane, V2, V2) {
        let (x, y) = (self.rows.x.at(by), self.rows.y.at(by));
        let (out, along) = (x.cross(y).unit(), x.unit());
        let turned = Plane { rows: Matrix { x: along, y: out.cross(along), z: out }, origin: self.origin.at(by) };
        (turned, turned.seen(x), turned.seen(y))
    }
    /// the outline of another flat of the same plane, as seen from this plane
    pub fn view(&self, other: &Flat) -> Outline { other.outline.placed(self.seen(other.plane.rows.x), self.seen(other.plane.rows.y), self.seen(other.plane.origin - self.origin)) }
}
impl Flat {
    pub fn placed(&self, by: &Placing) -> Flat {
        if by.turn == IDENTITY { return Flat { outline: self.outline.clone(), plane: self.plane.moved(by.move_by) } }
        let (plane, x, y) = self.plane.turned(&by.turn);
        let stays = (x - v2(1.0, 0.0)).length() < SHARE && (y - v2(0.0, 1.0)).length() < SHARE;
        Flat { outline: if stays { self.outline.clone() } else { self.outline.placed(x, y, v2(0.0, 0.0)) }, plane: plane.moved(by.move_by) }
    }
}
/// one flat for each plane
pub fn merged(flats: &[Flat]) -> Vec<Flat> {
    let mut all: Vec<(Plane, Vec<Outline>)> = vec![];
    for flat in flats {
        match all.iter_mut().find(|one| one.0.same(&flat.plane)) {
            Some((plane, outlines)) => outlines.push(plane.view(flat)),
            None => all.push((flat.plane, vec![flat.outline.clone()])),
        }
    }
    all.into_iter().map(|(plane, mut outlines)| Flat { outline: if outlines.len() == 1 { outlines.remove(0) } else { joined(&outlines) }, plane }).collect()
}
