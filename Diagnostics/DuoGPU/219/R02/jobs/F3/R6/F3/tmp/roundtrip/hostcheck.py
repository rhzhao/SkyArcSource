"""Static in-memory G1 host splice following M5/hostcheck.py. No clone writes."""
from hashlib import sha256
from pathlib import Path
from runpy import run_path
import subprocess
from unittest.mock import patch as mock
import probe
import payload
import witness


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
    outputs["payload_gp219.rs"] = payload.writer(outputs["gp219.rs"])
    outputs["gp219.rs"] = probe._writer(outputs["gp219.rs"])
    for label, needle in (("pipeline.rs", "struct GP219 {"), ("scene.rs", "u.direction[3] = 219."),
                          ("gp219.rs", "MTLPixelFormat::RGBA32Float"), ("gp219.rs", "GP219v1 "),
                          ("gp219.rs", "F3CITYv1 "), ("gp219.rs", "chunks_exact(16)"),
                          ("gp219.rs", "city_path.try_exists()? || file.try_exists()?"),
                          ("gp219.rs", "crc_city.sum()")):
        if needle not in outputs[label]:
            raise ValueError(label + ": missing " + needle)
    for token in ("F3LOADv1 ", "F3READv1 ", 'with_extension("f3load")', 'with_extension("f3read")'):
        if token not in outputs["payload_gp219.rs"]:
            raise ValueError(token)
    # Check both public source adapters and reject a crossed library or a
    # negative control. Resolve no real worktree. Use only frozen Rust inputs.
    from types import SimpleNamespace
    root = Path("/in-memory-only")
    apple = root/"graphics/src/apple"
    fake = {apple/n:t.encode() for n,t in files.items()}
    fake[apple/"lab218.rs"] = b"fn lib_origin("
    read = Path.read_bytes
    def contents(p):
        return fake[p] if root in p.parents else read(p)
    def text(p,*args,**kwargs):
        return contents(p).decode()
    def render(builder):
        for name in probe._F["_RT"]:
            filename = name+".metal"
            src = (probe.D/"baseline/A1"/filename).read_text()
            fake[apple/"bench219/GP"/filename] = builder(src,"simd_coalesce").encode()
    for module,builder,key in ((probe,probe.diagnostic,"gp219.rs"),(payload,payload.source,"payload_gp219.rs")):
        f = probe._F if module is probe else payload.P["_F"]
        with mock.dict(f,check_clone=lambda path:root), mock.object(Path,"resolve",lambda p:p), \
             mock.object(Path,"exists",lambda p:p in fake), mock.object(Path,"read_bytes",contents), \
             mock.object(Path,"read_text",text), mock.object(Path,"stat",lambda p:SimpleNamespace(st_nlink=1)):
            render(builder)
            result = module.host_sources(root,"simd_coalesce")
            expected = {n:t for n,t in outputs.items() if n != "payload_gp219.rs"}
            expected["gp219.rs"] = outputs[key]
            if result != expected:
                raise ValueError("wrong host variant")
            for other in (payload.source if module is probe else probe.diagnostic,
                          lambda s,arm:witness.source(s,arm,"leader")):
                render(other)
                try:
                    module.host_sources(root,"simd_coalesce")
                except ValueError as e:
                    if "fingerprint mismatch" not in str(e):
                        raise
                else:
                    raise ValueError("wrong shader accepted")
        print(key,"in-memory host matched; crossed and fault libraries rejected")
    fmt = "/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustfmt"
    for name, text in sorted(outputs.items()):
        subprocess.run([fmt, "--edition", "2021", "--config", "skip_children=true", "--emit", "stdout"],
                       check=True, input=text.encode(), stdout=subprocess.DEVNULL)
        print(name, sha256(text.encode()).hexdigest(), "rustfmt syntax OK")


if __name__ == "__main__":
    check()
