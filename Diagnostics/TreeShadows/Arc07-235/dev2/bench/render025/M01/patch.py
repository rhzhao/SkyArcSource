#!/usr/bin/env python3
"""M01 · building materials · Materials 211 (from frozen Build 210 Dev input).

FP32 only. Exact-equivalent removal of redundant work in the building
material path. Every edit keeps entry points, bindings, layouts, ray queries,
sampling sites (all explicit-LOD) and derivatives (fwidth/dpdx stay at the top
of landscape()/district_normal(), untouched).

Input  : root/graphics/shaders/district.wgsl, root/graphics/shaders/scene.wgsl
Output : the same two files, rewritten in place. Nothing else is touched.

Parts (each switchable, disjoint anchors, order independent):
  A  district.wgsl k=1..5 facade: one radiance transfer for wall+frame
     (ground_radiance is linear in albedo there), glazing evaluated only where
     the pane coverage mask>0 (mix(wall,glass,0)==wall).
  B  district.wgsl facade_glass split into wrapper + facade_glass_lit so the
     k=1..5 film reuses the reflected sky it already computed (same p, ray,
     exposure -> identical window_sky result). Requires A to have effect;
     B alone is a pure refactor (wrapper keeps the old behaviour).
  C  district.wgsl kovik_surface k=54..58: aperture/sash only where mask>0.
  D  scene.wgsl facade metals 33/34/35: view/ray/glint/rim only for 33.

Usage:  python3 -B patch.py ROOT [--only A,B,C,D] [--revert]
        apply(root, parts=None) / revert(root, parts=None) from Python.
"""
import pathlib
import sys

DISTRICT = "graphics/shaders/district.wgsl"
SCENE = "graphics/shaders/scene.wgsl"
MARK = "// M01:"

