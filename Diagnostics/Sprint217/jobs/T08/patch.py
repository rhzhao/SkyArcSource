"""Apply only to an independent copy of the 217 lab Rust host."""
from pathlib import Path
from hashlib import sha256

KEYS = ("T08",)
FILE = "graphics/src/apple/scene.rs"
BASE = "ee01bcc7b68734ad37e5f303a679e3af3a3dbf1eda5d67442d6defe1e7bb202b"
MARK = "// T08: exact minimum for coverage, strict threshold for level probes."
HEADER = "        pub(crate) fn lowest(&self, lo: Vec2, hi: Vec2) -> f32 {"
BODY = """                    let mut m = f32::INFINITY;
                    for z in a.y..=b.y {
                        for x in a.x..=b.x {
                            m = m.min(data[z as usize * s + x as usize]);
                        }
                    }
                    return m;"""
CALL = "if self.lowest(xz + lo - 2., xz + hi + 2.) > h + 0.5 {"

def change(src):
    if MARK in src:
        raise ValueError("duplicate T08")
    for key in ("pub(super) mod sea_proof {", HEADER, BODY, CALL):
        if src.count(key) != 1:
            raise ValueError("nonunique or missing anchor " + key)
    src = src.replace(HEADER, HEADER + """
            self.scan::<false>(lo, hi, 0.)
        }

        """ + MARK + """
        fn scan<const ABOVE: bool>(&self, lo: Vec2, hi: Vec2, limit: f32) -> f32 {""")
    src = src.replace(BODY, BODY.replace(
        "m = m.min(data[z as usize * s + x as usize]);",
        """let sample = data[z as usize * s + x as usize];
                            if ABOVE {
                                if sample <= limit {
                                    return f32::NEG_INFINITY;
                                }
                            } else {
                                m = m.min(sample);
                            }"""))
    return src.replace(CALL, """let limit = h + 0.5;
                if self.scan::<true>(xz + lo - 2., xz + hi + 2., limit) > limit {""")

def apply(root: Path) -> dict:
    path = root.resolve(strict=True) / FILE
    if path.resolve(strict=True) != path or path.stat().st_nlink != 1:
        raise ValueError("independent copy required")
    sprint = Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217")
    if path.is_relative_to(Path("/Volumes/SkyArcStorage/Workspace")) or any(
        path.is_relative_to(sprint / x) for x in ("proof", "lab", "frozen", "baseline")
    ):
        raise ValueError("protected source")
    old = path.read_bytes()
    if MARK.encode() in old:
        raise ValueError("duplicate T08")
    if sha256(old).hexdigest() != BASE:
        raise ValueError("unexpected Rust host")
    new = change(old.decode()).encode()
    path.write_bytes(new)
    return {FILE: (BASE, sha256(new).hexdigest())}
