"""LGL main-view city-shadow query skip, Sprint217 experiment only.

apply(root: pathlib.Path, key="all") -> {relative_path: (sha256_before, sha256_after)}
  root = an independent copy of D/proof/M03stable/src (contains graphics/shaders).
  Edits only root/graphics/shaders/scene.wgsl, inside fn landscape, the block
  `if !nosun {...}`: the main-view RT `vis*=town_sun(p,dist);` call site and,
  for the part-3.5 dead tags only, the head of the following ridge `if`.
  town_sun, city_query, facade_glass, kovik_surface, every radiance / lighting /
  fade expression, derivatives, rays, bias, limits and samples are untouched.

key: one atomic key, a group, or atomic keys joined with "+". Each call starts
from the original text; the patch never stacks on itself.

Atomic keys (each one is an exact-dispatch predicate; nothing else is skipped):
  glass32 glass37 glass63  part 3.5, round(paint.w)==N, facade_glass direct
  glass59                  part 3.5, round(paint.w)==59, kovik_surface -> facade_glass
  glass8                   part 8 terminal glazing, facade_glass
      all five additionally require dot(n,g.sun.xyz) < -.0001 with the final n.
      Then inside facade_glass sat(dot)=0 and smoothstep(0,.07,dot)=0, so the
      `light` argument (= light*vis) only reaches finite*0 products; the ridge
      `if` needs dot>0 and stays false. vis cannot change the returned colour.
  dead47 dead49 dead51 dead52 dead53   part 3.5, paint.w==N exactly: these
      branches return before any read of vis (scene.wgsl 953-967).
  dead4                    part 4: returns (1.71+.99*(1.-g.sun.w))*paint, no vis.
  dead90                   part>=90 and paint.w==4: returns c*2.5, no vis.
Groups: glass, dead, all.

Ordinary back-facing walls, masonry, metals, kovik 54-58/60, paving, the part<1.5
window wall and every land_radiance / ground_radiance consumer are NOT skipped:
they keep the ground bounce (.26*visibility) and other vis reads.
NaN n or paint.w makes every predicate false -> original path.
The -.0001 margin (vs. |n|,|sun|<=1 FP32 dot error < 1e-6) keeps the skip valid
even if Metal contracts the callee's dot differently from this one.
"""
import hashlib
import pathlib

GLASS = ("glass32", "glass37", "glass63", "glass59", "glass8")
DEAD35 = ("dead47", "dead49", "dead51", "dead52", "dead53")
DEAD = DEAD35 + ("dead4", "dead90")
KEYS = GLASS + DEAD
GROUPS = {"glass": GLASS, "dead": DEAD, "all": KEYS}
TAG = "// LGL city-shadow skip"
REL = "graphics/shaders/scene.wgsl"
# B = D/proof/M03stable/src. A (frozen 216) has a different scene.wgsl; refused.
SHA_IN = {"e3359ea7e0888b3d487fff602872d89513f1bbf8da777a2e697fc83ae82abfdc"}

OLD_CALL = (
    "    if g.optics.x<.5 {\n"
    "       vis*=district_shadow(s.p);\n"
    "    }else if g.origin.w<.5 {\n"
    "       vis*=town_sun(p,dist);\n"
    "    }\n"
)
OLD_RIDGE = (
    "    if architectural_surface(s.part) && vis>.04 && dot(n,g.sun.xyz)>.0 {\n"
    "      vis*=1.-.97*ridge_eclipse(p);\n"
)
PROTECTED = ("g.sun.w", "g.climate.x", "g.atmosphere.x", "fwidth", "dpdx", "dpdy",
             "town_sun(", "city_query(", "ridge_eclipse(", "district_shadow(",
             "land_radiance(", "ground_radiance(", "facade_glass(", "smoothstep(",
             "textureSample", "vis*=1.-.97*ridge_eclipse(p);")


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def resolve(key):
    """Return the ordered tuple of atomic keys named by key."""
    if isinstance(key, str):
        names = key.split("+")
    else:
        names = list(key)
    out = []
    for name in names:
        part = GROUPS.get(name, (name,))
        for k in part:
            if k not in KEYS:
                raise ValueError("unknown key " + repr(k))
            if k in out:
                raise ValueError("duplicate key " + repr(k))
            out.append(k)
    if not out:
        raise ValueError("no key")
    return tuple(k for k in KEYS if k in out)


