// a smooth curve times a ball
use crate::*;

/// a smooth curve times a ball, as one mesh: rings along the curve and half a ball at each end. all of this happens where the
/// ball still has radius 1. none if the tube would touch itself or the curve has corners
pub fn tube(line: &[V3], ball: &Ball, off: f64) -> Option<Mesh> {
    let back = ball.matrix.inverse();
    let curve: Vec<V3> = line.iter().map(|&p| (p + ball.center).at(&back)).collect();
    let last = curve.len() - 1;
    let ways: Vec<V3> = curve.windows(2).map(|two| (two[1] - two[0]).unit()).collect();
    let closed = (curve[0] - curve[last]).length() < SAME;
    let mut along = vec![];
    for i in 0..=last {
        let before = if i > 0 { ways[i - 1] } else if closed { ways[last - 1] } else { ways[0] };
        let after = if i < last { ways[i] } else if closed { ways[0] } else { ways[last - 1] };
        if before.dot(after) < (TAU / FEWEST).cos() - SHARE { return None } // a larger turn than in a circle is a corner
        along.push((before + after).unit());
    }
    if comes_near_itself(&curve, closed) { return None }

    let count = sides(ball.matrix.stretch(), off);
    let xs = carried(&along, closed);
    let circle: Vec<(f64, f64)> = (0..count).map(|i| (TAU * i as f64 / count as f64).sin_cos()).collect();
    // out from the curve, for each corner of each ring
    let out: Vec<Vec<V3>> = xs.iter().zip(&along).map(|(&x, along)| circle.iter().map(|&(s, c)| x * c + along.cross(x) * s).collect()).collect();
    for i in 0..last { for k in 0..count { if (curve[i + 1] + out[i + 1][k] - (curve[i] + out[i][k])).dot(ways[i]) <= 0.0 { return None } } } // inside a bend
    let mut corners = vec![];
    let caps = if closed { 0 } else { count / 4 - 1 };
    for &(s, c) in circle[1..=caps].iter().rev() { corners.extend(out[0].iter().map(|&o| curve[0] - along[0] * s + o * c)) }
    for i in 0..if closed { last } else { last + 1 } { corners.extend(out[i].iter().map(|&o| curve[i] + o)) }
    for &(s, c) in &circle[1..=caps] { corners.extend(out[last].iter().map(|&o| curve[last] + along[last] * s + o * c)) }
    let rings = corners.len() / count;
    let mut triangles = vec![];
    for i in 0..if closed { rings } else { rings - 1 } {
        let (low, high) = (i * count, (i + 1) % rings * count);
        for k in 0..count { let next = (k + 1) % count; triangles.extend([[low + k, low + next, high + next], [low + k, high + next, high + k]]) }
    }
    if !closed {
        let top = (rings - 1) * count;
        for k in 0..count { let next = (k + 1) % count; triangles.extend([[rings * count, next, k], [rings * count + 1, top + k, top + next]]) }
        corners.extend([curve[0] - along[0], curve[last] + along[last]]);
    }
    if ball.matrix.det() < 0.0 { for t in &mut triangles { *t = flip(*t) } }
    Some(Mesh { corners: corners.iter().map(|p| p.at(&ball.matrix)).collect(), triangles })
}

/// whether two places, more than half a turn of the tightest bend apart along the curve, are closer than two radii
fn comes_near_itself(curve: &[V3], closed: bool) -> bool {
    let (mut places, mut length) = (vec![], 0.0); // so that no step is longer than 1
    for two in curve.windows(2) {
        let way = two[1] - two[0];
        let steps = way.length().ceil();
        for k in 0..steps as usize { let t = k as f64 / steps; places.push((length + t * way.length(), two[0] + way * t)) }
        length += way.length();
    }
    places.push((length, curve[curve.len() - 1]));
    places.iter().enumerate().any(|(i, one)| places[i + 1..].iter().any(|two| {
        let (apart, way) = (two.0 - one.0, two.1 - one.1);
        way.dot(way) < 5.0 && if closed { apart.min(length - apart) } else { apart } > PI // 2 ** 2, and 1 for the steps
    }))
}
/// a direction square to the curve at each of its points, that turns with it and not around it
fn carried(along: &[V3], closed: bool) -> Vec<V3> {
    let mut xs = vec![frame(along[0]).x];
    for (i, two) in along.windows(2).enumerate() {
        let (x, before, after) = (xs[i], two[0], two[1]);
        xs.push((x - (before + after) * (x.dot(after) / (1.0 + before.dot(after)))).unit());
    }
    if !closed { return xs }
    // it may come back turned: every ring takes its share of that
    let last = xs.len() - 1;
    let turn = -xs[last].dot(along[0].cross(xs[0])).atan2(xs[last].dot(xs[0]));
    for (i, x) in xs.iter_mut().enumerate() { let (s, c) = (turn * i as f64 / last as f64).sin_cos(); *x = *x * c + along[i].cross(*x) * s }
    xs
}
