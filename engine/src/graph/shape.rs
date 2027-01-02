// a shape that is worked out: points, curves, flats and a solid
use crate::*;
use std::sync::Arc;

/// the ball of radius 1 times the matrix, moved to the center
#[derive(Clone, Copy)]
pub struct Ball { pub matrix: Matrix, pub center: V3 }

/// a set of points of any dimension. curves are points joined by straight lines. flats: one for each plane
#[derive(Clone, Default)]
pub struct Shape {
    pub points: Vec<V3>,
    pub curves: Vec<Vec<V3>>,
    pub flats: Vec<Flat>,
    pub solid: Option<Arc<Solid>>,
    pub column: Option<Column>, // if the solid is one
    pub ball: Option<Ball>,
}
/// what a shape has of each dimension, known before it is worked out
#[derive(Clone, Default)]
pub struct Kind { pub points: bool, pub curves: bool, pub planes: Vec<Plane>, pub solid: bool }

impl Kind {
    fn has(&self) -> [bool; 4] { [self.points, self.curves, !self.planes.is_empty(), self.solid] }
    pub fn dimension(&self) -> usize { self.has().iter().rposition(|&has| has).unwrap_or(0) }
    pub fn count(&self) -> usize { self.has().iter().filter(|&&has| has).count() }
    pub fn name(&self) -> String {
        let names: Vec<&str> = NAMES.into_iter().zip(self.has()).filter(|one| one.1).map(|one| one.0).collect();
        if names.is_empty() { "nothing".into() } else { names.join(" and ") }
    }
}
pub const NAMES: [&str; 4] = ["points", "a curve", "a flat", "a solid"];

impl From<Arc<Solid>> for Shape { fn from(solid: Arc<Solid>) -> Shape { Shape { solid: Some(solid), ..Shape::default() } } }
impl From<Solid> for Shape { fn from(solid: Solid) -> Shape { Arc::new(solid).into() } }
impl From<Flat> for Shape { fn from(flat: Flat) -> Shape { Shape { flats: vec![flat], ..Shape::default() } } }
impl From<Outline> for Shape { fn from(outline: Outline) -> Shape { Flat { outline, plane: GROUND }.into() } }
impl Shape {
    pub fn kind(&self) -> Kind { Kind { points: !self.points.is_empty(), curves: !self.curves.is_empty(), planes: self.flats.iter().map(|flat| flat.plane).collect(), solid: self.solid.is_some() } }
    pub fn placed(&self, by: &Placing) -> Shape {
        if *by == STAY { return self.clone() }
        Shape {
            points: self.points.iter().map(|p| p.placed(by)).collect(),
            curves: self.curves.iter().map(|curve| curve.iter().map(|p| p.placed(by)).collect()).collect(),
            flats: self.flats.iter().map(|flat| flat.placed(by)).collect(),
            solid: self.solid.as_ref().map(|solid| solid.placed(by)),
            column: self.column.as_ref().and_then(|column| column.placed(by)),
            ball: self.ball.map(|ball| Ball { matrix: ball.matrix.then(&by.turn), center: ball.center.placed(by) }),
        }
    }
    pub fn volume(&self) -> f64 { self.solid.as_ref().map_or(0.0, |solid| solid.volume()) }
    pub fn area(&self) -> f64 { self.flats.iter().map(|flat| flat.outline.area()).sum() }
    /// its corners in space
    pub fn corners(&self) -> Vec<V3> {
        let mut out = self.points.clone();
        for curve in &self.curves { out.extend(curve) }
        for flat in &self.flats { out.extend(flat.outline.corners().map(|p| flat.plane.in_space(p))) }
        if let Some(solid) = &self.solid { out.extend(&solid.mesh.corners) }
        out
    }
}
pub fn without_doubles(points: &[V3]) -> Vec<V3> {
    let mut seen = Set::default();
    points.iter().copied().filter(|&p| seen.insert((p + ZERO).bits(), ())).collect()
}
/// all parts together. solids: what of them is solid
pub fn gathered(points: &[V3], curves: Vec<Vec<V3>>, flats: &[Flat], solids: &[Shape]) -> Shape {
    let Shape { solid, column, .. } = solids_together(solids, How::Add);
    Shape { points: without_doubles(points), curves, flats: merged(flats), solid, column, ball: None }
}
