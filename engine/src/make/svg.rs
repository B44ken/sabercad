// outlines and curves from the path of an SVG file
use crate::*;

/// a part of an SVG path: where it starts, and lines, curves and arcs from there
pub struct Stroke { start: V2, bends: Vec<Bend> }
enum Bend { Bezier(Vec<V2>), Arc { radii: V2, turn: f64, large: bool, sweep: bool, to: V2 } }

pub fn strokes_of(mut n: &[f64]) -> Vec<Stroke> {
    let mut out: Vec<Stroke> = vec![];
    while let [kind, rest @ ..] = n {
        let kind = *kind as usize;
        let used = match kind { 0 => 2, 4 => 7, _ => 2 * kind };
        let bend = match (kind, &rest[..used]) {
            (0, one) => { out.push(Stroke { start: v2(one[0], one[1]), bends: vec![] }); None }
            (4, one) => Some(Bend::Arc { radii: v2(one[0].abs(), one[1].abs()), turn: one[2], large: one[3] != 0.0, sweep: one[4] != 0.0, to: v2(one[5], one[6]) }),
            (_, some) => Some(Bend::Bezier(some.chunks(2).map(|p| v2(p[0], p[1])).collect())),
        };
        if let Some(stroke) = out.last_mut() { stroke.bends.extend(bend) }
        n = &rest[used..];
    }
    out
}

// curves are first worked out this much closer than needed, then thinned, which may use the rest
const CLOSE: f64 = 0.05;

/// y goes down in SVG and up here
pub fn drawn_path(strokes: &[Stroke], closed: bool, off: f64) -> Or<Shape> {
    let mut curves = vec![];
    for stroke in strokes {
        let mut points = vec![stroke.start];
        for bend in &stroke.bends { let start = points[points.len() - 1]; points.extend(bend.points(start, off)) }
        if points.iter().any(|&p| (p - points[0]).length() > SAME) { curves.push(line_through(&points.iter().map(|p| v3(p.x, -p.y, 0.0)).collect::<Vec<_>>())?) }
    }
    if !closed { return Ok(Shape { curves, ..Shape::default() }) }
    let outline = outline_of(curves.iter().map(|curve| curve.iter().map(|p| v2(p.x, p.y)).collect()).collect());
    if outline.area() < SAME * SAME { return bad("this SVG path is closed but has no area") }
    Ok(outline.into())
}
impl Bend {
    /// the points after the first
    fn points(&self, start: V2, off: f64) -> Vec<V2> {
        match self { Bend::Bezier(control) => bezier(start, control, off), &Bend::Arc { radii, turn, large, sweep, to } => svg_arc(start, radii, turn, large, sweep, to, off) }
    }
}
fn bezier(start: V2, control: &[V2], off: f64) -> Vec<V2> {
    if control.len() == 1 { return control.to_vec() }
    let p = [&[start], control].concat();
    let bend = p.windows(3).fold(0.0, |most: f64, p| most.max((p[2] - p[1] * 2.0 + p[0]).length()));
    let count = (bend * (control.len() * (control.len() - 1)) as f64 / 8.0 / (off * CLOSE)).sqrt().ceil().max(1.0);
    let dense: Vec<V2> = (0..=count as usize).map(|i| {
        let (t, mut left) = (i as f64 / count, p.clone());
        while left.len() > 1 { left = left.windows(2).map(|two| two[0] * (1.0 - t) + two[1] * t).collect() } // de Casteljau
        left[0]
    }).collect();
    thinned(&dense, off - off * CLOSE)
}
/// worked out as in the SVG standard, appendix B.2
fn svg_arc(a: V2, radii: V2, turn: f64, large: bool, sweep: bool, b: V2, off: f64) -> Vec<V2> {
    if radii.x == 0.0 || radii.y == 0.0 { return vec![b] }
    if a == b { return vec![] }
    let (s, c) = (turn * PI / 180.0).sin_cos();
    let half = (a - b) * 0.5;
    let mut p = v2(half.dot(v2(c, s)) / radii.x, half.dot(v2(-s, c)) / radii.y);
    let grow = p.length().max(1.0); // too small to reach: they are made larger
    p = p * (1.0 / grow);
    let side = (1.0 / p.dot(p) - 1.0).max(0.0).sqrt() * if large == sweep { -1.0 } else { 1.0 };
    let center = v2(side * p.y, -side * p.x);
    let start = (p.y - center.y).atan2(p.x - center.x);
    let end = (-p.y - center.y).atan2(-p.x - center.x);
    let angle = (end - start).rem_euclid(TAU) - if sweep { 0.0 } else { TAU };
    let count = (angle.abs() / (8.0 * off * CLOSE / radii.x.max(radii.y) / grow).sqrt()).ceil().max(1.0);
    let between = (1..count as usize).map(|i| {
        let (y, x) = (start + angle * i as f64 / count).sin_cos();
        let (u, v) = (radii.x * grow * (center.x + x), radii.y * grow * (center.y + y));
        (a + b) * 0.5 + v2(u * c - v * s, u * s + v * c)
    });
    thinned(&std::iter::once(a).chain(between).chain([b]).collect::<Vec<_>>(), off - off * CLOSE)
}

/// as few of these points as keep all of them this close to the line through those, without the first
fn thinned(dense: &[V2], off: f64) -> Vec<V2> {
    let (mut out, mut at) = (vec![], 0);
    while at + 1 < dense.len() {
        // low reaches, high does not
        let (mut low, mut high, mut step) = (at + 1, dense.len(), 1);
        while low + step < high && reaches(dense, at, low + step, off) { low += step; step *= 2 }
        high = high.min(low + step);
        while high - low > 1 { let middle = (low + high) / 2; if reaches(dense, at, middle, off) { low = middle } else { high = middle } }
        out.push(dense[low]);
        at = low;
    }
    out
}
fn reaches(dense: &[V2], from: usize, to: usize, off: f64) -> bool {
    let way = dense[to] - dense[from];
    dense[from..to].iter().all(|&p| { let rest = p - dense[from]; (rest - way * (rest.dot(way) / way.dot(way).max(TINY)).clamp(0.0, 1.0)).length() <= off })
}