def _terms(keys):
    glass35 = [k[5:] for k in keys if k in GLASS and k != "glass8"]
    dead35 = [k[4:] for k in keys if k in DEAD35]
    glass = []
    if glass35:
        tags = "||".join("lglTag==%s." % t for t in glass35)
        glass.append("(s.part==3.5 && (%s))" % tags)
    if "glass8" in keys:
        glass.append("s.part==8.")
    dead = []
    if dead35:
        tags = "||".join("s.paint.w==%s." % t for t in dead35)
        dead.append("(s.part==3.5 && (%s))" % tags)
    if "dead4" in keys:
        dead.append("s.part==4.")
    if "dead90" in keys:
        dead.append("(s.part>=90. && s.paint.w==4.)")
    return glass35, glass, dead35, dead


def transform(text, key="all"):
    keys = resolve(key)
    if TAG in text or "lglSkip" in text:
        raise ValueError("LGL already applied")
    if text.count("\nfn landscape(") != 1:
        raise ValueError("landscape anchor not unique")
    for old in (OLD_CALL, OLD_RIDGE):
        if text.count(old) != 1:
            raise ValueError("LGL anchor not unique / drifted")
    if text.count("vis*=town_sun(p,dist);") != 1:
        raise ValueError("town_sun call site not unique")
    start = text.index("\nfn landscape(")
    end = text.index("\n}\n", start)
    a, b = text.index(OLD_CALL), text.index(OLD_RIDGE)
    if not (start < a < b < end):
        raise ValueError("LGL anchors outside landscape / out of order")
    between = text[a + len(OLD_CALL):b]
    if between != "    if s.part==7. || s.part==86. || s.part==89. {vis*=1.-.97*s.occlusion.x;}\n":
        raise ValueError("LGL block drifted")
    glass35, glass, dead35, dead = _terms(keys)
    lines = ["    " + TAG + " " + "+".join(keys) + "\n"]
    if glass35:
        lines.append("    let lglTag=round(s.paint.w);\n")
    skip = []
    if glass:
        lines.append("    let lglGlass=(%s) && dot(n,g.sun.xyz)< -.0001;\n" % " || ".join(glass))
        skip.append("lglGlass")
    if dead:
        lines.append("    let lglDead=%s;\n" % " || ".join(dead))
        skip.append("lglDead")
    lines.append("    let lglSkip=%s;\n" % " || ".join(skip))
    new_call = "".join(lines) + (
        "    if g.optics.x<.5 {\n"
        "       vis*=district_shadow(s.p);\n"
        "    }else if g.origin.w<.5 && !lglSkip {\n"
        "       vis*=town_sun(p,dist);\n"
        "    }\n"
    )
    out = text.replace(OLD_CALL, new_call, 1)
    if dead35:
        # Without the town factor vis may exceed .04 where it did not before.
        # The dead tags never read vis, so keep the ridge query closed for them.
        new_ridge = OLD_RIDGE.replace(
            "dot(n,g.sun.xyz)>.0 {",
            "dot(n,g.sun.xyz)>.0 && !(s.part==3.5 && (%s)) {"
            % "||".join("s.paint.w==%s." % t for t in dead35), 1)
        out = out.replace(OLD_RIDGE, new_ridge, 1)
    for f in PROTECTED:
        if out.count(f) != text.count(f):
            raise ValueError("protected token count changed: " + f)
    return out


def apply(root, key="all"):
    path = pathlib.Path(root) / REL
    raw = path.read_bytes()
    before = _sha(raw)
    text = raw.decode("utf-8")
    if TAG in text:
        raise ValueError("LGL already applied")
    if before not in SHA_IN:
        raise ValueError("scene.wgsl sha mismatch: " + before)
    out = transform(text, key).encode("utf-8")
    path.write_bytes(out)
    return {REL: (before, _sha(out))}
