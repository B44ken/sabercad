// what Python can ask about a shape, by name
use crate::*;

impl Graph {
    pub fn ask(&mut self, what: &str, shape: usize) -> Or<Vec<u8>> {
        if what == "name" { return Ok(self.kind(shape).name().into_bytes()) }
        if what == "dimension" { return Ok(bytes(&[self.kind(shape).dimension() as f64])) }
        let shape = self.shape(shape)?;
        let around = || {
            let Box3 { low, high } = box_around(&corners_of(&shape)?);
            Ok([low, high].map(V3::as_written))
        };
        Ok(bytes(&match what {
            "volume" => vec![shape.volume()],
            "area" => vec![shape.area()],
            "triangles" => shape.solid.iter().flat_map(|solid| solid.mesh.triangles.as_flattened()).map(|&i| i as f64).collect(),
            "size" => { let [low, high] = around()?; vec![high.x - low.x, high.y - low.y, high.z - low.z, shape.volume()] }
            "box" => around()?.iter().flat_map(|p| [p.x, p.y, p.z]).collect(),
            "corners" => corners_of(&shape)?.iter().map(|p| p.as_written()).flat_map(|p| [p.x, p.y, p.z]).collect(),
            "picture" => picture(&shape),
            "printable" => { printable(&shape)?; vec![] }
            "stl" => return Ok(shape.solid.as_ref().map_or(vec![], |solid| stl(&solid.mesh))),
            _ => return bad(format!("nobody knows its {what}")),
        }))
    }
}
fn bytes(numbers: &[f64]) -> Vec<u8> { numbers.iter().flat_map(|x| x.to_le_bytes()).collect() }
fn corners_of(shape: &Shape) -> Or<Vec<V3>> { let corners = shape.corners(); if corners.is_empty() { bad("nothing is left of this shape") } else { Ok(corners) } }

/// all it takes to draw a shape: points, curves, flats, solid, each with how many there are in front. a flat: the way it faces,
/// its rings and the triangles between their corners. a solid: corners and triangles
fn picture(shape: &Shape) -> Vec<f64> {
    fn corners(out: &mut Vec<f64>, all: &[V3]) { out.push(all.len() as f64); out.extend(all.iter().map(|p| p.as_written()).flat_map(|p| [p.x, p.y, p.z])) }
    fn triangles(out: &mut Vec<f64>, all: &[Triangle]) { out.push(all.len() as f64); out.extend(all.as_flattened().iter().map(|&i| i as f64)) }
    let mut out = vec![];
    corners(&mut out, &shape.points);
    out.push(shape.curves.len() as f64);
    for curve in &shape.curves { corners(&mut out, curve) }
    out.push(shape.flats.len() as f64);
    for Flat { outline: Outline { rings }, plane } in &shape.flats {
        let up = plane.rows.z;
        out.extend([up.x, up.y, up.z, rings.len() as f64]);
        for ring in rings { corners(&mut out, &ring.iter().map(|&p| plane.in_space(p)).collect::<Vec<_>>()) }
        triangles(&mut out, &triangulated(rings));
    }
    match &shape.solid { Some(solid) => { corners(&mut out, &solid.mesh.corners); triangles(&mut out, &solid.mesh.triangles) } None => out.extend([0.0, 0.0]) }
    out
}
