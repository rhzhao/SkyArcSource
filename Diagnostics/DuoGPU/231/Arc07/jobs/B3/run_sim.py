#!/usr/bin/env python3
"""Compile and run standalone B3 CPU geometry/SIMD simulator inside D/jobs/B3."""
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = HERE / "tmp"
TMP.mkdir(exist_ok=True)
env = os.environ.copy()
env["TMPDIR"] = str(TMP)
env["PYTHONDONTWRITEBYTECODE"] = "1"

tool = Path("/Volumes/SkyArcStorage/Library/SkyArc/Rust")
rust = tool / "rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc"
bld = tool / "target/release/build"
libs = {
    "glam": "a9b74585eb23c0a3",
    "flate2": "21e91b89807056fe",
    "bytemuck": "65172d6a0498580e",
}
args = [
    str(rust),
    "--edition=2021",
    "-O",
    "-Adead_code",
    "-Aunused_variables",
    str(HERE / "b3_geom_simd_sim.rs"),
    "-o",
    str(HERE / "b3_geom_simd_sim"),
]
for key, h in libs.items():
    rlib = bld / key / h / "out" / f"lib{key}-{h}.rlib"
    args += ["--extern", f"{key}={rlib}"]
for name in ("bytemuck_derive", "miniz_oxide", "adler2", "simd-adler32", "crc32fast", "cfg-if"):
    for d in sorted((bld / name).glob("*/out")):
        args += ["-L", f"dependency={d}"]

subprocess.run(args, cwd=HERE, env=env, check=True)
subprocess.run([str(HERE / "b3_geom_simd_sim")], cwd=HERE, env=env, check=True)
