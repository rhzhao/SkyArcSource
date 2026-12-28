"""Run the isolated iOS lab driver tests with a local Rust toolchain."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile


def part(text, first, end):
    if text.count(first) != 1:
        raise ValueError(f"expected one source boundary {first!r}")
    start = text.index(first)
    return text[start:text.index(end, start + len(first))]


def assemble():
    here = Path(__file__).resolve().parent
    apple = here.parents[1] / "graphics/src/apple"
    pacing = (apple / "pacing.rs").read_text(encoding="utf-8")
    cadence = (apple / "cadence.rs").read_text(encoding="utf-8")
    modules = []
    for name in ("slot305", "slot_auto", "rate340", "motion_clock"):
        path = json.dumps(str(apple / (name + ".rs")), ensure_ascii=False)
        modules.append(f"#[path = {path}] mod {name};")
    pieces = {
        "MODULES": "\n".join(modules),
        "RECEIPT": part(cadence, "#[derive(Default)]\nstruct Stamp {",
                        "#[derive(Default)]\npub(super) struct Frame"),
        "TIMELINE": part(pacing, "#[repr(C)]", "// This app has one CAMetalLayer."),
        "DRIVER": part(pacing, "pub(super) struct Driver {", "#[cfg(test)]\nmod tests"),
    }
    fixture = (here / "slot_driver.rs.in").read_text(encoding="utf-8")
    for key, source in pieces.items():
        tag = "// " + key
        if fixture.count(tag) != 1:
            raise ValueError(f"bad fixture marker {tag}")
        # Select iOS paths only in the extracted code, never change rustc's target.
        fixture = fixture.replace(tag, source.replace('target_os = "ios"', 'slot_fixture_ios'))
    return fixture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="directory for retained fixture and test executable")
    parser.add_argument("--rustc", default=os.getenv("RUSTC", "rustc"))
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    work = Path(tempfile.mkdtemp(prefix="slot-driver.", dir=args.output.resolve()))
    print(work, flush=True)
    source, binary = work / "driver.rs", work / "driver"
    source.write_text(assemble(), encoding="utf-8")
    subprocess.run([args.rustc, "--edition=2021", "--test", "--cfg", "slot_fixture_ios",
                    "--cfg", 'feature="jitter-lab"', "--cfg", "skyarc_t2", str(source),
                    "-o", str(binary)], check=True, env={**os.environ, "TMPDIR": str(work)})
    subprocess.run([str(binary), "--test-threads=1"], check=True)


if __name__ == "__main__":
    main()
