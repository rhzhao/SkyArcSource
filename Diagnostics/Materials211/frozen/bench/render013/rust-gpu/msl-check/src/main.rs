//! Compile-only MSL check through the same runtime path production uses
//! (MTLDevice newLibraryWithSource, graphics/src/apple/pipeline.rs). No pipelines, no dispatch, no draw.
//! Usage: skyarc-msl-check <file.metal> <entry> [more files/entries as pairs...]
use metal::{CompileOptions, Device, MTLLanguageVersion};

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.is_empty() || args.len() % 2 != 0 {
        eprintln!("usage: skyarc-msl-check <file.metal> <entry> [...]");
        std::process::exit(2);
    }
    let dev = Device::system_default().expect("no Metal device");
    let opt = CompileOptions::new();
    opt.set_language_version(MTLLanguageVersion::V3_0);
    let mut fail = 0;
    for pair in args.chunks(2) {
        let src = std::fs::read_to_string(&pair[0]).expect("read msl");
        match dev.new_library_with_source(&src, &opt) {
            Ok(lib) => {
                let names = lib.function_names();
                if lib.get_function(&pair[1], None).is_ok() {
                    println!("PASS {} entry={} functions={:?}", pair[0], pair[1], names);
                } else {
                    println!("FAIL {} entry {} missing; functions={:?}", pair[0], pair[1], names);
                    fail += 1;
                }
            }
            Err(e) => {
                println!("FAIL {} compile: {}", pair[0], e);
                fail += 1;
            }
        }
    }
    println!("device={} msl=3.0", dev.name());
    std::process::exit(if fail == 0 { 0 } else { 1 });
}