# --------------------------------------------------------------------- A
A_OLD = """   let dir=reflect(normalize(p-g.origin.xyz-g.eye.xyz),n);
   let exposure=select(sat(dot(n,g.sun.xyz))*light,0.,no_direct_sun());
   let sky=window_sky(p,dir,exposure);
   let room=mix(noise(floor(cells)),.5,fade);
   let room_cluster=noise(floor(cells*vec2f(.25,.5))+vec2f(k,12.));
   let level=noise(vec2f(floor(cells.y),k*7.14));
   let lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);
   let lit=(1.-g.sun.w)*mix(lamps,.166,fade);
   let shade=mix(vec3f(1.,.436,.153),vec3f(.7,.844,1.),smoothstep(.39,.87,room_cluster+.11*level));
   let horizonFade=smoothstep(17.,102.,p.y);
   let view=normalize(p-g.origin.xyz-g.eye.xyz);
   let grazing=pow(1.-sat(abs(dot(n,view))),3.);
   let coating=mix(vec3f(.025,.082,.113),vec3f(.052,.068,.072),.26+.46*level);
   var glass=(coating+c*.083)*(.48+.77*exposure)+sky*(.101+.113*room+.24*grazing+.058*horizonFade)+shade*lit*1.41;
   if a.w-k>.3125 {
      // Low-glare tower at distances where the Blender veneer is culled.
      glass=(coating+c*.083)*(.52+.53*exposure)+sky*.072+shade*lit*1.41;
   }else if g.optics.x>.5 && mask>.025 && k!=3. {
      let film=facade_glass(p,n,coating,light,fp,false);
      glass=mix(glass,film,select(.42,.69,k==1.||k==5.))+shade*lit*.54;
   }
   let sill=curb_line(panes.y-w.y,.025,fp/pitch.y);
   let mullion=curb_line(panes.x,.012,fp/pitch.x);
   let frame=select(vec3f(.203,.217,.231),vec3f(.424,.399,.342),k==4.);
   // A window reflects incoming radiance, even on the shaded side.
   let d=length(p-g.origin.xyz-g.eye.xyz);
   let wall=land_radiance(c,p,n,d,light,3.5,vec3f(0.));
   let frameLit=land_radiance(frame,p,n,d,light,3.5,vec3f(0.));
   let surface=mix(wall,glass,mask*(1.-.26*mullion))*(1.-.22*sill);
"""
A_NEW = """   // M01: A. Same view ray, exposure and reflected sky as before.
   let view=normalize(p-g.origin.xyz-g.eye.xyz);
   let dir=reflect(view,n);
   let exposure=select(sat(dot(n,g.sun.xyz))*light,0.,no_direct_sun());
   // M01: A. Glazing only where a pane covers the pixel. Outside it the
   // original mix(wall,glass,0) returned wall unchanged.
   var glass=vec3f(0.);
   if mask>0. {
      let sky=window_sky(p,dir,exposure);
      let room=mix(noise(floor(cells)),.5,fade);
      let room_cluster=noise(floor(cells*vec2f(.25,.5))+vec2f(k,12.));
      let level=noise(vec2f(floor(cells.y),k*7.14));
      let lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);
      let lit=(1.-g.sun.w)*mix(lamps,.166,fade);
      let shade=mix(vec3f(1.,.436,.153),vec3f(.7,.844,1.),smoothstep(.39,.87,room_cluster+.11*level));
      let coating=mix(vec3f(.025,.082,.113),vec3f(.052,.068,.072),.26+.46*level);
      if a.w-k>.3125 {
         // Low-glare tower at distances where the Blender veneer is culled.
         glass=(coating+c*.083)*(.52+.53*exposure)+sky*.072+shade*lit*1.41;
      }else{
         let horizonFade=smoothstep(17.,102.,p.y);
         let grazing=pow(1.-sat(abs(dot(n,view))),3.);
         glass=(coating+c*.083)*(.48+.77*exposure)+sky*(.101+.113*room+.24*grazing+.058*horizonFade)+shade*lit*1.41;
         if g.optics.x>.5 && mask>.025 && k!=3. {
            let film=facade_glass_sky(p,n,coating,light,fp,false,view,dir,sky);
            glass=mix(glass,film,select(.42,.69,k==1.||k==5.))+shade*lit*.54;
         }
      }
   }
   let sill=curb_line(panes.y-w.y,.025,fp/pitch.y);
   let mullion=curb_line(panes.x,.012,fp/pitch.x);
   let frame=select(vec3f(.203,.217,.231),vec3f(.424,.399,.342),k==4.);
   // A window reflects incoming radiance, even on the shaded side.
   let d=length(p-g.origin.xyz-g.eye.xyz);
   // M01: A. abs(n.y)<.58 keeps ground_radiance off its wet branch, so it
   // is albedo*transfer here. One evaluation serves wall and frame.
   let transfer=land_radiance(vec3f(1.),p,n,d,light,3.5,vec3f(0.));
   let wall=c*transfer;
   let frameLit=frame*transfer;
   let surface=mix(wall,glass,mask*(1.-.26*mullion))*(1.-.22*sill);
"""
# Without B, A must still call the original facade_glass.
A_NEW_NO_B = A_NEW.replace(
    "facade_glass_sky(p,n,coating,light,fp,false,view,dir,sky)",
    "facade_glass(p,n,coating,light,fp,false)",
)

# --------------------------------------------------------------------- B
B_OLD = """fn facade_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool)->vec3f{
 let eyeRay=normalize(p-g.origin.xyz-g.eye.xyz);
 let ray=reflect(eyeRay,n);
 // Twilight: reflections stay, the sunlit-pane and gloss terms go to zero.
 let nosun=no_direct_sun();
 let exposure=select(light*sat(dot(n,g.sun.xyz)),0.,nosun);
 var environment=window_sky(p,ray,exposure);
"""
B_NEW = """fn facade_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool)->vec3f{
 let eyeRay=normalize(p-g.origin.xyz-g.eye.xyz);
 let ray=reflect(eyeRay,n);
 let exposure=select(light*sat(dot(n,g.sun.xyz)),0.,no_direct_sun());
 return facade_glass_sky(p,n,tint,light,fp,framed,eyeRay,ray,window_sky(p,ray,exposure));
}
// M01: B. Callers that already hold window_sky(p,reflect(eyeRay,n),exposure)
// for the same light pass it in instead of evaluating the sky twice.
fn facade_glass_sky(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool,eyeRay:vec3f,ray:vec3f,sky:vec3f)->vec3f{
 // Twilight: reflections stay, the sunlit-pane and gloss terms go to zero.
 let nosun=no_direct_sun();
 let exposure=select(light*sat(dot(n,g.sun.xyz)),0.,nosun);
 var environment=sky;
"""

