from pathlib import Path
def patch(name,*repl):
 p=Path('graphics',name)
 s=p.read_text()
 for a,b in repl:
  assert s.count(a)==1,(a,s.count(a))
  s=s.replace(a,b)
 p.write_text(s)
patch('src/world.rs',
('    let gear = m.indices.split_off(m.cut as usize);','    m.indices.truncate(m.cut as usize);'),
('    m.indices.extend(gear);','''    // The coarse tire outline is eccentric by up to 10 cm. At low sun
    // its moving shadow can miss the wheel by half a metre. Decode only
    // the articulated groups of the medium mesh. Raster, the software
    // tree and the hardware vehicle AS consume this same ordered range.
    let gear = decode_from(include_bytes!("../assets/arc09-lod1.mesh"), 3);
    let first = m.vertices.len() as u32;
    m.vertices.extend(gear.vertices);
    m.indices.extend(gear.indices.into_iter().map(|v| first + v));'''),
('pub fn decode(data: &[u8]) -> Mesh {','''pub fn decode(data: &[u8]) -> Mesh {
    decode_from(data, 0)
}
fn decode_from(data: &[u8], first: u32) -> Mesh {'''),
('        cursor += 12;\n        let base = m.vertices.len() as u32;', '''        cursor += 12;
        if part < first {
            cursor += nv * 44 + ni * 4;
            continue;
        }
        let base = m.vertices.len() as u32;'''),
('        assert_eq!(&proxy.indices[proxy.cut as usize..], &base.indices[base.cut as usize..]);','''        let mid = decode(include_bytes!("../assets/arc09-lod1.mesh"));
        let gear = |m: &Mesh| m.indices[m.cut as usize..].iter().map(|&i| {
            let v = m.vertices[i as usize];
            (v.part as u8, v.p)
        }).collect::<Vec<_>>();
        let wheels = gear(&proxy);
        assert_eq!(wheels, gear(&mid));
        // Support distance over a full roll, independent of outlet order.
        for (id, y, z, r) in [(4,-1.70,-5.13,0.30),(6,-1.60,1.02,0.40),(8,-1.60,1.02,0.40)] {
            for step in 0..120 {
                let (a,b) = (step as f32 * std::f32::consts::TAU / 120.).sin_cos();
                let support = wheels.iter().filter(|v| v.0==id)
                    .map(|(_,p)| (p[1]-y)*a+(p[2]-z)*b).fold(f32::NEG_INFINITY, f32::max);
                assert!((support-r).abs() < 0.009, "gear {id} at {step}: {support}");
            }
        }'''))
patch('shaders/sun.wgsl',
(' let radius=clamp(depth*.00465/24.,.00093,.135);\n let z=v.z-.000037;', ''' // Close to touchdown the shadow is stretched along the sun. Preserve
 // strut detail at the wheels and broaden the filter over the long umbra.
 let landing=smoothstep(.90,.995,g.controls.w)*(1.-smoothstep(4.,12.,g.power.w));
 let spread=landing*(1.-smoothstep(35.,65.,depth));
 let texel=1./vec2f(textureDimensions(shadow_tex));
 let baseRadius=clamp(depth*.00465/24.,.00093,.135);
 let foot=texel*mix(.73,1.42,smoothstep(1.,9.,depth));
 let radius=mix(vec2f(baseRadius),max(foot,vec2f(baseRadius)),spread);
 let z=v.z-mix(.000037,.000008,spread);'''),
(' let count=select(5u,9u,depth>65.);',' let count=select(5u,9u,depth>65. || spread>0.);'))
patch('shaders/scene.wgsl',
('fn night_scene(s:Surface,p:vec3f,n:vec3f,fp:f32)->vec3f{','''// Airport ground only. The solar shadow can fall metres away at dusk.
// Sky occlusion stays at the actual wheels and fades with strut clearance.
// Coordinates are aircraft-relative in both the main view and its mirror.
fn gear_contact(local:vec3f)->f32{
 if g.canopy_origin.z>.5 || g.flap.w>.5 || g.controls.w<.9 || g.power.w>=9.
    || dot(local,local)>196. {return 1.;}
 let body=transpose(mat3x3f(g.body[0].xyz,g.body[1].xyz,g.body[2].xyz))*local;
 let d=body.xz/vec2f(2.65,7.5);
 let belly=.24*sq(1.-sat(dot(d,d)))*(1.-smoothstep(1.8,5.8,-body.y));
 var tire=0.;
 for(var i=0u;i<3u;i++){
    // Same pivots, stroke, wheel radii and nose extension as articulate().
    let nose=i==0u;
    let hub=vec3f(select(select(2.17,-2.17,i==1u),0.,nose),
        select(-1.60,-1.80,nose)+g.gear[i],select(1.02,-5.13,nose));
    let dz=local-(g.body*vec4f(hub,0.)).xyz;
    let gap=-dz.y-select(.40,.30,nose);
    let offset=body.xz-hub.xz;
    let falloff=1.-smoothstep(.015,.46,gap);
    let q=offset/vec2f(.56,.76);
    tire=max(tire,.68*sq(1.-sat(dot(q,q)))*falloff);
 }
 return 1.-smoothstep(.90,.995,g.controls.w)*(belly+(1.-belly)*tire);
}
fn night_scene(s:Surface,p:vec3f,n:vec3f,fp:f32)->vec3f{'''),
('return runway(ground,q,.5,0.,fp)*ambient*.60+field_light(q,fp);','return runway(ground,q,.5,0.,fp)*ambient*.60*gear_contact(s.p)+field_light(q,fp);'),
(' var vis=0.;\n if !nosun {\n    vis=flight_sun(s.p)*crown_sun(p,dist);',''' var vis=0.;
 var jet=1.;
 let landing=airport && (base || (s.part==1. && n.y>.9)) && g.controls.w>.90 && g.power.w<12.;
 if !nosun {
    let plane=flight_sun(s.p);
    if landing {jet=plane;}
    vis=select(plane,1.,landing)*crown_sun(p,dist);'''),
('      return tonemap(fog(land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb),s.p));','''      return tonemap(fog(ground_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb,jet,gear_contact(s.p)),s.p));'''),
(' let lit=land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb)*(1.-.18*select(s.occlusion.y,0.,base));',''' var contact=1.;
 if landing {contact=gear_contact(s.p);}
 let lit=ground_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb,jet,contact)*(1.-.18*select(s.occlusion.y,0.,base));'''))
patch('shaders/radiance.wgsl',
('fn land_radiance(albedo:vec3f,p:vec3f,n:vec3f,dist:f32,sunlit:f32,part:f32,transfer:vec3f)->vec3f{','''fn land_radiance(albedo:vec3f,p:vec3f,n:vec3f,dist:f32,sunlit:f32,part:f32,transfer:vec3f)->vec3f{
 return ground_radiance(albedo,p,n,dist,sunlit,part,transfer,1.,1.);
}
fn ground_radiance(albedo:vec3f,p:vec3f,n:vec3f,dist:f32,sunlit:f32,part:f32,transfer:vec3f,jet:f32,contact:f32)->vec3f{'''),
(' var lit=albedo*(max(ambient,vec3f(.036))+diffuse);',''' // A nearby aircraft occludes the beam, not the whole sky hemisphere.
 // Weight the correction continuously as the wheels leave the ground.
 let penumbra=(1.-jet)*smoothstep(.90,.995,g.controls.w)*(1.-smoothstep(4.,12.,g.power.w));
 let fill=ambient+sky*(.18*dusk*penumbra*visibility);
 var lit=albedo*(max(fill,vec3f(.036))*contact+diffuse*jet);'''))
