from pathlib import Path
p=Path('graphics/shaders/common.wgsl')
s=p.read_text()
a=s.index(' var u=p;var s=0.')
b=s.index(' return s;',a)
s=s[:a]+''' // Five octaves with fixed coordinates and weights. Keep the original
 // multiply/add order, avoiding a per-octave loop barrier in Metal.
 let u1=r*p+1.43;
 let u2=r*u1+1.43;
 let u3=r*u2+1.43;
 let u4=r*u3+1.43;
 var s=.53*noise(p);
 s+=.265*noise(u1);
 s+=.1325*noise(u2);
 s+=.06625*noise(u3);
 s+=.033125*noise(u4);
'''+s[b:]
p.write_text(s)
