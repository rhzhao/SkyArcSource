// R3 keeps spatially local material integrals invariant across tile changes.
// Frame.zw is the positive side normal. Distances use the renderer's world origin.
struct A2Material {wall:vec4f, pane:vec4f, optics:vec4f, weight:f32}
fn a2_absent(tile:vec4f)->bool {
 let d=tile.xyz-g.origin.xyz-g.eye.xyz;
 return dot(d,d)>tile.w*tile.w;
}
// Only the optional supplemental warm emission fades. It reaches zero at
// the geometric cutoff from OUTSIDE, before the non-emissive pane returns.
fn a2_emission(tile:vec4f)->f32 {
 let d=tile.xyz-g.origin.xyz-g.eye.xyz;
 return smoothstep(sq(tile.w),sq(tile.w+96.),dot(d,d));
}
fn a2_material(key:f32,p:vec3f,n:vec3f)->A2Material {
 var m=A2Material(vec4f(0.),vec4f(0.),vec4f(0.),0.);
 if key<.5 || g.origin.w!=0. || g.optics.x!=1. || g.canopy_origin.z!=0. || g.flap.w!=0. || g.seat.z< -5. {return m;}
 let end=arrayLength(&flightTree);
 let span=u32(round(key))*33u;
 if span<33u || span>end {return m;}
 let head=end-span;
 let frame=flightTree[head];
 let axial=abs(dot(n.xz,frame.zw))>.70710678;
 let normal=select(vec2f(-frame.w,frame.z),frame.zw,axial);
 let flip=dot(p.xz-frame.xy,normal)<0.;
 let side=select(2u,0u,axial)+select(0u,1u,flip);
 let first=head+1u+8u*side;
 let left=flightTree[first];
 if left.w<=0. {return m;}
 var slot=first;
 var missing=a2_absent(left);
 var lamp=1.;
 if A2_WARM {lamp=a2_emission(left);}
 var metadata=flightTree[first+3u];
 if metadata.w<128. {
    let tangent=select(vec2f(-normal.y,normal.x),vec2f(normal.y,-normal.x),flip);
    let right=dot(p.xz-frame.xy,tangent)>=metadata.w;
    let other=flightTree[first+7u];
    let absentRight=a2_absent(flightTree[first+4u]);
    let mixed=(u32(other.w)&select(1u,2u,right))!=0u;
    // An interleaved strip retains a fixed profile while either contributing
    // cladding is missing. A clean cut only consults its own parent's state.
    missing=select(select(missing,absentRight,right),missing||absentRight,mixed);
    if A2_WARM {
       let lampRight=a2_emission(flightTree[first+4u]);
       lamp=select(select(lamp,lampRight,right),max(lamp,lampRight),mixed);
    }
    if right {slot+=4u;metadata=other;}
 }
 if !missing {return m;}
 let wall=flightTree[slot+1u];
 let pane=flightTree[slot+2u];
 let total=wall.w+pane.w;
 if total>0. {
    m.weight=min(1.,total);
    m.wall=wall/total;
    m.pane=pane/total;
    m.optics=vec4f(metadata.xyz/total,lamp);
 }
 return m;
}
// Keep the intended area when either half-width saturates at half a pitch.
fn a2_mask(w:vec2f,ratio:f32,panes:vec2f,aa:vec2f,fade:f32)->f32 {
 if ratio<=0. {return 0.;}
 if ratio>=1. {return 1.;}
 let x=clamp(sqrt(ratio*w.x/w.y),ratio,1.);
 let halfWidth=.5*vec2f(x,ratio/max(x,.00001));
 let band=1.-smoothstep(halfWidth-aa,halfWidth+aa,panes);
 return mix(band.x*band.y,ratio,fade);
}
fn a2_light(m:A2Material,p:vec3f,n:vec3f)->vec3f {
 let cosine=sat(abs(dot(normalize(p-g.eye.xyz-g.origin.xyz),n)));
 let fresnel=.055+.945*pow(1.-cosine,5.);
 let occupied=m.optics.x/max(m.pane.w,.0001);
 return vec3f(.63,.34,.14)*occupied*sq(1.-g.sun.w)*(1.-fresnel);
}
// Far aperture approximation. Coupled to this frame's sky, sun, weather,
// tint and view. Omit the secondary city ray, clouds and the gloss lobe.
fn a2_sky(p:vec3f,n:vec3f,ray:vec3f,tint:vec3f,sky:vec3f,exposure:f32)->vec3f {
 let cosine=sat(abs(dot(ray,n)));
 let fresnel=.055+.945*pow(1.-cosine,5.);
 let clear=1.-smoothstep(.049,.084,tint.r);
 let face=.25+.39*clear;
 let back=(tint*(.28+.23*g.sun.w)+vec3f(.009,.016,.021))*(.5+.71*exposure);
 var env=sky;
 if ray.y<0. {env=mix(vec3f(.042,.097,.105),sky,smoothstep(-.04,.06,ray.y));}
 return mix(back,env*(1.-twilight()*(.43-.52*smoothstep(0.,.46,exposure))),mix(face,.965,fresnel));
}
fn a2_wood(m:A2Material,stock:vec3f,p:vec3f,n:vec3f,d:f32,light:f32,fp:f32)->vec3f {
 // Use total glass fraction G. Of the remaining 1-G area, the projected
 // trim contributes (F-G)/(1-G). Both fractions are local to this region.
 let ratio=m.pane.w*m.weight;
 var solid=stock;
 if m.wall.w>0. {
    let trim=land_radiance(m.wall.rgb/m.wall.w,p,n,d,light,3.5,vec3f(0.));
    solid=mix(stock,trim,sat((m.weight-ratio)/max(.00001,1.-ratio)));
 }
 if ratio<=0. {return solid;}
 let pitch=vec2f(2.55,3.35);
 let tangent=normalize(vec2f(n.z,-n.x)+vec2f(.00001));
 let cells=vec2f(dot(p.xz,tangent),p.y)/pitch;
 let panes=abs(fract(cells)-.5);
 let aa=clamp(vec2f(.55*fp)/pitch,vec2f(.005),vec2f(.45));
 let fade=smoothstep(.75,3.8,fp);
 let aperture=a2_mask(vec2f(.29,.36),ratio,panes,aa,fade);
 if aperture<=0. {return solid;}
 let tint=m.pane.rgb/m.pane.w;
 var glass=vec3f(0.);
 // Filtered area is nonzero even on the pier. Only resolved interiors
 // justify adding an intersection that the original wood never requested.
 if !A2_LIGHT && aperture>.025 && fade<.5 && aperture>.5 {
    glass=facade_glass(p,n,tint,light,fp,false);
 }else{
    let ray=reflect(normalize(p-g.origin.xyz-g.eye.xyz),n);
    let exposure=select(sat(dot(n,g.sun.xyz))*light,0.,no_direct_sun());
    glass=a2_sky(p,n,ray,tint,window_sky(p,ray,exposure),exposure);
 }
 return mix(solid,glass+a2_light(m,p,n),aperture);
}
