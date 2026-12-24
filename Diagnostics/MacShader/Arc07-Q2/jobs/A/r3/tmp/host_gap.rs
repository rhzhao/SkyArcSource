//! What the REAL host module does with the same texts. Main thread compiles and runs it (run.sh).
//! It calls mac_period::content only: no digest list, no Metal, no pipeline, no picture.
//!   host_gap <F dir> <r2 H dir> <neg dir> <old|fixed>
//! old   = native03 module: the frozen private chain is expected to be admitted (review P1-2)
//! fixed = E1's module: every negative has to be refused
#![allow(dead_code)]
#[path = "/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/work/host5/graphics/src/apple/mac_period.rs"]
mod mac_period;
fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let [f, h, neg, mode] = &a[..] else { panic!("host_gap <F> <H> <neg> <old|fixed>") };
    assert!(mode == "old" || mode == "fixed");
    let read = |p: String| std::fs::read_to_string(&p).unwrap_or_else(|e| panic!("{p}: {e}"));
    let (day, dusk) = (read(format!("{f}/daylight.metal")), read(format!("{f}/clear_dusk.metal")));
    let cases = [
        ("good daylight", format!("{h}/daylight.metal"), 0, true),
        ("good clear_dusk", format!("{h}/clear_dusk.metal"), 1, true),
        ("private chain frozen in daylight", format!("{neg}/daylight-H-day-one-frozen.metal"), 0, mode == "old"),
        ("one live value in clear_dusk", format!("{neg}/clear_dusk-H-dusk-one-live.metal"), 1, false),
        ("both files frozen", format!("{neg}/daylight-H-both-files-frozen.metal"), 0, false),
    ];
    let mut wrong = 0;
    for (name, path, period, admit) in cases {
        let r = mac_period::content(&read(path), period, &day, &dusk);
        if r.is_ok() != admit { wrong += 1; }
        println!("{} {name}: {} {r:?}", if r.is_ok() == admit { "as expected" } else { "UNEXPECTED" }, if r.is_ok() { "admitted" } else { "refused" });
    }
    println!("mode {mode}, unexpected {wrong}");
    std::process::exit((wrong != 0) as i32);
}
