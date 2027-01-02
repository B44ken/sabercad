// the smallest solid without dents around some corners
use crate::*;

/// it starts as four corners and grows. sides: the corner where each side of a triangle begins. above: for each triangle the first of
/// the corners that it has below the outside, next: another one of the same triangle
/// planes: of each triangle a corner, twice its area along the way out, and what is too little to be sure
struct Hull { corners: Vec<V3>, planes: Vec<(V3, V3, f64)>, sides: Vec<usize>, twins: Vec<usize>, gone: Vec<bool>, above: Vec<usize>, next: Vec<usize> }

impl Hull {
    #[inline] fn height(&self, t: usize, p: usize) -> f64 {
        let ((at, across, slack), p) = (self.planes[t], self.corners[p]);
        let (far, way) = (across.dot(p - at), p - at);
        if far * far > slack * way.dot(way) { return far * (GRID * GRID * GRID) }
        let [a, b, c] = [0, 1, 2].map(|k| self.corners[self.sides[3 * t + k]]);
        volume_of(a, b, c, p)
    }
    fn add(&mut self, a: usize, b: usize, c: usize) {
        self.sides.extend([a, b, c]);
        let (p, q) = (self.corners[b] - self.corners[a], self.corners[c] - self.corners[a]);
        self.planes.push((self.corners[a], p.cross(q), 1e-12 * p.dot(p) * q.dot(q)));
        self.twins.extend([NONE; 3]);
        self.gone.push(false);
        self.above.push(NONE);
    }
    /// a corner goes to one of the triangles from `first` on that it lies above, or nowhere: then it is inside
    fn sort_in(&mut self, p: usize, first: usize) {
        if let Some(t) = (first..self.gone.len()).find(|&t| self.height(t, p) > 0.0) { self.next[p] = self.above[t]; self.above[t] = p }
    }
    /// four corners far from each other, the last one below the others. none if there is no such one
    fn start(&self) -> Option<[usize; 4]> {
        let p = &self.corners;
        let furthest = |far: &dyn Fn(V3) -> f64| { let (mut best, mut most) = (NONE, 0.0); for i in 0..p.len() { let far = far(p[i]); if far > most { most = far; best = i } } (best != NONE).then_some(best) };
        let a = (1..p.len()).fold(0, |a, i| if p[i].x < p[a].x { i } else { a });
        let b = furthest(&|q| (q - p[a]).length())?;
        let c = furthest(&|q| (p[b] - p[a]).cross(q - p[a]).length())?;
        let d = furthest(&|q| volume_of(p[a], p[b], p[c], q).abs())?;
        Some(if volume_of(p[a], p[b], p[c], p[d]) > 0.0 { [a, c, b, d] } else { [a, b, c, d] })
    }
}
/// nothing if all of them lie in one plane
pub fn hull_of(corners: impl IntoIterator<Item = V3>) -> Solid {
    let corners: Vec<V3> = corners.into_iter().map(|p| p.on_grid()).collect();
    let mut h = Hull { next: vec![NONE; corners.len()], corners, planes: vec![], sides: vec![], twins: vec![], gone: vec![], above: vec![] };
    let Some([a, b, c, d]) = h.start() else { return Solid::default() };
    h.add(a, b, c);
    h.add(a, d, b);
    h.add(b, d, c);
    h.add(c, d, a);
    h.twins = vec![5, 8, 11, 10, 6, 0, 4, 9, 1, 7, 3, 2];
    for p in 0..h.corners.len() { h.sort_in(p, 0) }
    let mut first = vec![NONE; h.corners.len()]; // the new triangle on the side that begins at a corner
    let mut t = 0;
    while t < h.gone.len() {
        if h.gone[t] || h.above[t] == NONE { t += 1; continue }
        let (mut p, mut most, mut one) = (NONE, 0.0, h.above[t]);
        while one != NONE { let high = h.height(t, one); if high > most { most = high; p = one } one = h.next[one] }
        // all triangles that are seen from there go, and new ones go from there to where they end
        let mut seen = vec![t];
        h.gone[t] = true;
        let (mut at, new) = (0, h.gone.len());
        while at < seen.len() {
            for side in 3 * seen[at]..3 * seen[at] + 3 {
                let other = h.twins[side] / 3;
                if !h.gone[other] && h.height(other, p) > 0.0 { h.gone[other] = true; seen.push(other) }
            }
            at += 1;
        }
        for side in seen.iter().flat_map(|&one| 3 * one..3 * one + 3) {
            let other = h.twins[side];
            if h.gone[other / 3] { continue }
            let from = h.sides[side];
            first[from] = h.gone.len();
            h.twins[other] = h.sides.len();
            h.add(from, h.sides[next_side(side)], p);
            let count = h.sides.len();
            h.twins[count - 3] = other;
        }
        for one in new..h.gone.len() {
            let beside = first[h.sides[3 * one + 1]];
            h.twins[3 * one + 1] = 3 * beside + 2;
            h.twins[3 * beside + 2] = 3 * one + 1;
        }
        for one in seen {
            let mut point = h.above[one];
            while point != NONE { let next = h.next[point]; if point != p { h.sort_in(point, new) } point = next }
        }
    }
    let triangles = h.sides.as_chunks::<3>().0.iter().zip(&h.gone).filter(|one| !one.1).map(|one| *one.0).collect();
    Mesh { corners: h.corners, triangles }.neat()
}
