"""S04 road/runway: exact zero-contribution skips. apply(root) edits only a copy."""
import pathlib

MARK = "// S04:"
EDITS = {
 "graphics/shaders/city_rays.wgsl": [(
"""   let b=blocks[index];
   if blocks[index+2u].w<0. {continue;}
   let halfSize=blocks[index+1u];
   let u=vec2f(b.w,halfSize.w);
   let q=p.xz-b.xz;
   let along=vec2f(dot(q,u),dot(q,vec2f(-u.y,u.x)));
   let gap=max(abs(along)-halfSize.xz,vec2f(0.));
   let above=p.y-b.y-halfSize.y;
   let below=b.y-halfSize.y-p.y;
   let weight=(1.-smoothstep(.0,1.2,above))*(1.-smoothstep(1.,4.,below));
   // Soft rectangular lot boundaries share the exact house orientation.
   // Only ground pixels use the paving and planted-bed masks.
   let edge=max(gap.x,gap.y);
""",
"""   let b=blocks[index];
   let halfSize=blocks[index+1u];
   let above=p.y-b.y-halfSize.y;
   let below=b.y-halfSize.y-p.y;
   // S04: weight is exactly 0 here, the box leaves all three outputs unchanged.
   if above>=1.2 || below>=4. {continue;}
   let u=vec2f(b.w,halfSize.w);
   let q=p.xz-b.xz;
   let along=vec2f(dot(q,u),dot(q,vec2f(-u.y,u.x)));
   let gap=max(abs(along)-halfSize.xz,vec2f(0.));
   // Soft rectangular lot boundaries share the exact house orientation.
   // Only ground pixels use the paving and planted-bed masks.
   let edge=max(gap.x,gap.y);
   // S04: apron+.31<4.95, width<3.44, reach<=4.99<=length(gap): exact identity.
   if edge>=5. {continue;}
   if blocks[index+2u].w<0. {continue;}
   let weight=(1.-smoothstep(.0,1.2,above))*(1.-smoothstep(1.,4.,below));
""")],
 "graphics/shaders/district.wgsl": [(
""" let repair=1.-smoothstep(.91,1.01,abs(fract(st.x*.028+.009*grain)-.5)*2.);
 color*=1.-.115*near*repair*step(.69,asphalt_patch);
 let tar=noise(st*vec2f(.041,.76)+.26*asphalt_patch);
 let resurfaced=noise(floor(st*vec2f(.054,.34))+.047);
""",
""" // S04: near==0 (fp>=1.8) gives these layers exactly zero weight.
 var repair=0.;var tar=.5;var resurfaced=.5;
 if near>0. {
   repair=1.-smoothstep(.91,1.01,abs(fract(st.x*.028+.009*grain)-.5)*2.);
   tar=noise(st*vec2f(.041,.76)+.26*asphalt_patch);
   resurfaced=noise(floor(st*vec2f(.054,.34))+.047);
 }
 color*=1.-.115*near*repair*step(.69,asphalt_patch);
""")],
 "graphics/shaders/scene.wgsl": [(
""" let crack=noise(vec2f(q.x*.54+noise(q*.455),q.y*.014));
""",
""" // S04: near==0 (fp>=1.35) gives crack, rubber, line and strip zero weight.
 var crack=0.;
 if near>0. {crack=noise(vec2f(q.x*.54+noise(q*.455),q.y*.014));}
"""),(
"""   let track=abs(p.x-3.61+noise(q*.02)*.59);
   let rubber=1.-smoothstep(.18,.5+aa,track);
   let line=1.-smoothstep(.018,.034+aa,abs(track-.43));
   let strip=noise(vec2f(p.x*14.,q.y*.15));
""",
"""   var rubber=0.;var line=0.;var strip=0.;
   if near>0. {
     let track=abs(p.x-3.61+noise(q*.02)*.59);
     rubber=1.-smoothstep(.18,.5+aa,track);
     line=1.-smoothstep(.018,.034+aa,abs(track-.43));
     strip=noise(vec2f(p.x*14.,q.y*.15));
   }
""")],
}
CLEAR = ("g.sun.w", "g.climate.x", "g.atmosphere.x")


def _texts(root):
    return {r: (root / r).read_text() for r in EDITS}


def apply(root: pathlib.Path) -> None:
    root = pathlib.Path(root)
    if "Diagnostics/Sprint217/proof" in str(root.resolve()):
        raise RuntimeError("refusing to touch D/proof")
    src = _texts(root)
    out = {}
    for rel, edits in EDITS.items():
        t = src[rel]
        if MARK in t:
            raise RuntimeError(f"S04 already applied: {rel}")
        before = [t.count(k) for k in CLEAR]
        for old, new in edits:
            if t.count(old) != 1:
                raise RuntimeError(f"anchor not unique ({t.count(old)}) in {rel}")
            t = t.replace(old, new)
        if [t.count(k) for k in CLEAR] != before:
            raise RuntimeError(f"clear-read count changed in {rel}")
        out[rel] = t
    for rel, t in out.items():  # write only after every check passed
        (root / rel).write_text(t)
