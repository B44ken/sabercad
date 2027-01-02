// balls, and what an outline goes around when it turns
use crate::*;

/// where row r of the upper half of a ball begins, counted from the pole down. each has r corners in each quarter
fn row(r: usize) -> usize { if r == 0 { 0 } else { 1 + 2 * r * (r - 1) } }

/// eight triangles, each cut into n * n, blown up to a ball. sides: of a circle around it, 4 * n
pub fn sphere(radius: f64, sides: usize) -> Solid {
    let n = sides / 4;
    let bent: Vec<f64> = (0..=n).map(|i| (FRAC_PI_2 * i as f64 / n as f64).sin()).collect();
    let (mut corners, mut triangles) = (vec![], Vec::with_capacity(2 * sides * n));
    for up in [1.0, -1.0] {
        for r in 0..if up > 0.0 { n + 1 } else { n } { for k in 0..(4 * r).max(1) {
            let i = if r == 0 { 0 } else { k % r };
            let (s, c) = (FRAC_PI_2 * (k / r.max(1)) as f64).sin_cos();
            corners.push(v3(bent[r - i] * c - bent[i] * s, bent[r - i] * s + bent[i] * c, bent[n - r] * up).unit() * radius);
        } }
        let start = if up > 0.0 { 0 } else { row(n + 1) }; // the lower half ends with the last row of the upper one
        let mut add = |a, b, c| triangles.push(if up > 0.0 { [a, b, c] } else { [b, a, c] });
        for r in 0..n { for q in 0..4 { for i in 0..=r {
            let below = if r + 1 == n { row(n) } else { start + row(r + 1) };
            let here = start + row(r);
            let (a, b) = (below + q * (r + 1) + i, below + (q * (r + 1) + i + 1) % (4 * (r + 1)));
            let c = here + (q * r + i) % (4 * r).max(1);
            add(a, b, c);
            if i < r { add(c, b, here + (q * r + i + 1) % (4 * r)) }
        } } }
    }
    Mesh { corners, triangles }.solid()
}

/// an outline with x >= 0 that turns around the z axis by so many degrees, with its y upwards. sides: of a full turn
pub fn revolved(outline: &Outline, sides: usize, angle: f64) -> Solid {
    let whole = angle >= 360.0;
    let steps = if whole { sides } else { (sides as f64 * angle / 360.0 - SHARE).ceil().max(1.0) as usize };
    let turns: Vec<(f64, f64)> = (0..if whole { steps } else { steps + 1 }).map(|k| (angle * PI / 180.0 * k as f64 / steps as f64).sin_cos()).collect();
    let (mut corners, mut triangles, mut places) = (vec![], vec![], vec![]); // places: where the row of each corner begins, and how long it is
    for p in outline.corners() {
        let first = corners.len();
        if p.x <= SAME { corners.push(v3(0.0, 0.0, p.y)) } else { corners.extend(turns.iter().map(|(s, c)| v3(p.x * c, p.x * s, p.y))) }
        places.push((first, corners.len() - first));
    }
    let at = |(first, rows): (usize, usize), k: usize| first + k % rows;
    let mut first = 0;
    for ring in &outline.rings {
        for (p, q) in around(&places[first..first + ring.len()]) { for k in 0..steps {
            if p.1 > 1 { triangles.push([at(p, k), at(p, k + 1), at(q, k + 1)]) }
            if q.1 > 1 { triangles.push([at(p, k), at(q, k + 1), at(q, k)]) }
        } }
        first += ring.len();
    }
    if !whole { for t in triangulated(&outline.rings) { triangles.push(t.map(|i| at(places[i], 0))); triangles.push(flip(t).map(|i| at(places[i], steps))) } }
    Mesh { corners, triangles }.neat()
}
