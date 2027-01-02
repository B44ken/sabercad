// a solid as layers that are the same at every height: a hollow column with a floor has two. where outlines meet they have the
// same points, so that whatever moves the points leaves nothing open and nothing crossed
use crate::*;

type Ring = Vec<usize>;
/// points by number. what is closer together than `same` is one
pub struct Points { pub all: Vec<V2>, same: f64, cells: Map<[i64; 2], Vec<usize>> }
/// where something begins or ends: the rings around the faces that look up there, around those that look down, and those of the
/// layer above, from this level to the next
pub struct Level { pub z: f64, pub up: Vec<Ring>, pub down: Vec<Ring>, pub walls: Vec<Ring> }

impl Solid {
    /// if all its walls are upright and all else is level. same: what may be uneven, as a boolean leaves walls that lean by a hair.
    /// longest: a side of a ring
    pub fn layers(&self, same: f64, longest: f64) -> Option<(Points, Vec<Level>)> {
        let heights = self.mesh.heights(same)?;
        let mut points = Points { all: vec![], same, cells: Map::default() };
        let mut levels: Vec<Level> = (0..heights.len()).map(|i| {
            let walls = heights.get(i + 1).map_or(vec![], |next| points.numbers(&self.sliced((heights[i] + next) / 2.0).rings));
            Level { z: heights[i], up: vec![], down: vec![], walls }
        }).collect();
        let last = levels.len() - 1;
        if last > 1 {
            let order = points.from_left();
            let outlines: Vec<Outline> = levels.iter().map(|level| outline_of(points.with_all(&level.walls, &order).iter().map(|ring| ring.iter().map(|&i| points.all[i]).collect()).collect())).collect();
            for i in 1..last {
                levels[i].up = points.numbers(&outlines[i - 1].minus(&outlines[i]).rings);
                levels[i].down = points.numbers(&outlines[i].minus(&outlines[i - 1]).rings);
            }
        }
        let order = points.from_left(); // also those where two outlines cross
        for level in &mut levels { for rings in [&mut level.walls, &mut level.up, &mut level.down] { let all = points.with_all(rings, &order); *rings = points.in_pieces(&all, longest) } }
        levels[0].down = levels[0].walls.clone();
        levels[last].up = levels[last - 1].walls.clone();
        Some((points, levels))
    }
}
impl Mesh {
    /// where something begins or ends. none if there are other faces than walls and level ones
    fn heights(&self, same: f64) -> Option<Vec<f64>> {
        for &t in &self.triangles {
            let [a, b, c] = t.map(|i| self.corners[i]);
            if a.z.max(b.z).max(c.z) - a.z.min(b.z).min(c.z) <= same { continue }
            let wide = (a.x - b.x).hypot(a.y - b.y).max((b.x - c.x).hypot(b.y - c.y)).max((c.x - a.x).hypot(c.y - a.y));
            if self.across(t).z.abs() > same * wide { return None }
        }
        let mut all: Vec<f64> = self.corners.iter().map(|p| p.z).collect();
        all.sort_by(f64::total_cmp);
        let mut out: Vec<f64> = vec![];
        for z in all { if out.last().is_none_or(|last| z - last > same) { out.push(z) } }
        Some(out)
    }
}
/// a cut through triangles has corners in the middle of a side
fn without_straight(ring: &[V2]) -> Vec<V2> {
    let mut out: Vec<V2> = vec![];
    for (p, next) in around(ring) {
        let before = out.last().copied().unwrap_or(ring[ring.len() - 1]);
        let way = next - before;
        if (p - before).cross(way).abs() > SAME * way.length() { out.push(p) }
    }
    out
}
impl Points {
    fn cell(&self, x: f64) -> i64 { (x / (8.0 * self.same)).floor() as i64 }
    fn number(&mut self, at: V2) -> usize {
        for x in self.cell(at.x - self.same)..=self.cell(at.x + self.same) { for y in self.cell(at.y - self.same)..=self.cell(at.y + self.same) {
            if let Some(&one) = self.cells.get(&[x, y]).into_iter().flatten().find(|&&one| (self.all[one] - at).length() <= self.same) { return one }
        } }
        let here = [self.cell(at.x), self.cell(at.y)];
        self.cells.entry(here, Vec::new).push(self.all.len());
        self.all.push(at);
        self.all.len() - 1
    }
    fn numbers(&mut self, rings: &[Vec<V2>]) -> Vec<Ring> { rings.iter().map(|ring| without_straight(ring).into_iter().map(|at| self.number(at)).collect()).collect() }
    fn from_left(&self) -> Vec<usize> {
        let mut out: Vec<usize> = (0..self.all.len()).collect();
        out.sort_by(|&a, &b| by(self.all[a].x, self.all[b].x));
        out
    }
    /// rings with every point that lies on one of their sides. order: the points from left to right
    fn with_all(&self, rings: &[Ring], order: &[usize]) -> Vec<Ring> {
        rings.iter().map(|ring| {
            let mut out = vec![];
            for (a, b) in around(ring) {
                if a == b { continue }
                out.push(a);
                let (from, to) = (self.all[a], self.all[b]);
                let way = to - from;
                let (left, right) = (from.x.min(to.x) - self.same, from.x.max(to.x) + self.same);
                let first = order.partition_point(|&i| self.all[i].x < left);
                let mut on: Vec<(f64, usize)> = vec![];
                for &one in order[first..].iter().take_while(|&&i| self.all[i].x <= right) {
                    let there = self.all[one] - from;
                    let share = there.dot(way) / way.dot(way);
                    if one != a && one != b && share > 0.0 && share < 1.0 && there.cross(way).abs() <= self.same * way.length() { on.push((share, one)) }
                }
                on.sort_by(|a, b| a.0.total_cmp(&b.0));
                out.extend(on.iter().map(|one| one.1));
            }
            out
        }).collect()
    }
    /// no side longer than this. the same points for a side whichever way it goes
    fn in_pieces(&mut self, rings: &[Ring], longest: f64) -> Vec<Ring> {
        rings.iter().map(|ring| {
            let mut out = vec![];
            for (a, b) in around(ring) {
                let (from, to) = (self.all[a.min(b)], self.all[a.max(b)]);
                let parts = ((to - from).length() / longest).ceil().max(1.0) as usize;
                out.push(a);
                for k in 1..parts { out.push(self.number(from + (to - from) * (if a < b { k } else { parts - k } as f64 / parts as f64))) }
            }
            out
        }).collect()
    }
}
