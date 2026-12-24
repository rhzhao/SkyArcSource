"""Optional diagnostic clone only. No writes and no hooks in patch.apply().
R1 M5-ID / G1 v2 are pinned external inputs, never patched on disk.
"""
from hashlib import sha256
from pathlib import Path
import runpy

_F = runpy.run_path(str(Path(__file__).with_name("patch.py")))
D = _F["_BASE"]
one = _F["one"]
checked = _F["checked"]
M5 = D / "jobs/MSL/R1/M5"
G1 = D / "jobs/02/R1/G1"
_M5_IDS = (
    "1c5ff1b2f563312a25bc97234fb643e5bec75369a7cdcb35ad54a1f106cb48b8",
    "d5490c6b39896550d0793a0a1e41c0ea8178281c3773ef5187d0118f4e7905ef",
    "8c66e876db002d1bc43d336b64eb37e914e4832bf5108ee48525e57450cc5f2d",
    "d7e332c3335ceabde318fe965416055e83f0cdd435278f8fda693888350accd4",
    "0311970b6ca890699a85f718503a9254e8c9f884910fb3e1c991e42424f152c0",
)
# Distinct emitting source sites. Night water is a direct city_ray with no
# scene_ray. Aircraft's private reflection & shadow queries have gpUnused.
_SITES = (
    "_e166 = city_reflection(gp, p_41",
    "_e2666 = city_reflection(gp, p_72",
    "_e259 = water_radiance(gp, p_42",
    "_e656 = water_radiance(gp, p_72",
    "_e1079 = scene_ray(gp, (",
    "m5_begin(gp, true);",
)


def _g1():
    checked(G1/"patch.py", "66e5763b48cb294a6cea664d6d6f4ea5fdf221d307ce9d48131b87caf889632e")
    checked(G1/"gp219.rs", "28bfa3a7ac0b85b6500ffc6ad213cfba12898b414cbd91abde4dc793d847f0e6")
    return runpy.run_path(str(G1/"patch.py"))


def diagnostic(src: str, arm: str) -> str:
    """Build an instrumented copy of the named arm. 'off' here means GP(A)."""
    if sha256(src.encode()).hexdigest() not in _F["_RT"].values():
        raise ValueError("F3-ID requires original A1 RT input")
    _g1()
    checked(M5/"patch.py", "aaa77b2000925609afa0a756cb2f724e64e6ae4836980752f0ea8e318523fd50")
    base = runpy.run_path(str(M5/"patch.py"))["transform"](src)
    return from_m5(base, arm)


def from_m5(base: str, arm: str) -> str:
    """Pure adapter also usable with archived five M5-ID library strings."""
    if arm not in _F["GP_MODES"] or sha256(base.encode()).hexdigest() not in _M5_IDS:
        raise ValueError("F3-ID: unexpected arm or M5-ID v1 library")
    s = _F["_assemble"](base, arm, probe=True)
    s = one(s, "uint candidate; float d; };",
            "uint candidate; float d; uint pending; uint site; uint city; float cityD; uint raw; uint n; uint first; uint last; uint bound; float reach; };")
    s = one(s, "    gp.d = 0.0f;", "    gp.site = gp.pending;\n    gp.d = 0.0f;")
    s = one(s, "    gp.d = d;", """    if (kind == 5u) {
        gp.city = gp.candidate;
        gp.cityD = d;
    }
    gp.d = d;""")
    for site, token in enumerate(_SITES, 1):
        line = next(line for line in s.splitlines() if token in line)
        s = one(s, line, line[:len(line)-len(line.lstrip())] + f"gp.pending = {site}u;\n" + line)
    # Keep the exact E protocol in RG. BA preserve the same replay's accepted
    # city even when terrain overwrites the final ID. C word is finite normal.
    s = one(s, "const GP219& gp, float mode,", "const GP219& gp, float mode, float view,")
    s = s.replace("gp219_pack(gp, g.direction.w, ", "gp219_pack(gp, g.direction.w, g.origin.w, ")
    s = one(s, "    return metal::float4(as_type<float>(0xe0000000u | gp.code), gp.d, 0.0f, 1.0f);",
            """    uint side = 0xc0000000u | ((view > 0.5f) ? 0x08000000u : 0u)
              | (gp.site << 24u) | gp.city;
    return metal::float4(as_type<float>(0xe0000000u | gp.code), gp.d, as_type<float>(side), gp.cityD);""")
    return s


