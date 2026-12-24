"""S11 atmosphere · exact reuse of the colour-independent fog terms.

Sprint217, root form. apply(root) edits ONLY the given copy of
D/proof/M03stable/src (root/graphics/shaders/{common,scene}.wgsl).

What it does (single key ``fog_share``):
  * fog(c,p) is split into fog_share(p) (every term that does not depend on
    the surface colour c: ray, d, rd, extinction/transmittance, hue,
    waterfall-region flag, aerial cloud bank from volume()/sky_lookup()) and
    fog_apply(c,share) (plunge_mist, mix, c*bank.a+bank.rgb, twilight_veil).
    fog(c,p) == fog_apply(c,fog_share(p)) with the same expressions in the
    same order, so every existing caller keeps its meaning.
  * aerial_clouds() had exactly one caller (fog); its body is moved verbatim
    into fog_share, early returns turned into negated guards (NaN-exact).
  * terra_hills' day path is moved into terra_lit(); terra_hills is unchanged
    in behaviour.
  * In landscape()'s 2170+ m near/far ridge blend (base, !airport, day) the
    two fog() calls at the same s.p now share one fog_share(s.p): the second
    marine_scatter, aerial volume()/sky_lookup and endpoint integrals are not
    recomputed. Two independent tonemaps and the final mix are kept.
Not touched: S12 vapour / volume() itself, twilight_veil, plunge_mist,
sky_fs/mirror sky, tonemap, derivatives (footprint computed by caller as
before), sample counts, geometry, RT. Uniform reads g.sun.w / g.climate.x /
g.atmosphere.x are moved, never duplicated (self-test asserts counts).
"""
from __future__ import annotations

import hashlib
import pathlib

KEYS = ("fog_share",)
MARK = "// S11 fog_share"
INPUT_SHA = {
    "graphics/shaders/common.wgsl": "a391b9cc0ece34daf1cdd63d831981fe96d2d816bf30a8158b864f5d95d21efb",
    "graphics/shaders/scene.wgsl": "e3359ea7e0888b3d487fff602872d89513f1bbf8da777a2e697fc83ae82abfdc",
}

