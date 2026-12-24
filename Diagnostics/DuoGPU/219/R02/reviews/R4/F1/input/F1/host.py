"""R4 quarantined host entry. There is no path from this API to a JF1 PSO.

The pure CPU adapter below is for checking C03's two picked() edges only.
C03 must publish an actual callback and C05 must publish world receipts before
any experiment can install a specialized program. R3's host.diff is retired.
"""
TARGETS = ("geometry.rs", "scene.rs", "pipeline.rs")


def transform(geometry, scene, pipeline, quality=0, target=None):
    parts = (geometry, scene, pipeline)
    if type(quality) is not int or quality != 0 or target is not None:
        raise ValueError("JF1-01 stopped: no C05 publication or C03 completion")
    if any("jf1" in s.lower() for s in parts):
        raise ValueError("refuse an inherited JF1 installation")
    return parts


def proposal(*args, **kwargs):
    raise ValueError("no production patch; fresh A only")


def picked_cpu(source):
    """Only the CPU test template accepts the returned fragment."""
    frag = source[source.index("    fn picked<T>("):source.index("    fn library(")]
    for old, new in (
        ("fn picked<T>(", "fn picked<T>(request: &Request,"),
        ("FnMut(&str)", "FnMut(lab::Pick)"),
        ("let p = lab::pick(lib, a);", "let p = checked_pick(lib, a, request)?;"),
        ("build(p.src)", "build(p)"),
        ("build(a)?", "build(lab::fallback(lib, a))?"),
        ("let f = lab::pick(lib, a);", """let f = checked_pick(lib, a, request)?;
            let id = lib_id(lib);
            if lab::lib_origin(id) != f.origin || lab::lib_sha(id) != f.sha
                || lab::lib_note(id) != f.note || (used.note == "compile" && f.origin != "A") {
                return Err("incompatible refreeze; restart A".into());
            }"""),
        ("return build(f.src);", "return build(f);"),
        ("        Ok(t)\n", """        let frozen = checked_pick(lib, a, request)?;
        if (used.origin, used.sha, used.src, used.note) !=
           (frozen.origin, frozen.sha, frozen.src, frozen.note) {
            return Err("incompatible winner; restart A".into());
        }
        Ok(t)
"""),
    ):
        if frag.count(old)!=1:
            raise ValueError("C03 anchor drift "+old)
        frag=frag.replace(old,new)
    if "lab::pick(" in frag or frag.count("checked_pick(")!=3:
        raise ValueError("unguarded source choice")
    return frag
