// a solid turned more and more the higher it is
use crate::*;

impl Shape {
    /// the corners turn, so there have to be enough of them. at the distance r from the axis a straight line that turns by a is off by
    /// up to r * a ** 2 / 8, and a line across, of length s, whose ends turn by a leaves a surface off by s * a / 4
    pub fn twisted(&self, angle: f64, off: f64) -> Shape {
        let Some(solid) = &self.solid else { return Shape::default() };
        if solid.mesh.triangles.is_empty() { return solid.clone().into() } // all of it was cut away
        let Box3 { low, high } = solid.around;
        let far = low.x.abs().max(high.x.abs()).hypot(low.y.abs().max(high.y.abs()));
        let most = (8.0 * off / far).sqrt(); // from one layer to the next
        let turn = angle / (high.z - low.z);
        if let Some((points, levels)) = solid.layers(off / 100.0, 4.0 * off / most) {
            let out = stacked(&points.all, &levels, turn, most);
            if !out.mesh.triangles.is_empty() { return out.into() }
        }
        let step = (4.0 * off / turn.abs()).sqrt().min(most / turn.abs());
        solid.refined(step).warped(|p| { let (s, c) = (turn * (p.z - low.z)).sin_cos(); v3(p.x * c - p.y * s, p.x * s + p.y * c, p.z) }).simplified(off / 10.0).into()
    }
}
/// the layers as one mesh, turned by `turn` for each mm above the lowest level, from one row of corners to the next by `most`.
/// each row has all points, and at a level the walls below, those above and the faces between them share one row
fn stacked(points: &[V2], levels: &[Level], turn: f64, most: f64) -> Solid {
    let (count, mut corners, mut triangles) = (points.len(), vec![], vec![]);
    for (i, level) in levels.iter().enumerate() {
        let first = corners.len(); // the row at this level
        triangles.extend(triangles_in(points, &level.up).map(|t| t.map(|v| first + v)));
        triangles.extend(triangles_in(points, &level.down).map(|t| flip(t).map(|v| first + v)));
        let high = levels.get(i + 1).map_or(0.0, |next| next.z - level.z);
        let steps = (turn.abs() * high / most).ceil().max(1.0) as usize;
        for k in 0..steps {
            let z = level.z + k as f64 / steps as f64 * high;
            let (s, c) = (turn * (z - levels[0].z)).sin_cos();
            corners.extend(points.iter().map(|p| v3(p.x * c - p.y * s, p.x * s + p.y * c, z)));
        }
        let sides: Set<Side> = level.walls.iter().flat_map(|ring| around(ring)).map(|side| (side, ())).collect();
        for (a, b) in level.walls.iter().flat_map(|ring| around(ring)) {
            if sides.contains(&(b, a)) { continue } // a wall without width
            let other = points[a].cross(points[b]) * turn > 0.0; // from b to the one above a is shorter
            for row in 0..steps {
                let (a, b) = (first + row * count + a, first + row * count + b);
                let (c, d) = (b + count, a + count);
                triangles.extend(if other { [[a, b, d], [b, c, d]] } else { [[a, b, c], [a, c, d]] });
            }
        }
    }
    Mesh { corners, triangles }.solid()
}
/// triangles between the points of these rings
fn triangles_in(points: &[V2], rings: &[Vec<usize>]) -> impl Iterator<Item = Triangle> + use<> {
    let at = rings.concat();
    triangulated(&rings.iter().map(|ring| ring.iter().map(|&i| points[i]).collect()).collect::<Vec<_>>()).into_iter().map(move |t| t.map(|i| at[i]))
}
