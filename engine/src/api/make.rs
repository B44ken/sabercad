// what Python can make, by name
use crate::*;

impl Graph {
    /// what can be made. numbers: points as three, a matrix as nine, angles in degrees
    pub fn make(&mut self, what: &str, shapes: &[usize], numbers: &[f64], text: &str, font: &[u8]) -> Or<usize> {
        let key = key_of(what, shapes, numbers, self.off);
        if let Some(&id) = key.as_ref().and_then(|key| self.known.get(key)) { return Ok(self.hold(id)) }
        let out = self.make_new(what, shapes, numbers, text, font)?;
        // only what still holds on to the shapes in the key: the number of one that is gone soon belongs to another
        if let Some(key) = key && (shapes.is_empty() || matches!(self.nodes[out].make, Make::Times { .. })) { self.know(out, key) }
        Ok(out)
    }
    fn make_new(&mut self, what: &str, shapes: &[usize], n: &[f64], text: &str, font: &[u8]) -> Or<usize> {
        let point = |at: usize| v3(n[at], n[at + 1], n[at + 2]);
        let points = |n: &[f64]| n.chunks_exact(3).map(|p| v3(p[0], p[1], p[2])).collect::<Vec<_>>();
        let a = shapes.first().copied().unwrap_or(0);
        Ok(match what {
            "precision" => { self.off = n[0]; self.hold(0) } // no new shape
            "points" => self.given(Shape { points: without_doubles(&points(n)), ..Shape::default() }),
            "line" => self.given(Shape { curves: vec![line_through(&points(n))?], ..Shape::default() }),
            "arc through" => self.made(Make::Arched(Arch::through(point(0), point(3), point(6))?.checked()?))?,
            "arc between" => self.made(Make::Arched(Arch::between(point(0), point(3), n[6], n[7])?.checked()?))?,
            "arc around" => self.made(Make::Arched(Arch::around(point(0), n[3], radians(n[4]), radians(n[5])).checked()?))?,
            "spline" => self.made(Make::Spline { points: spline_points(points(&n[1..]), n[0] != 0.0)?, closed: n[0] != 0.0 })?,
            "disc" => self.made(Make::Disc { radius: n[0] })?,
            "rectangle" => self.given(rectangle(n[0], n[1])),
            "polygon" => self.given(polygon(&points(n))?),
            "regular polygon" => self.given(circle(n[0], n[1] as usize)),
            "svg" => self.made(Make::Path { strokes: strokes_of(&n[1..]), closed: n[0] != 0.0 })?,
            "text" => self.made(Make::Text { letters: letters_of(font, text, n[0])? })?,
            "sphere" => self.made(Make::Sphere { radius: n[0] })?,
            "cone" => self.made(Make::Cone { r1: n[0], r2: n[1], h: n[2] })?,
            "thread" => { thread_fits(n[0], n[1])?; self.made(Make::Thread { radius: n[0], pitch: n[1], length: n[2] })? }
            "box" => self.given(Flat { outline: rectangle(n[0], n[1]), plane: GROUND.moved(v3(0.0, 0.0, -n[2] / 2.0)) }.column(v3(0.0, 0.0, n[2]))),
            "add" => self.add(a, shapes[1])?,
            "cut" => self.cut(a, shapes[1], How::Cut)?,
            "common" => self.cut(a, shapes[1], How::Common)?,
            "times" => self.times(a, shapes[1])?,
            "turned" => {
                let turn = Matrix { x: point(0), y: point(3), z: point(6) };
                if turn.det().abs() <= SHARE * turn.x.length() * turn.y.length() * turn.z.length() { return bad("this matrix presses everything flat") }
                self.made(Make::Placed { a, by: Placing { turn, move_by: ZERO } })?
            }
            "hull" => self.made(Make::Hull(shapes.to_vec()))?,
            "revolve" => { self.need(a, what, &[2])?; self.made(Make::Revolve { a, angle: n[0] })? }
            "twist" => { self.need(a, what, &[3])?; self.made(Make::Twist { a, angle: radians(n[0]) })? }
            "shrink" => { self.need(a, what, &[2, 3])?; self.made(Make::Shrink { a, by: n[0] })? }
            "soften" => { self.need(a, what, &[2, 3])?; self.made(Make::Soften { a, deep: n[0], by: n[0] })? }
            "soften inside" => { // times the ball first: that fills all it doesn't get into from outside
                self.need(a, what, &[3])?;
                let ball = self.made(Make::Sphere { radius: n[0] })?;
                let grown = self.made(Make::Times { a, b: ball })?;
                let out = self.made(Make::Soften { a: grown, deep: 2.0 * n[0], by: n[0] });
                self.release(grown);
                self.release(ball);
                out?
            }
            "its solid" => { let solid = self.shape(a)?.solid.clone(); self.given(Shape { solid, ..Shape::default() }) }
            "slot line" => { self.need(a, "Slot", &[1])?; self.hold(a) }
            _ => return bad(format!("there is no {what}")),
        })
    }

