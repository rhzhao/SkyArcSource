from pathlib import Path
import os
d=Path(os.environ['D'])
p=Path('graphics/native_shaders.rs');s=(d/'orig/native_shaders.rs').read_text()
s=s.replace(' fn nativeHit(rayStart:', ' fn reflectedHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return nativeScene.xy;}\n fn nativeHit(rayStart:',1)
a=' fn nativeHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}'
s=s.replace(a,a+'\n'+a.replace('nativeHit','reflectedHit'))
s=s.replace('            ("nativeScene", "nativeHit"),','            ("nativeScene", "nativeHit"),\n            ("nativeScene", "reflectedHit"),').replace('if !query.ends_with("Any") {','if !query.ends_with("Any") && query != "reflectedHit" {')
s=s.replace('let mut implementation = include_str!("src/apple/intersection.metal").to_string();','''let mut implementation = if query == "reflectedHit" {
                include_str!("src/apple/reflected_hit.metal")
            } else {
                include_str!("src/apple/intersection.metal")
            }.to_string();''')
s=s.replace('    println!("cargo:rerun-if-changed=src/apple/intersection.metal");','    println!("cargo:rerun-if-changed=src/apple/intersection.metal");\n    println!("cargo:rerun-if-changed=src/apple/reflected_hit.metal");')
p.write_text(s)
p=Path('graphics/src/apple/lighting.wgsl');s=(d/'orig/lighting.wgsl').read_text().replace('let h=nativeHit(p,ray,limit,.11);','var h=nativeHit(p,ray,limit,.11);').replace('let tint=material(h.y);','''var tint=material(h.y);
 if (u32(tint.w)>>16u)==50u {
    let other=reflectedHit(p,ray,min(limit,h.x+.002),max(.11,h.x-.002));
    if other.y>=0. && (other.x<h.x || (other.x==h.x && other.y<h.y)) {
        h=other;
        tint=material(h.y);
    }
 }''');p.write_text(s)
m=(d/'short.metal').read_text()
m=m[:m.index('    intersector<')] + m[m.index('    intersection_params'):]
m=m.replace('float closest = hit.distance;', 'float closest = r.max_distance;').replace('uint index = hit.primitive_id;', 'uint index = 0xffffffffu;').replace('float(index)', 'index == 0xffffffffu ? -1.0f : float(index)')
Path('graphics/src/apple/reflected_hit.metal').write_text(m)
