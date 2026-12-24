import pathlib,os
d=pathlib.Path(os.environ['D'])
p=d/'bench210/graphics/shaders/scene.wgsl'
s=(pathlib.Path(os.environ['S'])/'src210/graphics/shaders/scene.wgsl').read_text()
old='if depth<24. {vis*=detail_sun(water_world,dist)*crown_sun(water_world,dist);}'
assert s.count(old)==1
new='''if depth<24. {vis*=detail_sun(water_world,dist)*select(crown_sun(water_world,dist),1.,g.leaf_center.w==2.);}
    if g.leaf_center.w==3. {return vec4f(select(0.,1.,depth<24.),clamp(depth/48.,0.,1.),crown_sun(water_world,dist),1.);}
    if g.leaf_center.w==4. {return vec4f(1.-.97*s.occlusion.x,s.occlusion.y,district_shadow(s.p),1.);}
'''
p.write_text(s.replace(old,new))
p=d/'bench210/graphics/src/apple/scene.rs'
s=p.read_text()
assert s.count('if self.eco_off')==1
key='// Select once for every encoder.'
p.write_text(s.replace(key,'u.leaf_center[3]=std::env::var("PROBE_LEVEL").unwrap().parse().unwrap();\n        '+key))
p=d/'bench210/graphics/src/apple/review.rs'
s=p.read_text().split('#[test]\n#[ignore = "sea receiver')[0]
s=s.replace('for id in 1..=28usize {','for id in [8usize,22] {').replace('for (rep,seq) in order.iter().enumerate(){','for (rep,seq) in order.iter().enumerate(){ if rep>0 {continue;}').replace('for k in -2i32..n {','for k in -2i32..1 {')
p.write_text(s)
