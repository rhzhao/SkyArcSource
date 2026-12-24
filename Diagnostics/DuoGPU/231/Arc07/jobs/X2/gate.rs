//! X2 · which path a frame may take. Pure logic, no Metal. `rustc --test gate.rs`.
//! Any doubt keeps F. The path is chosen once per frame, before the encoder opens.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Path { F, Attached, Empty, Exact, Compact }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Lib { Daylight, ClearDusk, Other }
#[derive(Clone, Debug)]
pub struct Frame<'a> {
    pub switch: &'a str,        // DUO_X2 launch argument
    pub lib: Lib,
    pub f_sha: &'a str,         // digest of the F source this X2 library was made from
    pub live_sha: &'a str,      // digest of the F source actually compiled
    pub map: bool, pub preview: bool, pub mirror: bool, pub simulator: bool,
    pub family_apple9: bool,    // F already needs it for hardware RT
    pub pipelines: u32,         // X2 pipelines ready for this pass
    pub needed: u32,            // pipelines this pass draws with
    pub sample_bytes: u32,      // MTLRenderPipelineState.imageblockSampleLength
    pub memoryless_error: bool, // latched from MTLCommandBufferError code 10, never cleared in a session
}
pub fn choose(f: &Frame) -> Path {
    let want = match f.switch { "attached" => Path::Attached, "empty" => Path::Empty, "exact" => Path::Exact, "compact" => Path::Compact, _ => return Path::F };
    let bytes = if want == Path::Compact { 24 } else { 60 };
    let ok = f.lib != Lib::Other && !f.f_sha.is_empty() && f.f_sha == f.live_sha
        && !f.map && !f.preview && !f.mirror && !f.simulator && f.family_apple9
        && f.needed > 0 && f.pipelines == f.needed
        && f.sample_bytes >= bytes && f.sample_bytes <= 128 && !f.memoryless_error;
    if ok { want } else { Path::F }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn good() -> Frame<'static> { Frame { switch: "exact", lib: Lib::Daylight, f_sha: "d9", live_sha: "d9", map: false, preview: false, mirror: false, simulator: false, family_apple9: true, pipelines: 20, needed: 20, sample_bytes: 60, memoryless_error: false } }
    #[test] fn default_is_f() { for s in ["", "off", "1", "Exact", "exact "] { assert_eq!(choose(&Frame { switch: s, ..good() }), Path::F); } }
    #[test] fn each_arm() { for (s, p) in [("attached", Path::Attached), ("empty", Path::Empty), ("exact", Path::Exact), ("compact", Path::Compact)] { assert_eq!(choose(&Frame { switch: s, ..good() }), p); } }
    #[test] fn any_doubt_is_f() {
        let bad: Vec<Box<dyn Fn(&mut Frame<'static>)>> = vec![
            Box::new(|f| f.lib = Lib::Other), Box::new(|f| f.live_sha = "00"), Box::new(|f| { f.f_sha = ""; f.live_sha = "" }),
            Box::new(|f| f.map = true), Box::new(|f| f.preview = true), Box::new(|f| f.mirror = true), Box::new(|f| f.simulator = true),
            Box::new(|f| f.family_apple9 = false), Box::new(|f| f.pipelines = 19), Box::new(|f| { f.pipelines = 0; f.needed = 0 }),
            Box::new(|f| f.sample_bytes = 0), Box::new(|f| f.sample_bytes = 59), Box::new(|f| f.sample_bytes = 129), Box::new(|f| f.memoryless_error = true)];
        for (i, b) in bad.iter().enumerate() { let mut f = good(); b(&mut f); assert_eq!(choose(&f), Path::F, "case {i}"); }
    }
}