# ---------------------------------------------------------------- common.wgsl
FOG_HEAD_OLD = "fn fog(c:vec3f,p:vec3f)->vec3f{\n let ray=p-g.eye.xyz;\n"
FOG_HEAD_NEW = (
    MARK + ": colour-independent fog terms, reused only for the same point.\n"
    "struct FogShare{ray:vec3f,d:f32,rd:vec3f,transmittance:f32,hue:vec3f,mist:f32,eye:vec3f,clouds:f32,bank:vec4f}\n"
    "fn fog(c:vec3f,p:vec3f)->vec3f{return fog_apply(c,fog_share(p));}\n"
    "fn fog_share(p:vec3f)->FogShare{\n let ray=p-g.eye.xyz;\n"
)
FOG_TAIL_OLD = (
    " if transmittance<.002{return twilight_veil(hue,ray,d);}\n"
    " let eye=g.origin.xyz+g.eye.xyz;\n"
    " var shaded=c;\n"
    " if eye.x>3800. && eye.x<10300. && eye.z< -2700. && eye.z> -8500. {\n"
    "   shaded=plunge_mist(c,eye,rd,d);\n"
    " }\n"
    " return twilight_veil(aerial_clouds(mix(hue,shaded,transmittance),p,ray),ray,d);\n"
    "}\n"
)
FOG_TAIL_NEW = (
    " if transmittance<.002{return FogShare(ray,d,rd,transmittance,hue,0.,vec3f(0.),0.,vec4f(0.,0.,0.,1.));}\n"
    " let eye=g.origin.xyz+g.eye.xyz;\n"
    " var mist=0.;\n"
    " if eye.x>3800. && eye.x<10300. && eye.z< -2700. && eye.z> -8500. {\n"
    "   mist=1.;\n"
    " }\n"
    " // Former aerial cloud helper, moved verbatim; only fog() used it.\n"
    " var clouds=0.;\n"
    " var fogbank=vec4f(0.,0.,0.,1.);\n"
    " let y=g.origin.y+p.y;\n"
    " if !(g.origin.w>.5 || max(eye.y,y)<LOW || min(eye.y,y)>HIGH){\n"
    "   let crd=normalize(ray);\n"
    "   let span=interval(eye.y,crd.y,35600.);\n"
    "   let limit=length(ray);\n"
    "   if !(limit<=span.x){\n"
    "     clouds=1.;\n"
    "     if limit<span.y{\n"
    "       // Stop at solid surfaces, including mountain peaks embedded in a cloud.\n"
    "       fogbank=volume(eye,crd,vec2f(span.x,limit),.5,12);\n"
    "     }else{\n"
    "       let clip=g.vp*vec4f(p,1.);\n"
    "       fogbank=sky_lookup(clip.xy/clip.w*vec2f(.5,-.5)+.5);\n"
    "     }\n"
    "   }\n"
    " }\n"
    " return FogShare(ray,d,rd,transmittance,hue,mist,eye,clouds,fogbank);\n"
    "}\n"
    "fn fog_apply(c:vec3f,f:FogShare)->vec3f{\n"
    " if f.transmittance<.002{return twilight_veil(f.hue,f.ray,f.d);}\n"
    " var shaded=c;\n"
    " if f.mist>.5 {\n"
    "   shaded=plunge_mist(c,f.eye,f.rd,f.d);\n"
    " }\n"
    " var aerial=mix(f.hue,shaded,f.transmittance);\n"
    " if f.clouds>.5 {aerial=aerial*f.bank.a+f.bank.rgb;}\n"
    " return twilight_veil(aerial,f.ray,f.d);\n"
    "}\n"
)
AERIAL_OLD = (
    "fn aerial_clouds(c:vec3f,p:vec3f,ray:vec3f)->vec3f{\n"
    " let eye=g.origin.xyz+g.eye.xyz;\n"
    " let y=g.origin.y+p.y;\n"
    " if g.origin.w>.5 || max(eye.y,y)<LOW || min(eye.y,y)>HIGH{return c;}\n"
    " let rd=normalize(ray);\n"
    " let span=interval(eye.y,rd.y,35600.);\n"
    " let limit=length(ray);\n"
    " if limit<=span.x{return c;}\n"
    " var fogbank=vec4f(0.,0.,0.,1.);\n"
    " if limit<span.y{\n"
    "   // Stop at solid surfaces, including mountain peaks embedded in a cloud.\n"
    "   fogbank=volume(eye,rd,vec2f(span.x,limit),.5,12);\n"
    " }else{\n"
    "   let clip=g.vp*vec4f(p,1.);\n"
    "   fogbank=sky_lookup(clip.xy/clip.w*vec2f(.5,-.5)+.5);\n"
    " }\n"
    " return c*fogbank.a+fogbank.rgb;\n"
    "}\n"
)
AERIAL_NEW = ""

