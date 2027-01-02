// the outside of a solid, and where each corner goes when all triangles move along their normals
use crate::*;

/// side 3 * i + k goes from corner k of triangle i to the next one. twin: of each side: the same edge, seen from the triangle beside it
pub struct Surface {
    pub mesh: Mesh,
    pub twin: Vec<usize>,
    pub normals: Vec<V3>, // of the triangles
    pub along: Vec<V3>, // of each side: which way it goes
    pub goal: Vec<V3>, // of each side: where its start goes for this triangle, from the corner, if the ball has radius 1
    pub root: Vec<Root>, // of the triangles
    pub home: Vec<Option<V3>>, // of each corner, if all goes back to where it came from: where that is, if it did as a whole
    pub bend: Vec<f64>, // of each side: the angle from its goal to that of the triangle beside it, more than 0 if the edge sticks out
}
/// what a triangle moves back to. it can be anywhere on a face, on an edge anywhere this way, and a corner is a corner
#[derive(Clone, Copy)]
pub enum Root { Face(V3), Edge(V3), Corner }
impl Root {
    /// the part of a way that leads away from there
    #[inline] pub fn away(&self, way: V3) -> V3 { match *self { Root::Face(up) => up * way.dot(up), Root::Edge(along) => way - along * way.dot(along), Root::Corner => way } }
}

/// all triangles of a solid go along their normals. twin: what is known of the mesh
pub fn surface_of(Solid { mesh, twins: twin, .. }: Solid, off: f64) -> Surface {
    let normals: Vec<V3> = (0..mesh.triangles.len()).map(|i| {
        // a sliver can look anywhere. the triangle beyond its longest side is right for it
        let long = [0, 1, 2].map(|k| mesh.way(3 * i + k).length());
        let longest = if long[2] > long[0].max(long[1]) { 2 } else if long[1] > long[0] { 1 } else { 0 };
        let mut across = mesh.across(mesh.triangles[i]);
        if across.length() < off / 100.0 * long[longest] { across = mesh.across(mesh.triangles[twin[3 * i + longest] / 3]) }
        across * (1.0 / across.length().max(TINY))
    }).collect();
    let mut out = Surface {
        along: (0..twin.len()).map(|side| mesh.way(side).unit()).collect(),
        goal: normals.iter().flat_map(|&up| [up; 3]).collect(),
        root: normals.iter().map(|&up| Root::Face(up)).collect(),
        mesh, twin, normals, home: vec![], bend: vec![],
    };
    out.find_bends();
    out
}
impl Surface {
    #[inline] pub fn start(&self, side: usize) -> usize { self.mesh.start(side) }
    #[inline] pub fn end(&self, side: usize) -> usize { self.mesh.end(side) }
    #[inline] pub fn way(&self, side: usize) -> V3 { self.mesh.way(side) }
    pub fn find_bends(&mut self) {
        self.bend = (0..self.twin.len()).map(|side| {
            let (one, two) = (self.goal[side], self.goal[next_side(self.twin[side])]);
            let bend = one.cross(two).dot(self.along[side]).atan2(one.dot(two));
            if bend.abs() > SHARE { bend } else { 0.0 }
        }).collect();
    }
}
