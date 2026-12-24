"""Static in-memory G1 host splice following M5/hostcheck.py. No clone writes."""
from hashlib import sha256
from pathlib import Path
from runpy import run_path
import subprocess
import probe


def check():
    jobs = probe.D / "jobs"
    base = probe.D / "baseline/src218"
    g1 = probe._g1()
    i2, v1, c03 = (run_path(str(jobs/path/"patch.py"))
                   for path in ("01/R1/I2", "05/R1/V1", "01/R1/C03"))
    names = {edit[0] for edit in g1["host_edits"]()}
    files = {n:(base/"graphics/src/apple"/n).read_text() for n in names}
    for n in ("trial.rs", "render.rs"):
        files[n] = i2["transform"]("graphics/src/apple/"+n, files[n])
    _, files["scene.rs"] = v1["transform"]((base/v1["GEOM"]).read_text(), files["scene.rs"])
    for relative, old, new in c03["_edits"]():
        name = Path(relative).name
        if name in files:
            files[name] = probe.one(files[name], old, new)
    outputs = g1["host_sources"](files)
    outputs["gp219.rs"] = probe._writer(outputs["gp219.rs"])
    for label, needle in (("pipeline.rs", "struct GP219 {"), ("scene.rs", "u.direction[3] = 219."),
                          ("gp219.rs", "MTLPixelFormat::RGBA32Float"), ("gp219.rs", "GP219v1 "),
                          ("gp219.rs", "F3CITYv1 "), ("gp219.rs", "chunks_exact(16)"),
                          ("gp219.rs", "city_path.try_exists()? || file.try_exists()?"),
                          ("gp219.rs", "crc_city.sum()")):
        if needle not in outputs[label]:
            raise ValueError(label + ": missing " + needle)
    fmt = "/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustfmt"
    for name, text in sorted(outputs.items()):
        subprocess.run([fmt, "--edition", "2021", "--config", "skip_children=true", "--emit", "stdout"],
                       check=True, input=text.encode(), stdout=subprocess.DEVNULL)
        print(name, sha256(text.encode()).hexdigest(), "rustfmt syntax OK")


if __name__ == "__main__":
    check()
