"""R5 quarantined host entry. There is no path from this API to a JF1 PSO.

The pure CPU adapter below is for checking C03's two picked() edges only.
The C03 ordinary path must remain A. C03 must publish an actual callback and C05 must publish world receipts before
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
    """Offline only. Both reads take process-level input, never View or command."""
    frag = source[source.index("    fn picked<T>("):source.index("    fn library(")]
    for old,new in (
        ("let p = lab::pick(lib, a);","let p = ordinary(lib, a)?;"),
        ("let f = lab::pick(lib, a);","let f = ordinary(lib, a)?;"),
        ("(build(a)?, lab::fallback(lib, a))", """let fallback = checked_fallback(lib, a)?;
                (build(fallback.src)?, fallback)"""),
        ("        Ok(t)\n", """        let winner = ordinary(lib, a)?;
        if (used.origin, used.sha, used.src, used.note) !=
           (winner.origin, winner.sha, winner.src, winner.note) {
            return Err("unexpected frozen ordinary owner".into());
        }
        Ok(t)
"""),
    ):
        if frag.count(old)!=1:
            raise ValueError("C03 anchor drift "+old)
        frag=frag.replace(old,new)
    if any(t in frag for t in ("lab::pick(", "lab::fallback(", "Request", "Publication")) or frag.count("ordinary(")!=3:
        raise ValueError("unsafe ordinary selection")
    return frag