# ----------------------------------------------------------------- scene.wgsl
TERRA_OLD = (
    " var rock=city_floor(terra_ridge(p,n,k).rgb,p,footprint);\n"
    " if airport {rock=runway(rock,q,.5,length(s.p-g.eye.xyz),footprint);}\n"
)
TERRA_NEW = (
    " return tonemap(fog(terra_lit(s,k,footprint,n,p,q,airport),s.p));\n"
    "}\n"
    + MARK + ": day path of terra_hills, moved verbatim.\n"
    "fn terra_lit(s:Surface,k:TerraShare,footprint:f32,n:vec3f,p:vec3f,q:vec2f,airport:bool)->vec3f{\n"
    " var rock=city_floor(terra_ridge(p,n,k).rgb,p,footprint);\n"
    " if airport {rock=runway(rock,q,.5,length(s.p-g.eye.xyz),footprint);}\n"
)
TERRA_END_OLD = (
    " let lit=rock*(1.-s.paint.w*.2)*(sunColor()*(direct*(1.19+.64*dusk)*cloud)+late_fill()*vec3f(.184,.225,.266)*(.67+.33*n.y)*(1.-dusk*select(.51-.31*direct,.24,nosun)));\n"
    " return tonemap(fog(lit,s.p));\n"
    "}\n"
)
TERRA_END_NEW = (
    " let lit=rock*(1.-s.paint.w*.2)*(sunColor()*(direct*(1.19+.64*dusk)*cloud)+late_fill()*vec3f(.184,.225,.266)*(.67+.33*n.y)*(1.-dusk*select(.51-.31*direct,.24,nosun)));\n"
    " return lit;\n"
    "}\n"
    "// Day-only far ridge of the near/far blend, fogged with the caller's share.\n"
    "fn terra_far(s:Surface,footprint:f32,share:FogShare)->vec4f{\n"
    " let n=normalize(s.n);let p=s.local;\n"
    " let q=p.xz-g.pavement[0].xy;\n"
    " let airport=abs(q.x+150.)<710. && abs(q.y)<2210. && p.y>20.;\n"
    " return tonemap(fog_apply(terra_lit(s,terra_none(),footprint,n,p,q,airport),share));\n"
    "}\n"
)
BLEND_OLD = (
    "     let near=tonemap(fog(land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb),s.p));\n"
    "     let far=smoothstep(3290.,5180.,dist);\n"
    "     if far==0. {return near;}\n"
    "     return mix(near,terra_hills(s,terra_none(),footprint),far);\n"
)
BLEND_NEW = (
    "     " + MARK + ": both fog evaluations are at s.p in this fragment (day only).\n"
    "     let nearLit=land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb);\n"
    "     let share=fog_share(s.p);\n"
    "     let near=tonemap(fog_apply(nearLit,share));\n"
    "     let far=smoothstep(3290.,5180.,dist);\n"
    "     if far==0. {return near;}\n"
    "     return mix(near,terra_far(s,footprint,share),far);\n"
)

EDITS = {
    "graphics/shaders/common.wgsl": [(FOG_HEAD_OLD, FOG_HEAD_NEW), (FOG_TAIL_OLD, FOG_TAIL_NEW), (AERIAL_OLD, AERIAL_NEW)],
    "graphics/shaders/scene.wgsl": [(TERRA_OLD, TERRA_NEW), (TERRA_END_OLD, TERRA_END_NEW), (BLEND_OLD, BLEND_NEW)],
}
# Identifiers whose total textual count over all shader text must not change.
GUARDED = ("g.sun.w", "g.climate.x", "g.atmosphere.x")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def apply(root: pathlib.Path, keys=KEYS) -> dict:
    root = pathlib.Path(root)
    keys = tuple(keys)
    if keys != KEYS:
        raise ValueError(f"S11 has one key {KEYS}; got {keys}")
    if "proof/M03stable" in str(root.resolve()):
        raise RuntimeError("refusing to edit D/proof; pass an independent copy")
    plan = {}
    for rel, edits in EDITS.items():
        path = root / rel
        raw = path.read_bytes()
        text = raw.decode()
        if MARK in text or "fn fog_share(" in text or "fn terra_lit(" in text:
            raise RuntimeError(f"S11 already applied: {rel}")
        if _sha(raw) != INPUT_SHA[rel]:
            raise RuntimeError(f"input sha mismatch {rel}: {_sha(raw)}")
        before = {f: text.count(f) for f in GUARDED}
        for old, new in edits:
            n = text.count(old)
            if n != 1:
                raise RuntimeError(f"anchor in {rel} matched {n} times: {old[:60]!r}")
            text = text.replace(old, new)
        after = {f: text.count(f) for f in GUARDED}
        if before != after:
            raise RuntimeError(f"guarded uniform read count changed in {rel}: {before} -> {after}")
        if text.count("{") != text.count("}") or text.count("(") != text.count(")"):
            raise RuntimeError(f"bracket balance broken in {rel}")
        plan[rel] = (path, raw, text.encode())
    # aerial_clouds must have had no other caller anywhere in the shader tree.
    for wgsl in sorted((root / "graphics").rglob("*.wgsl")):
        rel = wgsl.relative_to(root).as_posix()
        body = plan[rel][2].decode() if rel in plan else wgsl.read_text()
        if "aerial_clouds" in body:
            raise RuntimeError(f"aerial_clouds still referenced in {rel}")
    out = {}
    for rel, (path, raw, new) in plan.items():
        path.write_bytes(new)
        out[rel] = (_sha(raw), _sha(new))
    return out


if __name__ == "__main__":
    import sys, json
    print(json.dumps(apply(pathlib.Path(sys.argv[1])), indent=1))
