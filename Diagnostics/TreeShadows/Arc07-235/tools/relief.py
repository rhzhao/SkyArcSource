from patchlib import change,Path
f='src/world/lighting.rs'
change(f,'pub(crate) mod period;', 'pub(crate) mod period;\npub(crate) mod horizon;')
change(f,'let mut t = 16.;','let mut t = 5.;')
change(f,'for _ in 0..20 {','for _ in 0..36 {')
change(f,'v.y - 1.55) / (1.6 + 0.013 * t)','v.y - 0.85) / (0.74 + 0.0075 * t)')
change(f,'t = 1.37 * t + 6.;','t = 1.24 * t + 4.;')
change(f,'pub(crate) const RIDGE_SIDE:', '#[cfg(test)]\npub(crate) const RIDGE_SIDE:')
change(f,'pub(crate) fn reflected_ridges(', '#[cfg(test)]\npub(crate) fn reflected_ridges(')
f='src/world/reflection.rs'
change(f,'let mut t = 16.;','let mut t = 5.;')
change(f,'for _ in 0..20 {','for _ in 0..36 {')
change(f,'hi - q.y + 1.6 + 0.013 * t','hi - q.y + 0.74 + 0.0075 * t')
change(f,'t = t * 1.37 + 6.;','t = t * 1.24 + 4.;')
f='src/gpu.rs'
s=Path(f).read_text()
a=s.index('        // Reuse the survey')
b=s.index('        let land = Geometry::upload',a)
change(f,s[a:b],'''        // Freeze both visibility data and height texture from these same posts.
        let ridge_mask = {
            let data = world::lighting::horizon::build(heights, bake);
            let side = if data.len() == 1 {1} else {world::NODES as u32};
            bytes_map(gpu, side, w::TextureFormat::Rgba8Unorm, bytemuck::cast_slice(&data))
        };
''')
f='shaders/sun.wgsl'
s=Path(f).read_text()
a=s.index('// Sky-facing visibility for water')
b=s.index('@group(0) @binding(8)',a)
change(f,s[a:b],'''// Buildings can rise above the local horizon. Check their own height
// after the conservative city grid rejection.
fn ridge_eclipse(p:vec3f)->f32{
 if no_direct_sun(){return 0.;}
 let cell=vec2i(floor((p.xz+vec2f(2048.,7168.))/64.));
 if all(cell>=vec2i(0)) && all(cell<vec2i(128)){
    let h=blocks[arrayLength(&blocks)-16384u+u32(cell.x+128*cell.y)];
    if p.y>=select(h.y,h.x,g.sun.w>.5){return 0.;}
 }
 return horizon_shadow(p);
}

''')
f='shaders/common.wgsl'
a='fn district_shadow(p:vec3f)->f32{'
change(f,a,'''// Height of the incoming sunward envelope at the receiver. Interpolate
// heights, then compare to THIS surface (sea, lake, slope or elevated roof).
// RG and BA decode linearly, even across a carry in the high byte.
fn horizon_shadow(p:vec3f)->f32{
 if no_direct_sun() || any(abs(p.xz)>vec2f(24576.)){return 0.;}
 let dim=vec2f(textureDimensions(ridge_mask));
 let uv=(clamp(p.xz/49152.+.5,vec2f(0.),vec2f(1.))*(dim-1.)+.5)/dim;
 let bytes=textureSampleLevel(ridge_mask,repeat_samp,uv,0.);
 let packed=select(bytes.ba,bytes.rg,g.sun.y>.5);
 let y=dot(packed,vec2f(256.,1.))*(255./12.)-512.;
 return smoothstep(.25,2.25,y-p.y);
}
'''+a)
f='shaders/scene.wgsl'
s=Path(f).read_text()
a=s.index('fn water_shadow(')
b=s.index('// Short crests',a)
change(f,s[a:b],'''// Resolve short, steep lee faces near the waterline before the
// first full survey interval. Long shadows come from the sun sweep.
fn water_shadow(p:vec3f,depth:f32)->f32{
 if no_direct_sun(){return 0.;}
 var shade=horizon_shadow(p);
 if depth<28. && shade<1. && all(abs(p.xz)<vec2f(24560.)){
    for(var i=0;i<4;i++){
       let q=p+g.sun.xyz*(3.+5.*f32(i));
       shade=max(shade,smoothstep(.25,1.6,bed(q.xz)-q.y));
    }
 }
 return shade;
}
''')
s=Path(f).read_text()
a=s.index('    if v.part==7. {')
b=s.index('if v.part==86.',a)
change(f,s[a:b],'    ')
a=s.index(' // Twilight and night: no solar occlusion query')
b=s.index(' return Surface(g.vp*vec4f(p,1.),p,norm,vec4f(depth',a)
change(f,s[a:b],'')
change(f,'vec2f(eclipse,sun_visibility(', 'vec2f(0.,sun_visibility(')
change(f,'    vis=flight_sun(s.p)*(1.-.97*s.occlusion.x);','    vis=flight_sun(s.p)*(1.-.97*water_shadow(g.origin.xyz+s.p,depth));')
change(f,'    if s.part==7. || s.part==86. || s.part==89. {vis*=1.-.97*s.occlusion.x;}','    if s.part==7. {vis*=1.-.97*water_shadow(p,p.y-bed(p.xz));}\n    if s.part==86. || s.part==89. {vis*=1.-.97*s.occlusion.x;}')
change(f,' let exposure=select(select(1.,water_light(direct),period_has(PERIOD_LIT_WATER)),1.,nosun);',''' let exposure=select(select(1.,water_light(direct),period_has(PERIOD_LIT_WATER)),1.,nosun);
 // Dim the broad sunlit lobe at the shaded receiver. Never attenuate an
 // actual reflected hull or mountain a second time, nor a night reflection.
 let sky_light=select(mix(.55,1.,smoothstep(.02,.96,vis)),1.,nosun);''')