# --------------------------------------------------------------------- C
C_OLD = """ let cell=mix(noise(floor(uv)+floor(p.xz*.021)),.5,blur);
 let facing=select(sat(dot(n,g.sun.xyz))*sun,0.,no_direct_sun());
 let aperture=vec3f(.02,.044,.066)*(.56+cell)*(1.+facing*.35);
 let sash=frames*(.135+.68*facing);
 return mix(plaster,mix(aperture,sash,wood),mask);
}
"""
C_NEW = """ // M01: C. mix(plaster,x,0)==plaster. Openings only where a pane covers.
 if mask<=0. {return plaster;}
 let cell=mix(noise(floor(uv)+floor(p.xz*.021)),.5,blur);
 let facing=select(sat(dot(n,g.sun.xyz))*sun,0.,no_direct_sun());
 let aperture=vec3f(.02,.044,.066)*(.56+cell)*(1.+facing*.35);
 let sash=frames*(.135+.68*facing);
 return mix(plaster,mix(aperture,sash,wood),mask);
}
"""

# --------------------------------------------------------------------- D
D_OLD = """       let metal=s.paint.w==33.;
       let view=normalize(s.p-g.eye.xyz);
       let ray=reflect(view,n);
       let facing=sat(abs(dot(view,n)));
       let glint=pow(sat(dot(ray,g.sun.xyz)),68.)*sat(dot(n,g.sun.xyz));
       let rim=.046+.34*pow(1.-facing,4.);
       var finish=land_radiance(c,p,n,dist,light*vis,s.part,c);
       if metal {
"""
D_NEW = """       let metal=s.paint.w==33.;
       var finish=land_radiance(c,p,n,dist,light*vis,s.part,c);
       if metal {
          // M01: D. Sheen terms are only read by the anodized metal.
          let view=normalize(s.p-g.eye.xyz);
          let ray=reflect(view,n);
          let facing=sat(abs(dot(view,n)));
          let glint=pow(sat(dot(ray,g.sun.xyz)),68.)*sat(dot(n,g.sun.xyz));
          let rim=.046+.34*pow(1.-facing,4.);
"""

ALL = "ABCD"


def edits(parts):
    out = []
    if "A" in parts:
        out.append((DISTRICT, A_OLD, A_NEW if "B" in parts else A_NEW_NO_B))
    if "B" in parts:
        out.append((DISTRICT, B_OLD, B_NEW))
    if "C" in parts:
        out.append((DISTRICT, C_OLD, C_NEW))
    if "D" in parts:
        out.append((SCENE, D_OLD, D_NEW))
    return out


def _norm(parts):
    parts = ALL if parts is None else "".join(sorted(set(parts.upper()) & set(ALL)))
    if not parts:
        raise SystemExit("M01: no parts selected")
    return parts


def _run(root, parts, forward):
    root = pathlib.Path(root)
    parts = _norm(parts)
    texts = {}
    for rel in {e[0] for e in edits(parts)}:
        path = root / rel
        if not path.is_file():
            raise SystemExit(f"M01: missing {path}")
        texts[rel] = path.read_text()
    if forward:
        for rel, text in texts.items():
            if MARK in text:
                raise SystemExit(f"M01: {rel} already carries M01 edits; refusing to apply twice")
    for rel, old, new in edits(parts):
        src, dst = (old, new) if forward else (new, old)
        n = texts[rel].count(src)
        if n != 1:
            raise SystemExit(f"M01: anchor count {n}!=1 in {rel} for part edit starting {src.splitlines()[0]!r}")
        # dst may legitimately sit inside src (C wraps the old tail).
        if texts[rel].count(dst) != src.count(dst):
            raise SystemExit(f"M01: target already present in {rel}")
        texts[rel] = texts[rel].replace(src, dst)
    if not forward and parts == ALL:
        for rel, text in texts.items():
            if MARK in text:
                raise SystemExit(f"M01: {rel} still carries M01 edits after revert (other parts applied?)")
    for rel, text in texts.items():
        (root / rel).write_text(text)
    return parts


def apply(root, parts=None):
    """Rewrite root/graphics/shaders/{district,scene}.wgsl in place."""
    return _run(root, parts, True)


def revert(root, parts=None):
    """Exact inverse of apply() with the same parts."""
    return _run(root, parts, False)


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    parts = None
    if "--only" in args:
        i = args.index("--only")
        parts = args[i + 1].replace(",", "")
        del args[i:i + 2]
    back = "--revert" in args
    if back:
        args.remove("--revert")
    done = (revert if back else apply)(pathlib.Path(args[0]), parts)
    print(f"M01: {'reverted' if back else 'applied'} parts {done} under {args[0]}")
