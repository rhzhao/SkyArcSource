#!/usr/bin/env python3
"""Offline physics regression. Source tools/rust-env.sh in the project root first."""
import argparse
import csv
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/rust160"
EXAMPLE = Path("apps/sky-replay/examples/flow_audit.rs")
TARGET = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target")).resolve()


def cargo(command, *args, root=ROOT, target=TARGET):
    subprocess.run(
        ["cargo", command, "--locked", "--offline", "--release", *args],
        cwd=root, env=dict(os.environ, CARGO_TARGET_DIR=str(target)), check=True,
    )


def verify(tmp):
    cargo("test", "-p", "sky-aero")
    cargo("test", "--manifest-path", "crates/sky-aero-sys/Cargo.toml")
    cargo("build", "-p", "sky-replay")
    deps = subprocess.check_output(
        ["cargo", "tree", "--locked", "--offline", "-e", "normal,build", "-p", "sky-arc"],
        cwd=ROOT, text=True,
    )
    if "sky-aero-sys" in deps:
        raise RuntimeError("C17 oracle leaked into game dependencies")
    out = tmp / "trace"
    subprocess.run([TARGET / "release/sky-replay", ROOT / "fixtures/inputs", out], check=True)
    with (REPORT / "replays.csv").open() as f:
        expected = {row["case"]: row["sha256_c17"] for row in csv.DictReader(f)}
    actual = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in out.glob("*.bin")}
    mismatch = [n for n in sorted(expected.keys() | actual.keys()) if expected.get(n) != actual.get(n)]
    if mismatch or not expected:
        raise RuntimeError(f"Apple arm64 C17 replay SHA-256 mismatch: {mismatch}")
    print(f"{len(actual)} archived simulations matched", flush=True)


def unpack(manifest, root):
    digest, name = (REPORT / manifest).read_text().strip().split(maxsplit=1)
    archive = REPORT / name
    checksum = hashlib.sha256()
    with archive.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            checksum.update(block)
    if checksum.hexdigest() != digest:
        raise RuntimeError(f"Backup checksum mismatch: {archive}")
    with ZipFile(archive) as source:
        source.extractall(root)


def benchmarks(tmp, dest):
    # Both archives predate the solver selector. Use the same timed loop and
    # just one run per case on these revisions. Only the temporary copy changes.
    text = (ROOT / EXAMPLE).read_text()
    old = text[:text.index("let variant =")] + "let variant = 0;\n                    " + text[text.index("f.set_profile(Profile::Sim);"):]
    old = old.replace("Aerodynamics, ", "").replace("for i in 0..2 {", "{")
    old = old.replace("f.set_aerodynamics(variant);", "")
    base = tmp / "base"
    bins = []
    for version, manifest in [("C159", "SWRT.sha256"), ("Rust160", "Rust160-core.sha256")]:
        unpack(manifest, base)
        (base / EXAMPLE).write_text(old)
        target = tmp / version
        cargo("build", "-p", "sky-replay", "--example", "flow_audit", root=base, target=target)
        bins.append((target, {"0": version}))
    cargo("build", "-p", "sky-replay", "--example", "flow_audit")
    bins.append((TARGET, {"LocalFlow": "Rust161", "Reference160": "Rust161_compat"}))
    rows = []
    reference = {}
    for group in range(3):
        for target, labels in bins[group:] + bins[:group]:
            run = subprocess.check_output([target / "release/examples/flow_audit"], text=True)
            for row in csv.DictReader(io.StringIO(run)):
                row["version"] = labels[row["version"]]
                row["run"] = group * 10 + int(row["run"])
                if row["version"] != "Rust161":
                    case = (row["case"], row["weather"])
                    result = tuple(row[k] for k in ("ticks", "end", "speed_mps", "peak_slip_deg",
                                                     "mean_drag_n", "min_altitude_m"))
                    if reference.setdefault(case, result) != result:
                        raise RuntimeError(f"Reference trajectory changed: {case}")
                rows.append(row)
    if len(rows) != 960:
        raise RuntimeError(f"Incomplete benchmark: {len(rows)} rows")
    with dest.open("x", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} CPU samples to {dest}", file=sys.stderr)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, metavar="NEW_CSV",
                        help="also compare 159, 160 and both 161 solvers using the local archives")
    args = parser.parse_args()
    if args.bench and args.bench.exists():
        parser.error("choose a new output file")
    with TemporaryDirectory(prefix="skyarc-physics-") as directory:
        verify(Path(directory))
        if args.bench:
            benchmarks(Path(directory), args.bench)
