from pathlib import Path
import os
p=Path('graphics/shaders/scene.wgsl')
s=(Path(os.environ['D'])/'landing_base'/p.name).read_text()
def sub(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
sub(' let grain=noise3(p*vec3f(.67,.88,.59));','')
sub(' let bands=noise(vec2f(.096*q.x,.37*q.y+1.18*scree));\n let fine=1.+(1.-smoothstep(.7,6.,foot))*(.59*(bands-.5)+.34*(grain-.5));',''' var fine=1.;
 if foot<6. {
    let grain=noise3(p*vec3f(.67,.88,.59));
    let bands=noise(vec2f(.096*q.x,.37*q.y+1.18*scree));
    fine=1.+(1.-smoothstep(.7,6.,foot))*(.59*(bands-.5)+.34*(grain-.5));
 }''')
sub(' let ridge=mix(grass*trees,crags(p,scale)*(.65+.48*v+.31*c),rock);',''' var ridge=grass*trees;
 if rock>0. {ridge=mix(ridge,crags(p,scale)*(.65+.48*v+.31*c),rock);}''')
sub('   let strata=fbm(vec2f((p.x-p.z)*.02,(p.y+p.x*.037+p.z*.17)*.151));\n   c*=.4+v*.45+rock_detail*.27;\n   c*=mix(1.,.49+cliff*.52+strata*.44,rock);','''   c*=.4+v*.45+rock_detail*.27;
   if rock>0. {
      let strata=fbm(vec2f((p.x-p.z)*.02,(p.y+p.x*.037+p.z*.17)*.151));
      c*=mix(1.,.49+cliff*.52+strata*.44,rock);
   }''')
sub('   let outcrop=crags(p,footprint)*(.61+.57*gulley+.35*v);\n   c=mix(c,outcrop,.84*rock*(1.-smoothstep(890.,1270.,p.y-400.*rock+(v-.5)*262.)));','''   let rockWeight=.84*rock*(1.-smoothstep(890.,1270.,p.y-400.*rock+(v-.5)*262.));
   if rockWeight>0. {
      let outcrop=crags(p,footprint)*(.61+.57*gulley+.35*v);
      c=mix(c,outcrop,rockWeight);
   }''')
sub('   if dist>2170.&&!airport{','''   // Keep the derivative footprint computed before branching. The two
   // terrain paths crossfade only beyond 3290 metres.
   if dist>3290.&&!airport{''')
sub('fn hills(s:Surface)->vec4f{','''fn hills(s:Surface)->vec4f{return hills_filtered(s,max(.01,length(fwidth(s.local))));}
fn hills_filtered(s:Surface,footprint:f32)->vec4f{''')
sub(' let footprint=max(.01,length(fwidth(s.local)));\n if at_night(){',' if at_night(){')
sub(')),hills(s),smoothstep(3290.', ')),hills_filtered(s,footprint),smoothstep(3290.')
beg=s.index('    if s.paint.w==51. {',s.index('fn landscape('))
end=s.index('    let material=round(s.paint.w);',beg)
special=s[beg:end]
sub(special,'')
sub(' var c=s.paint.rgb;\n let shade=fbm',' let shade=fbm')
sub(' var jet=1.;',''' var jet=1.;
 var c=s.paint.rgb;
 // Animated water, drops, emitters and unlit sky panels do not consume
 // visibility. Only glass with zero direct response can skip a shadow
 // query on its back side. Masonry still uses the ambient shadow term.
 var needsLight=!nosun;
 if s.part==3.5 {
'''+special+'''    let k=round(s.paint.w);
    if (k==32. || k==37. || k==63.) && dot(n,g.sun.xyz)<=0. {needsLight=false;}
 }''')
sub(' if !nosun {\n    let plane=flight_sun(s.p);',' if needsLight {\n    let plane=flight_sun(s.p);')
sub(' let shade=fbm(p.xz*.00073);\n let light=select((.9+.1*shade)*sun_visibility(p),1.,nosun);',''' var light=1.;
 if needsLight {light=(.9+.1*fbm(p.xz*.00073))*sun_visibility(p);}''')
p.write_text(s)
