#[path = "../src/lab219_build.rs"]
mod b;
use std::fs;
fn main() {
    // sha256 known vectors
    assert_eq!(b::sha256_hex(b""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    assert_eq!(b::sha256_hex(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    let a1 = std::path::Path::new("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1");
    let out = std::path::Path::new("out"); fs::create_dir_all(out).unwrap();
    for f in b::A_FILES { fs::copy(a1.join(format!("{f}.metal")), out.join(format!("{f}.metal"))).unwrap(); }
    for f in b::A_FILES { println!("A {f} {}", b::sha256_hex(&fs::read(out.join(format!("{f}.metal"))).unwrap())); }
    let hw = fs::read_to_string(out.join("hardware.metal")).unwrap();
    println!("entries={}", b::entries(&hw).len());
    assert_eq!(b::validate(hw.as_bytes(), &hw), Ok(String::new()));
    // fake bench219
    let d = std::path::Path::new("bench219");
    for x in ["G","FS","ZZ"] { fs::create_dir_all(d.join(x)).unwrap(); }
    fs::write(d.join("G/hardware.metal"), &hw).unwrap();                        // same as A: accept
    fs::write(d.join("G/daylight.metal"), hw.replace("terrain_fs(", "terrain_fx(")).unwrap(); // missing entry
    fs::write(d.join("G/clear_dusk.metal"), "").unwrap();                      // empty
    let dl = fs::read_to_string(out.join("daylight.metal")).unwrap();
    fs::write(d.join("G/nocturnal.metal"), dl.replacen("tracer.intersect(", "tracer.intersect(", 1) + "\n// tracer.intersect(\n").unwrap(); // warn
    fs::write(d.join("G/night.metal"), hw.replace("nativeRelief", "nativeX")).unwrap();
    fs::write(d.join("G/extra.metal"), "x").unwrap();
    fs::write(d.join("FS/hardware.metal"), hw.replace("[[buffer(2)]]", "[[buffer(2)]] ").replace("flight", "flight") + "relief_hit(").unwrap();
    let (t, m) = b::build(d, out, true, false);
    println!("{m}");
    println!("{t}");
    assert!(m.contains("accept G hardware") && m.contains("same-as-A"));
    assert!(m.contains("reject G daylight missing entry terrain_fs"));
    assert!(m.contains("reject G clear_dusk empty"));
    assert!(m.contains("accept G nocturnal") && m.contains("warn:tracer.intersect=6/A5"));
    assert!(m.contains("reject G night missing nativeRelief"));
    assert!(m.contains("reject G extra.metal unknown file"));
    assert!(m.contains("reject FS hardware software tracing"));
    assert!(m.contains("reject ZZ - unknown arm directory"));
    assert_eq!(t.matches("include_str!").count(), 2);
    let (t2, m2) = b::build(d, out, true, true);
    assert!(m2.starts_with("state off") && !t2.contains("include_str!"));
    let (t3, _) = b::build(d, out, false, false);
    assert!(t3.contains("\"native-off\"") && !t3.contains("include_str!"));
    fs::write("table.rs", &t).unwrap();
    println!("BUILD OK");
}
