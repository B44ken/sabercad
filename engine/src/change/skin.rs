// what is around a solid and all its cells
use crate::*;
use std::sync::Arc;

/// closed triangles around them. where cells go through each other it goes through itself. cell: of each triangle. home: of each corner,
/// the one of the solid that it comes from. fresh: whether it is as the cells made it, so that edges can have come to nothing or be turned round
pub struct Skin { pub mesh: Mesh, pub cell: Vec<usize>, pub home: Vec<usize>, pub fresh: bool }

impl Cells {
    /// all walls at the outside, and those inside that no other cell has the other way round. only cells in `apart` have such, and those at gaps
    pub fn skin(&self, apart: &[usize]) -> Skin {
        let mut out = Skin { mesh: Mesh { corners: self.corners.clone(), triangles: vec![] }, cell: vec![], home: self.home.clone(), fresh: true };
        let mut near = vec![false; self.corners.len()];
        for i in self.gaps().as_flattened() { near[*i] = true }
        for &cell in apart { for i in self.walls_of(cell).as_flattened() { near[*i] = true } }
        let mut open: Map<Triangle, (Triangle, usize, usize)> = Map::default(); // with their cell, and how often: cells can lie on each other
        for cell in 0..self.outer.len() {
            let (outer, inner) = self.walls_of(cell).split_at(self.outer[cell]);
            out.mesh.triangles.extend_from_slice(outer);
            out.cell.resize(out.mesh.triangles.len(), cell);
            for &t in inner.iter().skip((cell < self.solid.len()) as usize) { // the first inner wall of a prism lies on the solid
                if !t.iter().all(|&i| near[i]) { continue }
                match open.get_mut(&smallest_first(flip(t))) {
                    Some((_, _, count)) if *count > 0 => *count -= 1,
                    _ => { let (wall, one, count) = open.entry(smallest_first(t), || (t, cell, 0)); (*wall, *one, *count) = (t, cell, *count + 1) }
                }
            }
        }
        for &(t, cell, count) in open.values() { for _ in 0..count { out.mesh.triangles.push(t); out.cell.push(cell) } }
        out
    }
    /// the solid with all cells
    pub fn together(&self, apart: &[usize], thin: f64) -> Solid {
        match self.skin(apart).outermost(false, thin) { Some(all) => all.mesh.neat(), None => Arc::unwrap_or_clone(self.one_by_one(false)) }
    }
    /// or without them. one after the other, which is slow, but always right
    pub fn one_by_one(&self, inward: bool) -> Arc<Solid> {
        let alone = |mut triangles: Vec<Triangle>| { // with only the corners that it has
            let mut names = Map::default();
            for v in triangles.as_flattened_mut() { let count = names.len(); *v = *names.entry(*v, || count) }
            Arc::new(Mesh { corners: names.keys().map(|&v| self.corners[v]).collect(), triangles }.solid())
        };
        let solid = alone(self.solid.clone());
        let mut cells: Vec<Arc<Solid>> = (0..self.outer.len()).map(|i| alone(self.walls_of(i).iter().map(|&t| if inward { flip(t) } else { t }).collect())).collect();
        if inward { return Arc::new(solid.minus(&union_of(cells))) }
        cells.push(solid);
        union_of(cells)
    }
}
fn smallest_first([a, b, c]: Triangle) -> Triangle { if a < b && a < c { [a, b, c] } else if b < c { [b, c, a] } else { [c, a, b] } }

impl Skin {
    /// only what is outside of all, without what is thinner than this everywhere. or none, where rounding makes that a matter of opinion
    pub fn outermost(mut self, inward: bool, thin: f64) -> Option<Skin> {
        let mut twins = self.mesh.twins();
        if twins.contains(&NONE) { return None }
        let m = &mut self.mesh;
        m.without_lines(&mut twins, &mut self.cell);
        let Around { mesh, from, old } = (1..4).find_map(|seed| m.outermost(&twins, if inward { -1.0 } else { 1.0 }, seed))?;
        let stay = mesh.thicker(thin);
        let stay = || (0..stay.len()).filter(|&i| stay[i]);
        Some(Skin {
            cell: stay().map(|i| self.cell[from[i]]).collect(), home: old.iter().map(|&v| if v == NONE { NONE } else { self.home[v] }).collect(), fresh: false,
            mesh: Mesh { triangles: stay().map(|i| mesh.triangles[i]).collect(), corners: mesh.corners },
        })
    }

    /// how all goes back: each triangle to the triangle, edge or corner of the solid that its cell is at. by: how far that is, and far: how
    /// far it goes
    pub fn way_back(self, c: &Cells, s: &Surface, by: f64, far: f64, off: f64) -> Surface {
        let (mut m, twin, mut home) = (self.mesh.clone(), self.mesh.twins(), self.home);
        for v in m.part(&twin, 0) { home.push(home[v]) }
        let sides = twin.len();
        let mut out = Surface { home: home.iter().zip(&m.corners).map(|(&v, &p)| (v != NONE).then(|| p + (c.corners[v] - p) * (far / by))).collect(), mesh: m, twin, normals: vec![], along: vec![], goal: vec![], root: vec![], bend: vec![] };
        out.along = (0..sides).map(|side| { // an edge that came to nothing, or was turned round, still goes the way it went
            let (v, u) = (home[out.start(side)], home[out.end(side)]);
            if v == u || !self.fresh { out.way(side).unit() } else { (c.corners[u] - c.corners[v]).unit() }
        }).collect();
        for (&cell, t) in self.cell.iter().zip(&out.mesh.triangles) {
            let (one, two) = c.at[cell];
            let root = if cell < c.solid.len() { Root::Face(s.normals[cell]) } else if one == two { Root::Corner } else { Root::Edge((c.corners[two] - c.corners[one]).unit()) };
            let ways = t.map(|at| root.away(c.corners[one] - out.mesh.corners[at]) * (1.0 / by));
            out.root.push(root);
            out.goal.extend(ways);
            out.normals.push((ways[0] + ways[1] + ways[2]).unit());
        }
        // around an edge that closes all that comes from the same corner goes back to one place on it, if that is about right
        let mut ends: Map<(Side, usize), Vec<usize>> = Map::default();
        for side in 0..sides { if let Root::Edge(_) = out.root[side / 3] && home[out.start(side)] != NONE { ends.entry((c.at[self.cell[side / 3]], home[out.start(side)]), Vec::new).push(side) } }
        for some in ends.values() {
            let places: Vec<V3> = some.iter().map(|&side| out.mesh.corners[out.start(side)] + out.goal[side] * by).collect();
            let middle = places.iter().fold(ZERO, |sum, &p| sum + p * (1.0 / places.len() as f64));
            if places.iter().any(|&p| (p - middle).dot(p - middle) > 2.0 * by * off) { continue }
            for &side in some { out.goal[side] = (middle - out.mesh.corners[out.start(side)]) * (1.0 / by) }
        }
        out.find_bends();
        out
    }
}
