//! Rust-GPU shader crate -> SPIR-V. Usage: skyarc-rgpu-builder <shader-crate-dir> <out-dir> [target]
use spirv_builder::{MetadataPrintout, ModuleResult, SpirvBuilder};
use std::path::PathBuf;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 3 {
        eprintln!("usage: {} <shader-crate-dir> <out-dir> [target=spirv-unknown-vulkan1.1]", args[0]);
        std::process::exit(2);
    }
    let crate_dir = PathBuf::from(&args[1]);
    let out_dir = PathBuf::from(&args[2]);
    let target = args.get(3).map(String::as_str).unwrap_or("spirv-unknown-vulkan1.1");
    std::fs::create_dir_all(&out_dir).expect("create out dir");
    let result = SpirvBuilder::new(&crate_dir, target)
        .print_metadata(MetadataPrintout::None)
        .build()
        .unwrap_or_else(|e| {
            eprintln!("rust-gpu build failed: {e:?}");
            std::process::exit(1)
        });
    let ModuleResult::SingleModule(spv) = &result.module else {
        eprintln!("unexpected multimodule result");
        std::process::exit(1)
    };
    let name = crate_dir.file_name().unwrap().to_string_lossy().replace('-', "_");
    let dst = out_dir.join(format!("{name}.spv"));
    std::fs::copy(spv, &dst).expect("copy spv");
    println!("SPV {}", dst.display());
    for ep in &result.entry_points {
        println!("ENTRY {ep}");
    }
}