    fn add(&mut self, a: usize, b: usize) -> Or<usize> {
        if self.kind(b).count() == 0 { return Ok(self.hold(a)) }
        if self.kind(a).count() == 0 { return Ok(self.hold(b)) }
        // the long chain goes first, whichever way round a loop adds
        if self.go_together(a, b) && self.nodes[b].depth > self.nodes[a].depth { return self.made(Make::Add { a: b, b: a }) }
        self.made(Make::Add { a, b })
    }
    fn cut(&mut self, a: usize, b: usize, how: How) -> Or<usize> {
        let (one, two) = (self.kind(a), self.kind(b));
        if one.count() == 0 || two.count() == 0 { return Ok(self.hold(if how == How::Cut { a } else { 0 })) }
        if one.dimension() != two.dimension() || one.dimension() < 2 || one.count() > 1 || two.count() > 1 {
            return bad(format!("- and & need two solids, or two flats in the same plane, not {} and {}. flat * Line(z=5) is a solid", one.name(), two.name()));
        }
        if !self.go_together(a, b) { return bad("- and & need two flats in the same plane, and these lie in different ones") }
        self.made(Make::Cut { a, b, how })
    }
    fn times(&mut self, a: usize, b: usize) -> Or<usize> {
        for (one, two) in [(a, b), (b, a)] {
            let kind = self.kind(two);
            if kind.points && kind.count() == 1 && let [by] = self.shape(two)?.points[..] { return self.made(Make::Placed { a: one, by: shift(by) }) }
            if let (Make::Shrink { a: whole, by: deep }, Make::Sphere { radius }) = (&self.nodes[one].make, &self.nodes[two].make) && radius <= deep && self.kind(*whole).solid {
                return self.made(Make::Soften { a: *whole, deep: *deep, by: *radius });
            }
        }
        self.made(Make::Times { a, b })
    }
    /// a shape of one of these dimensions and nothing else
    fn need(&self, a: usize, name: &str, dimensions: &[usize]) -> Or<()> {
        let kind = self.kind(a);
        if kind.count() == 1 && dimensions.contains(&kind.dimension()) { return Ok(()) }
        bad(format!("{name} takes {}, not {}", dimensions.iter().map(|&one| NAMES[one]).collect::<Vec<_>>().join(" or "), kind.name()))
    }
}
/// what is often made again just the same
fn key_of(what: &str, shapes: &[usize], numbers: &[f64], off: f64) -> Option<Vec<u64>> {
    let first = match what { "disc" => 1, "line" => 2, "times" => 3, "thread" => 4, _ => return None };
    (numbers.len() <= 6).then(|| [first, off.to_bits()].into_iter().chain(shapes.iter().map(|&one| one as u64)).chain(numbers.iter().map(|x| x.to_bits())).collect())
}
fn radians(degrees: f64) -> f64 { degrees * PI / 180.0 }
