"""C03 R4links · minimal supplement for C06-R3-05.4 (BLAS expectation).

    apply(root) / revert(root)

For a future diagnostic clone only: `root` is a private clone below D/work
that already carries the R4dynB wiring (graphics/src/apple/dyn219.rs with the
222 glue). It never touches R4dynB, dry222a, the package, D/work/app or any
timing tool. The glue stops sending C05's ±3245 to the BLAS channel and
records why instead; Main/Mirror/Shadow keep their expectations. BLAS is then
judged by old/destination symmetry (C01 compare's generic rule, merge219.py).
Anchors must match exactly once; nothing is written otherwise.
"""
import os
from pathlib import Path

D = next(p for p in Path(__file__).resolve().parents if (p / "baseline/A1.sha256").is_file())
GLUE = "graphics/src/apple/dyn219.rs"
OLD = """                for (region, delta) in &expect {
                    for ch in [Channel::Main, Channel::Mirror, Channel::Shadow, Channel::Blas] {
                        c.expect(ch, region, *delta);
                    }
                }
"""
NEW = """                for (region, delta) in &expect {
                    for ch in [Channel::Main, Channel::Mirror, Channel::Shadow] {
                        c.expect(ch, region, *delta);
                    }
                    // C03 R4links (C06-R3-05.4): TraceBuilder keeps only solid
                    // building surfaces, maps tiers by cap and fit() may drop
                    // classes, so C05's raster count is not a BLAS count.
                    c.unavailable(Channel::Blas, &format!("expect/{region}"),
                        "BLAS count not derivable from the raster expectation; judge old/destination symmetry");
                }
"""


def _target(root):
    work = D / "work"
    r = Path(root).absolute()
    if r.resolve() != r or work not in r.parents or r == work / "app" or (work / "app") in r.parents:
        raise ValueError("use a private clone below D/work (not app)")
    p = r / GLUE
    if p.is_symlink() or not p.is_file() or p.stat().st_nlink != 1:
        raise ValueError(f"{GLUE} missing or linked (apply R4dynB first)")
    return p


def _swap(root, a, b):
    p = _target(root)
    t = p.read_text(encoding="utf-8")
    if t.count(a) != 1:
        raise ValueError(f"anchor found {t.count(a)} times (drift or already applied)")
    tmp = p.with_name(p.name + ".c03tmp")
    try:
        tmp.write_text(t.replace(a, b, 1), encoding="utf-8")
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            tmp.unlink()
    return [f"edit {GLUE}"]


def apply(root):
    return _swap(root, OLD, NEW)


def revert(root):
    return _swap(root, NEW, OLD)
