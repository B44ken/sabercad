// a solid times one without dents
use crate::*;
use std::sync::Arc;

/// a solid without dents, or a flat, that slides along the outside of another solid. to: its corners. seen: these, turned by a
/// hair, so that none of its faces lies along a face or an edge of the other one
struct Slider { to: Vec<V3>, seen: Mesh, normals: Vec<V3>, twins: Vec<usize> }

impl Slider {
    fn of(corners: &[V3]) -> Slider {
        let (mut hull, mut up) = (hull_of(corners.iter().copied()), ZERO);
        if hull.mesh.triangles.is_empty() { // a flat gets a top and a bottom in its middle, which count as the middle
            let size = corners.iter().fold(0.0, |most: f64, p| most.max(p.length()));
            for p in corners { for &q in corners { if p.cross(q).length() > up.length() { up = p.cross(q) } } }
            up = up.unit() * (size * 1e-4);
            hull = hull_of(corners.iter().copied().chain([up, -up]));
        }
        let hair = v3(3.1e-6, 4.7e-6, 8.3e-6);
        let Solid { mesh, twins, .. } = hull;
        let seen = Mesh { corners: mesh.corners.iter().map(|&p| p + hair.cross(p)).collect(), triangles: mesh.triangles };
        Slider { to: mesh.corners.iter().map(|&p| if p.dot(up).abs() > up.dot(up) / 2.0 { ZERO } else { p }).collect(), normals: seen.triangles.iter().map(|&t| seen.across(t)).collect(), seen, twins }
    }
    /// the corner that is furthest out this way
    fn furthest(&self, way: V3) -> usize {
        let (mut best, mut most) = (0, -1.0);
        for (i, p) in self.seen.corners.iter().enumerate() { let far = p.dot(way); if far > most { best = i; most = far } }
        best
    }
    /// its corners from one to another, around an edge that goes this way
    fn path(&self, along: V3, from: usize, to: usize) -> Vec<usize> {
        let mut next = vec![NONE; self.to.len()];
        let ahead: Vec<bool> = self.normals.iter().map(|normal| normal.dot(along) > 0.0).collect();
        for (side, twin) in self.twins.iter().enumerate() { if ahead[side / 3] && !ahead[twin / 3] { next[self.seen.start(side)] = self.seen.end(side) } }
        let (mut out, mut at) = (vec![from], from);
        while at != to {
            at = next[at];
            if at == NONE || out.len() > next.len() { return vec![from, to] }
            out.push(at);
        }
        out
    }
}
/// the corner of the solid with the middle of the other one on corner v
fn over(c: &mut Cells, known: &mut Map<Side, usize>, b: &Slider, v: usize, k: usize) -> usize { if b.to[k] == ZERO { v } else { *known.entry((v, k), || c.corner(v, b.to[k])) } }

/// a solid times what is without dents around some corners. every triangle slides to the corner that is furthest out for it, so most
/// go side by side with their neighbors. where these go further apart, an edge gets a wedge and a corner a piece of the other solid
pub fn times_convex(a: &Arc<Solid>, corners: &[V3]) -> Arc<Solid> {
    let middle = corners.iter().fold(ZERO, |sum, &p| sum + p * (1.0 / corners.len() as f64)).on_grid();
    let b = Slider::of(&corners.iter().map(|&p| p - middle).collect::<Vec<_>>());
    let s = surface_of(Arc::unwrap_or_clone(a.placed(&shift(middle))), SAME);
    let (mut c, mut known) = (Cells::around(&s.mesh), Map::default());
    let goes: Vec<usize> = s.normals.iter().map(|&normal| b.furthest(normal)).collect();
    for (&t, &k) in s.mesh.triangles.iter().zip(&goes) { let to = t.map(|v| over(&mut c, &mut known, &b, v, k)); c.prism(t, to) }
    let (mut apart, mut ways) = (vec![], vec![None; s.mesh.corners.len()]); // ways: of all edges around a corner that opens
    for side in 0..s.twin.len() {
        let (v, u, one, two) = (s.start(side), s.end(side), side / 3, s.twin[side] / 3);
        if v > u || goes[one] == goes[two] { continue }
        let beside = s.way(side).cross(s.normals[one] + s.normals[two]);
        if (b.to[goes[two]] - b.to[goes[one]]).dot(beside) <= 0.0 { apart.extend([one, two]); continue }
        let path = b.path(s.way(side), goes[one], goes[two]);
        let [near, far] = [v, u].map(|v| path.iter().map(|&k| over(&mut c, &mut known, &b, v, k)).collect::<Vec<_>>());
        c.wedge(v, u, &near, &far);
        ways[v] = Some(vec![]);
        ways[u] = Some(vec![]);
    }
    for side in 0..s.twin.len() { if let Some(ways) = &mut ways[s.start(side)] { ways.push(s.way(side)) } }
    for (v, ways) in ways.iter().enumerate() {
        let Some(ways) = ways else { continue };
        for (&normal, t) in b.normals.iter().zip(&b.seen.triangles) { if ways.iter().all(|way| way.dot(normal) <= 0.0) { let tip = t.map(|k| over(&mut c, &mut known, &b, v, k)); c.tip(v, tip) } }
    }
    Arc::new(c.together(&apart, 0.0))
}
