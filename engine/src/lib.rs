//! saber's engine: it holds all shapes and does all the work. Python knows a shape only by its number
use std::f64::consts::{FRAC_PI_2, PI, TAU};

/// each folder has files that see everything of all others
macro_rules! all_of { ($($folder:ident: $($file:ident)*;)*) => { $(mod $folder { $(pub mod $file;)* } #[allow(unused_imports)] use $folder::{$($file::*),*};)* } }
all_of! {
    base: basics exact map matrix meeting mesh threads;
    flat: arranged outline plane triangles;
    solid: boolean columns faces fairer hull outermost round simplify solid;
    change: cells grown hull layers product push pushed revolve shrink skin slide surface twist;
    make: curves font polygon svg text thread tube;
    graph: chains drawing graph shape;
    api: ask calls make output;
}