def _writer(src):
    # Same replay pass, one attachment and one readback, two independent CRCs.
    src = one(src, "MTLPixelFormat::RG32Float", "MTLPixelFormat::RGBA32Float")
    src = one(src, "        let mut out = File::create_new(file)?;", """        let city_path = file.with_extension("f3city");
        if city_path.try_exists()? || file.try_exists()? {
            return Err(io::Error::new(io::ErrorKind::AlreadyExists, "F3 capture already present"));
        }
        let mut out = File::create_new(file)?;
        let mut city = File::create_new(city_path)?;
        writeln!(
            city,
            "F3CITYv1 {w} {h} {} {} {} {:.5} {lib} {sha} {resource} {} {} {run}",
            self.serial, self.id, self.period, self.time, self.nora as u8, self.cold as u8
        )?;""")
    src = one(src, "        let mut bytes = vec![0u8; (w * 8 * 32) as usize];", """        let mut crc_city = flate2::Crc::new();
        let mut bytes = vec![0u8; (w * 16 * 32) as usize];
        let mut rg = Vec::with_capacity((w * 8 * 32) as usize);
        let mut ba = Vec::with_capacity((w * 8 * 32) as usize);""")
    src = one(src, "                w * 8,", "                w * 16,")
    src = one(src, """            let raw = &bytes[..(w * 8 * rows) as usize];
            crc.update(raw);
            out.write_all(raw)?;""", """            rg.clear();
            ba.clear();
            for pixel in bytes[..(w * 16 * rows) as usize].chunks_exact(16) {
                rg.extend_from_slice(&pixel[..8]);
                ba.extend_from_slice(&pixel[8..]);
            }
            crc.update(&rg);
            out.write_all(&rg)?;
            crc_city.update(&ba);
            city.write_all(&ba)?;""")
    return one(src, "        out.flush()", """        city.write_all(&crc_city.sum().to_le_bytes())?;
        city.flush()?;
        out.flush()""")


def host_sources(root: Path, arm: str):
    """Explicit GP-only handoff. Only after C03 in a fresh, separate clone."""
    return _host_sources(root,arm,diagnostic,_writer)


def _host_sources(root, arm, builder, writer):
    if arm not in _F["MODES"]:
        raise ValueError("offline-only control or held mode")
    apple = _F["check_clone"](root) / "graphics/src/apple"
    for lib, digest in _F["_RT"].items():
        name = lib + ".metal"
        path = apple/"bench219/GP"/name
        expected = builder(checked(D/"baseline/A1"/name, digest), arm)
        if path.resolve() != path or checked(path, sha256(expected.encode()).hexdigest()) != expected:
            raise ValueError("F3-ID: wrong GP library " + name)
    g1 = _g1()
    names = {edit[0] for edit in g1["host_edits"]()}
    for name in names | {"lab218.rs", "gp219.rs"}:
        p = apple/name
        if p.resolve() != p or (p.exists() and (p.stat().st_nlink != 1 or name == "gp219.rs")):
            raise ValueError("F3-ID: unsafe or previously patched " + name)
    if "fn lib_origin(" not in (apple/"lab218.rs").read_text():
        raise ValueError("F3-ID requires C03")
    out = g1["host_sources"]({n: (apple/n).read_text() for n in names})
    out["gp219.rs"] = writer(out["gp219.rs"])
    return out
