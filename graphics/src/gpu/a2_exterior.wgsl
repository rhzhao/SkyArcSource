// R4 uses a fixed aperture shape with separate owner shares for paint,
// clear glazing and low-glare glazing. Never resize the procedural windows
// just because another source tile came back into range.
// Frame.zw is the positive side normal. Distances use the renderer's world origin.
struct A2Material {
 wall:vec4f, pane:vec4f, optics:vec4f, weight:f32,
 // coverage = full glass fraction, absent trim share, absent glazing share
 coverage:vec3f, matte:vec3f, suite:vec2f
}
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
 var m:A2Material;
 if key<.5 || g.origin.w!=0. || g.optics.x!=1. || g.canopy_origin.z!=0. || g.flap.w!=0. || g.seat.z< -5. {return m;}
 let end=arrayLength(&flightTree);
 let stride=select(33u,34u,A2_WARM);
 let span=u32(round(key))*stride;
 if span<stride || span>end {return m;}
 let head=end-span;
 let frame=flightTree[head];
 let axial=abs(dot(n.xz,frame.zw))>.70710678;
 let normal=select(vec2f(-frame.w,frame.z),frame.zw,axial);
 let flip=dot(p.xz-frame.xy,normal)<0.;
 let side=select(2u,0u,axial)+select(0u,1u,flip);
 let first=head+1u+8u*side;
 let left=flightTree[first];
 if left.w<=0. {return m;}
 let absentA=a2_absent(left);
 var absentB=false;
 var zone=0u;
 var metadata=flightTree[first+3u];
 var extra=0u;
 var lampA=1.;
 var lampB=1.;
 if A2_WARM {lampA=a2_emission(left);}
 if metadata.w<128. {
    let second=flightTree[first+4u];
    absentB=a2_absent(second);
    if !absentA && !absentB {return m;}
    let tangent=select(vec2f(-normal.y,normal.x),vec2f(normal.y,-normal.x),flip);
    let right=dot(p.xz-frame.xy,tangent)>=metadata.w;
    let other=flightTree[first+7u];
    extra=u32(other.w);
    if extra==0u && !select(absentA,absentB,right) {return m;}
    if A2_WARM {lampB=a2_emission(second);}
    if right {zone=1u;metadata=other;}
 }else if !absentA {return m;}
 let slot=first+4u*zone;
 let fullWall=flightTree[slot+1u];
 let fullPane=flightTree[slot+2u];
 let total=fullWall.w+fullPane.w;
 if total<=0. {return m;}
 var wall=fullWall;
 var pane=fullPane;
 var optics=metadata.xyz;
 var matte=vec3f(0.);
 var lamp=select(lampA,lampB,zone==1u);
 if optics.z>0. {
    if optics.z<fullPane.w {extra=u32(flightTree[first+7u].w);}
    else {matte=fullPane.rgb;}
 }
 // Extra rows precede all box headers, never the original BVH data. They
 // exist for interleaved owners and for regions mixing 49 with other glass.
 if extra>0u {
    if extra>head || extra<10u {return m;}
    let aux=head-extra;
    let contribution=aux+4u*zone;
    if optics.z>0. {matte=flightTree[aux+8u+zone].rgb;}
    if absentA!=absentB {
       let aWall=flightTree[contribution];
       let aPane=flightTree[contribution+1u];
       let aOptics=flightTree[contribution+2u].xyz;
       var aMatte=vec3f(0.);
       if optics.z>0. {aMatte=flightTree[contribution+3u].rgb;}
       wall=select(fullWall-aWall,aWall,absentA);
       pane=select(fullPane-aPane,aPane,absentA);
       optics=select(optics-aOptics,aOptics,absentA);
       matte=select(matte-aMatte,aMatte,absentA);
       lamp=select(lampB,lampA,absentA);
    }else if A2_WARM {
       let aPane=flightTree[contribution+1u];
       let aOptics=flightTree[contribution+2u].xyz;
       let unframed=fullPane.w-optics.y-optics.z;
       let fraction=sat((aPane.w-aOptics.y-aOptics.z)/max(unframed,.00001));
       lamp=mix(lampB,lampA,fraction);
    }
 }
 if wall.w+pane.w<=0. {return m;}
 m.weight=min(1.,total);
 m.coverage=vec3f(fullPane.w/total,sat(wall.w/max(fullWall.w,.00001)),sat(pane.w/max(fullPane.w,.00001)));
 m.wall=wall/total;
 m.pane=pane/total;
 m.optics=vec4f(optics/total,lamp);
 m.matte=matte/total;
 // A signed plane offset disambiguates stacked setbacks with the same
 // center. Read the survey value, never a fragment derivative or table key.
 if A2_WARM {
    let outward=select(normal,-normal,flip);
    let facing=select(select(0.,1.,outward.x<0.),select(2.,3.,outward.y<0.),abs(outward.y)>abs(outward.x));
    let plane=flightTree[head+33u][side];
    m.suite=round(frame.xy*16.)*4.+vec2f(facing,plane);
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
// Each material gets its own source tint. A real 49 is always low glare,
// independent of the tag on the wall behind it. trace is the fraction of
// the normal glazing that should use the costly reflection.
fn a2_glazing(m:A2Material,p:vec3f,n:vec3f,ray:vec3f,sky:vec3f,light:f32,exposure:f32,fp:f32,trace:f32)->vec3f {
 let clear=max(0.,m.pane.w-m.optics.z);
 var result=vec3f(0.);
 if m.optics.z>0. {
    let soft=sky_from(p,ray)*.092+vec3f(.008,.012,.018);
    result=soft*m.optics.z+m.matte*(.34+.12*sat(n.y));
 }
 if clear>.00001 {
    let tint=clamp((m.pane.rgb-m.matte)/clear,vec3f(0.),vec3f(1.));
    let weight=select(trace,0.,A2_LIGHT);
    var glass=vec3f(0.);
    if weight>0. {glass=facade_glass(p,n,tint,light,fp,false);}
    if weight<1. {glass=mix(a2_sky(p,n,ray,tint,sky,exposure),glass,weight);}
    result+=clear*glass;
 }
 return result/m.pane.w+a2_light(m,p,n);
}
fn a2_wood(m:A2Material,stock:vec3f,p:vec3f,n:vec3f,d:f32,light:f32,fp:f32)->vec3f {
 let ratio=m.coverage.x*m.weight;
 var solid=stock;
 if m.wall.w>0. {
    let trim=land_radiance(m.wall.rgb/m.wall.w,p,n,d,light,3.5,vec3f(0.));
    solid=mix(stock,trim,sat(m.wall.w*m.weight/max(.00001,1.-ratio)));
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
 if m.pane.w<=0. {return mix(solid,stock,aperture);}
 let ray=reflect(normalize(p-g.origin.xyz-g.eye.xyz),n);
 let exposure=select(sat(dot(n,g.sun.xyz))*light,0.,no_direct_sun());
 // Fade the lobe continuously to zero before dropping its evaluation.
 let trace=smoothstep(.40,.65,aperture)*(1.-smoothstep(.35,.60,fade));
 let glass=a2_glazing(m,p,n,ray,window_sky(p,ray,exposure),light,exposure,fp,trace);
 return mix(solid,mix(stock,glass,m.coverage.z),aperture);
}
