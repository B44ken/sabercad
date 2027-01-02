// draws a node of the graph: when something needs it, with curves as fine as its final size asks for
use crate::*;
use Make::*;

impl Graph {
    /// the shape itself, worked out
    pub fn shape(&mut self, id: usize) -> Or<std::sync::Arc<Shape>> { self.draw(id, 1.0)?; Ok(self.drawn(id, 1.0).shape.clone()) }
    /// what it is made from first. by hand and not by recursion, as a loop can make thousands of steps
    fn draw(&mut self, id: usize, larger: f64) -> Or<()> {
        let mut todo = vec![(id, larger)];
        while let Some(&(id, larger)) = todo.last() {
            if !self.is_drawn(id, larger) {
                let count = todo.len();
                todo.extend(self.needed(id, larger).into_iter().filter(|one| !self.is_drawn(one.0, one.1)));
                if todo.len() > count { continue }
                let shape = self.worked_out(id, larger)?.into();
                let fine = self.fine_up_to(id, larger);
                self.nodes[id].drawn.push(Drawn { larger, fine, shape });
                if !self.nodes[id].round { self.forget_make(id) }
            }
            todo.pop();
        }
        Ok(())
    }
    fn drawn_at(&self, id: usize, larger: f64) -> Option<&Drawn> { self.nodes[id].drawn.iter().find(|one| one.larger <= larger && larger <= one.fine) }
    pub fn is_drawn(&self, id: usize, larger: f64) -> bool { self.drawn_at(id, larger).is_some() }
    pub fn drawn(&self, id: usize, larger: f64) -> &Drawn { self.drawn_at(id, larger).expect("it is drawn") }
    /// for how much larger a shape is drawn when what it is part of gets this much larger
    pub fn fine(&self, id: usize, larger: f64) -> f64 { if self.nodes[id].round && larger > 1.0 + SHARE { larger } else { 1.0 } }

    /// how much larger it can get before one of the circles in it needs more sides
    fn fine_up_to(&self, id: usize, larger: f64) -> f64 {
        let node = &self.nodes[id];
        let circle = |radius| fine_up_to(radius, node.off, larger);
        let own = match &node.make {
            Disc { radius } | Sphere { radius } | Thread { radius, .. } => circle(*radius),
            Arched(arch) => circle(arch.x.length()),
            Cone { r1, r2, .. } => circle(r1.max(*r2)),
            &Times { a, b } if [a, b].iter().any(|&one| self.kind(one).curves) && [a, b].iter().any(|&one| self.kind(one).solid) => larger,
            Given | Add { .. } | Cut { .. } | Placed { .. } | Hull(_) | Times { .. } => f64::INFINITY,
            _ => larger,
        };
        let parts = self.needed(id, larger).into_iter().filter(|one| self.nodes[one.0].round);
        parts.fold(own, |out, (part, much)| out.min(self.drawn(part, much).fine * larger / much)).max(larger)
    }
}

/// a shape made from others that are drawn already, at most this much off
pub fn drawn_from(make: &Make, args: &[&Shape], off: f64) -> Or<Shape> {
    Ok(match *make {
        Disc { radius } => circle(radius, sides(radius, off)).into(),
        // lies up to 8/3 as deep as a circle: 1.6 ~ sqrt(8/3) more sides
        Sphere { radius } => Shape { ball: Some(Ball { matrix: IDENTITY.scaled(radius), center: ZERO }), ..sphere(radius, 4 * (0.4 * sides(radius, off) as f64).ceil() as usize).into() },
        Cone { r1, r2, h } => cone(r1, r2, h, sides(r1.max(r2), off)).into(),
        Thread { radius, pitch, length } => thread(radius, pitch, length, off).solid().into(),
        Arched(arch) => Shape { curves: vec![arch.points(off)], ..Shape::default() },
        Spline { ref points, closed } => Shape { curves: vec![spline_through(points, closed, off)], ..Shape::default() },
        Path { ref strokes, closed } => drawn_path(strokes, closed, off)?,
        Text { ref letters } => text_outline(letters, off).into(),
        Add { .. } => {
            let (a, b) = (args[0], args[1]);
            gathered(&[&a.points[..], &b.points].concat(), [&a.curves[..], &b.curves].concat(), &[&a.flats[..], &b.flats].concat(), &[a.clone(), b.clone()])
        }
        Times { .. } => product(args[0], args[1], off),
        Placed { by, .. } => args[0].placed(&by),
        Hull(_) => hull_shape(args)?,
        Revolve { angle, .. } => revolved_shape(args[0], angle, off)?,
        Twist { angle, .. } => args[0].twisted(angle, off),
        Shrink { by, .. } => args[0].shrunk_times(by, 0.0, off)?,
        Soften { deep, by, .. } => args[0].shrunk_times(deep, by, off)?,
        Given | Cut { .. } => Shape::default(), // these are never drawn from here
    })
}
/// two circles with as many corners each, or one and a point, and what lies between
fn cone(r1: f64, r2: f64, h: f64, around: usize) -> Solid {
    hull_of([(r1, 0.0), (r2, h)].into_iter().flat_map(|(r, z)| if r == 0.0 { vec![v3(0.0, 0.0, z)] } else { circle(r, around).corners().map(|p| v3(p.x, p.y, z)).collect() }))
}
