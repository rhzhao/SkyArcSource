"""Sprint217 S03 roof/metal zero-weight sinks.  apply(root) edits only the
passed copy: root/graphics/shaders/{scene,district}.wgsl.

parts (each is independently testable; default = all three, or env S03_PARTS
as comma list):
  metal   scene.wgsl landscape: view/ray/facing/glint/rim computed only for
          raw paint.w==33 (34 .78 and 35 noise untouched; 33 math, order,
          g.sun.w read unchanged).
  tile60  district.wgsl kovik_surface k==60: rib/seam/noise tile only when
          detail!=0; detail==0 (fp>=.38) gives tile=1 exactly as mix(1,X,0).
  patina45 district.wgsl wall_finish k==45: lateral/rib/fold/gleam only when
          crease weight !=0; oxidation, wash and both noises always kept.
"""
import os, pathlib

TAG = "/*S03:%s*/"
CLEAR = ("g.sun.w", "g.climate.x", "g.atmosphere.x")

METAL_OLD = """       let metal=s.paint.w==33.;
       let view=normalize(s.p-g.eye.xyz);
       let ray=reflect(view,n);
       let facing=sat(abs(dot(view,n)));
       let glint=pow(sat(dot(ray,g.sun.xyz)),68.)*sat(dot(n,g.sun.xyz));
       let rim=.046+.34*pow(1.-facing,4.);
       var finish=land_radiance(c,p,n,dist,light*vis,s.part,c);
       if metal {
"""
METAL_NEW = """       let metal=s.paint.w==33.;
       var finish=land_radiance(c,p,n,dist,light*vis,s.part,c);
       if metal {""" + TAG % "metal" + """
          let view=normalize(s.p-g.eye.xyz);
          let ray=reflect(view,n);
          let facing=sat(abs(dot(view,n)));
          let glint=pow(sat(dot(ray,g.sun.xyz)),68.)*sat(dot(n,g.sun.xyz));
          let rim=.046+.34*pow(1.-facing,4.);
"""

TILE_OLD = """ if k==60. {
    let rib=abs(fract(u*2.9)-.5);
    let seam=abs(fract(p.y*4.6)-.5);
    let detail=1.-smoothstep(.07,.38,fp);
    let tile=mix(1.,.88+.23*noise(floor(vec2f(u*2.9,p.y*4.6)))-.16*(1.-smoothstep(.02,.13,seam))+.10*smoothstep(.3,.5,rib),detail);
    return land_radiance(albedo*tile,p,n,d,sun,3.5,albedo);
"""
TILE_NEW = """ if k==60. {""" + TAG % "tile60" + """
    let detail=1.-smoothstep(.07,.38,fp);
    var tile=1.;
    if detail!=0. {
       let rib=abs(fract(u*2.9)-.5);
       let seam=abs(fract(p.y*4.6)-.5);
       tile=mix(1.,.88+.23*noise(floor(vec2f(u*2.9,p.y*4.6)))-.16*(1.-smoothstep(.02,.13,seam))+.10*smoothstep(.3,.5,rib),detail);
    }
    return land_radiance(albedo*tile,p,n,d,sun,3.5,albedo);
"""

PATINA_OLD = """ if k==45. {
    let lateral=select(horizontal,select(p.x,p.z,abs(n.x)>.001),abs(n.y)>.999);
    let rib=abs(fract(lateral/.515)-.5);
    let fold=(1.-smoothstep(.01,.054,rib));
    let gleam=1.-smoothstep(.01,.044,abs(rib-.057));
    let wash=noise(p.xz*.13);
    let age=noise(vec2f(floor(p.y*.27),.32));
    let patina=mix(colour,vec3f(.135,.147,.143),.24+.38*age);
    return patina*(.79+.21*wash+.14*noise(p.xz*.4)+(.28*gleam-.52*fold)*(1.-smoothstep(.04,.275,fp)));
 }
"""
PATINA_NEW = """ if k==45. {""" + TAG % "patina45" + """
    let wash=noise(p.xz*.13);
    let age=noise(vec2f(floor(p.y*.27),.32));
    let patina=mix(colour,vec3f(.135,.147,.143),.24+.38*age);
    let crease=1.-smoothstep(.04,.275,fp);
    var relief=0.;
    if crease!=0. {
       let lateral=select(horizontal,select(p.x,p.z,abs(n.x)>.001),abs(n.y)>.999);
       let rib=abs(fract(lateral/.515)-.5);
       let fold=(1.-smoothstep(.01,.054,rib));
       let gleam=1.-smoothstep(.01,.044,abs(rib-.057));
       relief=(.28*gleam-.52*fold)*crease;
    }
    return patina*(.79+.21*wash+.14*noise(p.xz*.4)+relief);
 }
"""

PARTS = {
    "metal": ("scene.wgsl", METAL_OLD, METAL_NEW),
    "tile60": ("district.wgsl", TILE_OLD, TILE_NEW),
    "patina45": ("district.wgsl", PATINA_OLD, PATINA_NEW),
}

def _counts(s):
    return tuple(s.count(k) for k in CLEAR)

def apply(root: pathlib.Path, parts=None):
    root = pathlib.Path(root).resolve()
    if "/Diagnostics/Sprint217/proof" in str(root):
        raise RuntimeError("S03 refuses to touch D/proof")
    if parts is None:
        env = os.environ.get("S03_PARTS")
        parts = tuple(x for x in env.split(",") if x) if env else tuple(PARTS)
    for name in parts:
        if name not in PARTS:
            raise ValueError(f"unknown S03 part {name}")
    texts, before = {}, {}
    for name in parts:
        fname, old, new = PARTS[name]
        path = root / "graphics" / "shaders" / fname
        if fname not in texts:
            texts[fname] = path.read_text()
            before[fname] = _counts(texts[fname])
        src = texts[fname]
        if TAG % name in src:
            raise RuntimeError(f"S03 {name} already applied to {path}")
        if src.count(old) != 1:
            raise RuntimeError(f"S03 {name} anchor count {src.count(old)} != 1 in {path}")
        texts[fname] = src.replace(old, new)
    for fname, src in texts.items():
        if _counts(src) != before[fname]:
            raise RuntimeError(f"S03 clear-read count drift in {fname}")
        (root / "graphics" / "shaders" / fname).write_text(src)
    return parts
