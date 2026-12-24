from patchlib import change,Path
f='shaders/common.wgsl'
a='@group(1) @binding(3) var district_depth:texture_depth_2d;'
change(f,a,a+'\n@group(1) @binding(4) var vessel_depth:texture_depth_2d;')
f='shaders/scene.wgsl'
s=Path(f).read_text()
a=s.index('   let bits=u32(v.c.w);',s.index('}else if v.part>=70.&&v.part<84.'))
b=s.index(' }else if v.part>9.5',a)
body=s[a:b]
change(f,body,'   world=vessel_position(v);\n')
a='@vertex fn settlement_vs(input:Survey)'
change(f,a,'''// Both passes use the same decoded waterline pivot, time and wave phase.
fn vessel_position(v:MeshIn)->vec3f{
 var world=v.p;
 if v.part>=70.&&v.part<84.{
'''+body+''' }
 return world;
}
// The 768 x 768 city directory is followed by the mooring directory.
// Each tile is a sphere in light space and has its own clear PCF border.
const FLEET:u32=589824u;
fn vessel_light(p:vec3f,slot:u32)->vec3f{
 let bound=blocks[FLEET+1u+slot];
 let d=(p-bound.xyz)/bound.w;
 let right=normalize(cross(g.sun.xyz,vec3f(0.,1.,0.)));
 let up=cross(right,g.sun.xyz);
 return vec3f(dot(d,right),dot(d,up),dot(d,g.sun.xyz));
}
fn vessel_uv(l:vec3f,slot:u32,side:u32)->vec2f{
 let corner=vec2f(f32(slot%side),f32(slot/side));
 return (corner+.5+l.xy*vec2f(.5,-.5))/f32(side);
}
@vertex fn vessel_vs(input:Survey,@builtin(instance_index) slot:u32)->@builtin(position) vec4f{
 let l=vessel_light(vessel_position(unpack_survey(input)),slot);
 let uv=vessel_uv(l,slot,u32(blocks[FLEET].y));
 return vec4f(uv*vec2f(2.,-2.)+vec2f(-1.,1.),.5-.5*l.z,1.);
}
fn vessel_sun(p:vec3f)->f32{
 if any(abs(p.xz)>=vec2f(24576.)){return 1.;}
 let header=blocks[FLEET];
 if header.x==0.{return 1.;}
 let cell=vec2u((p.xz+24576.)/256.);
 let span=blocks[u32(header.z)+cell.x+192u*cell.y];
 var clear=1.;
 for(var i=u32(span.x);i<u32(span.y);i++){
    let slot=u32(blocks[i].x);
    let l=vessel_light(p,slot);
    if l.z>=1. || any(abs(l.xy)>=vec2f(.98)){continue;}
    let uv=vessel_uv(l,slot,u32(header.y));
    // Receivers past the tile far plane are still behind the hull. Clamp
    // below the depth clear value so empty texels never become casters.
    let z=min(.99999,.5-.5*l.z-.018/blocks[FLEET+1u+slot].w);
    clear=min(clear,textureSampleCompareLevel(vessel_depth,shadow_sampler,uv,z));
 }
 return mix(.025,1.,clear);
}
'''+a)
a='    let water_world=g.origin.xyz+s.p;'
change(f,a,a+'\n    vis*=vessel_sun(water_world);')
f='src/gpu.rs'
change(f,'    district: w::TextureView,','    district: w::TextureView,\n    vessel_depth: w::TextureView,\n    vessel_pipe: w::RenderPipeline,\n    vessels: Vec<world::vessels::Vessel>,')
change(f,'    district: &w::TextureView,','    district: &w::TextureView,\n    vessel_depth: &w::TextureView,')
change(f,'            TextureView(district),','            TextureView(district),\n            TextureView(vessel_depth),')
change(f,'        let (blocks,street,avenues,base)=Self::upload_city(d,city);','        let vessels = city.vessels.clone();\n        let (blocks,street,avenues,base)=Self::upload_city(d,city);')
a='        let sh = group_layout('
change(f,a,'''        let vessel_depth = view(&attachment(
            d,
            [if night_only {1} else {world::vessels::side(vessels.len())};2],
            DEPTH,
            1,
            w::TextureUsages::TEXTURE_BINDING,
        ));
'''+a)
change(f,'                tex(w::TextureSampleType::Depth),\n            ],','                tex(w::TextureSampleType::Depth),\n                tex(w::TextureSampleType::Depth),\n            ],')
change(f,'&compare, &district);','&compare, &district, &vessel_depth);')
change(f,'            &self.district,\n        );','            &self.district,\n            &self.vessel_depth,\n        );')
change(f,'            district,\n','            district,\n            vessel_depth,\n            vessel_pipe: pipe("vessel_vs", "", &survey, false),\n            vessels,\n')
change(f,'                &terrain,\n                focus,','                &terrain,\n                s.p + eye,')
for axis in 'xz':change(f,'(focus.'+axis+' / 192.)','((s.p.'+axis+' + eye.'+axis+') / 192.)')
a='        for (is_scene, target, pipe) in ['
change(f,a,'''        if direct && !self.vessels.is_empty() {
            let mut pass = encoder.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("Moored hulls in sunlight"),
                color_attachments: &[],
                depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
                    view: &self.vessel_depth,
                    depth_ops: Some(shadow_depth),
                    stencil_ops: None,
                }),
                timestamp_writes: None,
                occlusion_query_set: None,
            });
            pass.set_pipeline(&self.vessel_pipe);
            pass.set_bind_group(0, &vehicle.group, &[]);
            self.places[0].bind(&mut pass);
            for (i, boat) in self.vessels.iter().enumerate() {
                let slot = i as u32;
                pass.draw_indexed(boat.indices.clone(), 0, slot..slot+1);
            }
        }
'''+a)
