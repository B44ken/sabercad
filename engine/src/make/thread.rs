// a metric screw thread, made as its triangles right away
use crate::*;

// one pitch upwards: 1/8 crest, 5/16 falling, 1/4 root, 5/16 rising. here begins each of them
const BEGINS: [f64; 4] = [0.0, 0.125, 0.4375, 0.6875];
const DEPTH: f64 = 0.5412658773652741; // times the pitch: 5/16 * 3 ** 0.5, so that the flanks stand at 60 degrees

pub fn thread_fits(radius: f64, pitch: f64) -> Or<()> { if radius <= DEPTH * pitch { bad("this pitch is too large for so thin a thread") } else { Ok(()) } }
/// right-handed, from z = 0 up to length. four edges wind around it, where crest, root and flanks meet, with flat strips between
/// them. the edges go a bit further at first, and what is too low or too high is cut away
pub fn thread(radius: f64, pitch: f64, length: f64, off: f64) -> Mesh {
    let (root, around) = (radius - DEPTH * pitch, sides(radius, off));
    let turns = (length / pitch).ceil() as usize + 1;
    let mut t = Cutting { corners: Vec::with_capacity(4 * (turns + 1) * around + 3 * around), length, between: Map::default() };
    for row in 0..=4 * (turns + 1) {
        let r = if row % 4 < 2 { radius } else { root };
        for i in 0..around {
            let share = i as f64 / around as f64;
            let (s, c) = (TAU * share).sin_cos();
            let z = pitch * ((row / 4) as f64 - 1.0 + BEGINS[row % 4] + share);
            t.corners.push(v3(r * c, r * s, if z.abs() < SAME { 0.0 } else if (z - length).abs() < SAME { length } else { z }));
        }
    }
    let (low, high) = (t.corners.len(), t.corners.len() + 1); // the middle of both ends
    t.corners.extend([ZERO, v3(0.0, 0.0, length)]);
    let mut triangles = Vec::with_capacity(8 * turns * around);
    for row in 0..4 * turns { for i in 0..around {
        let (a, d) = (row * around + i, (row + 1) * around + i);
        let (b, c) = if i + 1 < around { (a + 1, d + 1) } else { (a + 1 + 3 * around, d + 1 + 3 * around) }; // once around it is four edges higher
        if t.corners[c].z <= 0.0 || t.corners[a].z >= length { continue }
        let mut piece = vec![b, c, d, a];
        if t.corners[a].z < 0.0 { piece = t.cut(&piece, true) }
        if t.corners[c].z > length { piece = t.cut(&piece, false) }
        for k in 2..piece.len() { triangles.push([piece[0], piece[k - 1], piece[k]]) }
        for (p, q) in crate::around(&piece) {
            let z = t.corners[p].z;
            if z == t.corners[q].z && (z == 0.0 || z == length) { triangles.push([q, p, if z == 0.0 { low } else { high }]) }
        }
    } }
    Mesh { corners: t.corners, triangles }
}
/// between: the corners made so far where a side was cut
struct Cutting { corners: Vec<V3>, length: f64, between: Map<Side, usize> }
impl Cutting {
    /// what of a piece lies above the lower end, or below the upper one
    fn cut(&mut self, piece: &[usize], lower: bool) -> Vec<usize> {
        let (corners, length, mut out) = (&mut self.corners, self.length, vec![]);
        for (a, b) in around(piece) {
            let (p, q) = (corners[a], corners[b]);
            let (one, two) = if lower { (p.z, q.z) } else { (length - p.z, length - q.z) };
            if one >= 0.0 { out.push(a) }
            if one * two < 0.0 {
                out.push(*self.between.entry((a.min(b), a.max(b)), || {
                    let there = p + (q - p) * (one / (one - two));
                    corners.push(v3(there.x, there.y, if lower { 0.0 } else { length }));
                    corners.len() - 1
                }));
            }
        }
        out
    }
}