change(f,'sky*(.36+.177*swellTone)*exposure','sky*(.36+.177*swellTone)*exposure*sky_light')
change(f,'reflection*mirrorTint*sqrt(exposure)','reflection*mirrorTint*sqrt(exposure)*mix(sqrt(sky_light),1.,blocked)')
change(f,'let painted=vec4f(0.,0.,0.,select(select(v.c.y,v.c.x,g.sun.w>.5),0.,no_direct_sun()));','let painted=vec4f(0.,0.,0.,select(select(v.c.y,v.c.x,g.sun.w>.5),0.,no_direct_sun()));')
change(f,'    direct=sat(dot(n,g.sun.xyz))*(1.-.97*s.paint.w)','    direct=sat(dot(n,g.sun.xyz))*(1.-.97*ridge_shadow)')
change(f,' var cloud=1.;\n if !nosun {',' var cloud=1.;\n let ridge_shadow=max(s.paint.w,horizon_shadow(p));\n if !nosun {')
change(f,'let lit=rock*(1.-s.paint.w*.2)*(sunColor()*(direct*(1.19+.64*dusk)*cloud)','let lit=rock*(1.-ridge_shadow*.2)*(sunColor()*(direct*(1.19+1.08*dusk)*cloud)')
change(f,'   vis*=1.-.97*s.paint.w;\n   c*=1.-.2*s.paint.w;', '   let relief_shadow=max(s.paint.w,horizon_shadow(p));\n   vis*=1.-.97*relief_shadow;\n   c*=1.-.2*relief_shadow;')
f='shaders/reflections.wgsl'
s=Path(f).read_text();a=s.index('       if water && period_has(PERIOD_SUNSET_RIDGES)');b=s.index('       var shade=albedo',a)
change(f,s[a:b],'''       // Evaluate the actual reflected slope, not the water hit point.
       if sun>0. {sun*=1.-.97*horizon_shadow(vec3f(h.x,level,h.z));}
''')
