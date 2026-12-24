import hashlib, pathlib, sys
J=pathlib.Path(sys.argv[1]); M=pathlib.Path(sys.argv[2])
segs=[("s2_sky","// ---- Twilight (sun centre","// Integrate the visible chord","old_s2"),
      ("s3_fog","fn fog(c:vec3f,p:vec3f)->vec3f{","struct Quad {","old_s3"),
      ("s4_clouds","// Coordinates remain anchored to the survey",None,"old_s4")]
out=[]
for name,start,end,old in segs:
    o=(J/f"{old}.wgsl").read_text()
    n=(M/"src"/f"{name}.wgsl").read_text()
    out.append((name,start,end,hashlib.sha256(o.encode()).hexdigest(),len(o),n))
tpl=(J/"patch_tpl.py").read_text()
body="SEGMENTS = [\n"
for name,start,end,h,l,n in out:
    body+=f"    ({name!r}, {start!r}, {end!r}, {h!r}, {l}, r'''{n}'''),\n"
body+="]\n"
(M/"patch.py").write_text(tpl.replace("#@SEGMENTS@\n",body))
