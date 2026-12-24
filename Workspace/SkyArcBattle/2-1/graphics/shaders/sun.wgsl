// Trace parallel rays once over the aircraft footprint, independent of
// camera resolution and number of receivers. Store nearest solar distance
// in the otherwise unused depth attachment; no raster caster in RT mode.
@fragment fn solar_depth(q:Quad)->@builtin(frag_depth) f32 {
 let sun=g.sun.xyz;
 let right=normalize(cross(vec3f(0.,1.,0.),sun));
 let up=cross(sun,right);
 let inv=transpose(mat3x3f(g.body[0].xyz,g.body[1].xyz,g.body[2].xyz));
 let o=inv*(sun*32.+12.*(right*q.uv.x+up*q.uv.y));
 let r=inv*(-sun);
 var best=Bounce(2250.,vec3f(0.),0.);
 let groupCount=select(select(3u,9u,g.controls.w>.01),1u,g.flap.w>.5);
 for(var k=0u;k<groupCount;k++){
    let id=select(k,k+5u,k>=3u);
    var a=o;var b=r;
    if id>=8u {
       // Invert the mesh transforms of the three retractable struts
       // and wheels, preserving the ray parameter for nonuniform stretch.
       let i=(id-8u)/2u;
       let side=select(select(1.,-1.,i==1u),0.,i==0u);
       let hub=wheel_hub(i);
       let pivot=vec3f(side*1.7,-.27,hub.z);
       let fold=1.-smoothstep(.015,.985,g.controls.w);
       let stroke=g.gear[i]+.213*fold*fold-select(.0,.10,i==0u);
       let len=select(1.33,1.43,i==0u);
       a-=pivot+vec3f(0.,select(.087,.204,i==0u)*fold,0.);
       if i==0u {
          a=vec3f(a.x,rotate(a.yz,-1.74*fold));
          b=vec3f(b.x,rotate(b.yz,-1.74*fold));
       }else{
          a=vec3f(rotate(a.xy,side*1.89*fold),a.z);
          b=vec3f(rotate(b.xy,side*1.89*fold),b.z);
       }
       if id%2u==1u{
          let spin=g.gear.w/hub.w;
          a=vec3f(a.x,rotate(a.yz+vec2f(len-stroke,0.),spin)-vec2f(len,0.));
          b=vec3f(b.x,rotate(b.yz,spin));
       }else{
          a.y/=1.-stroke/len;b.y/=1.-stroke/len;
       }
       a+=pivot;
    }else if id>0u {
       let joint=aircraft_hinge(id);
       let tilt=-joint.z;
       a=vec3f(a.x,rotate(a.yz-joint.xy,tilt)+joint.xy);
       b=vec3f(b.x,rotate(b.yz,tilt));
    }
    best=flight_hit(id,a,b,b,best,false);
 }
 return sat((best.d-.01)/2249.99);
}
// A local receiver needs a small slope-dependent offset and a single
// bilinear comparison. Only distant receivers need the expanding solar disc.
fn fuselage_sun(p:vec3f,n:vec3f,nl:f32)->f32{
 if no_direct_sun(){return 1.;}
 let pitch=2.*g.craft.w/f32(textureDimensions(shadow_tex).x);
 let v=g.light*vec4f(p+n*pitch*(1.14-.55*nl),1.);
 let uv=.5+v.xy*vec2f(.5,-.5);
 let bias=(.061+pitch*.68/max(.099,nl))/2249.99;
 let lit=textureSampleCompareLevel(shadow_tex,shadow_sampler,uv,i32(g.craft.x),v.z-bias);
 return smoothstep(.08,.92,lit);
}
// Sunlight left at a receiver by every aircraft above it. Each one owns a
// layer of the depth array, centred on its own position.
fn flight_sun(local:vec3f)->f32{
 if g.canopy_origin.z>.5 || no_direct_sun(){return 1.;}
 var lit=1.;
 let count=u32(fleet.head.x);
 for(var i=0u;i<count;i++){
    let craft=fleet.crafts[i];
    if craft.info.x<.5 {continue;}
    let offset=select(local+(g.origin.xyz-craft.p.xyz),local,i==0u);
    lit*=craft_sun(offset,i,craft.p.w);
 }
 return lit;
}
fn craft_sun(local:vec3f,layer:u32,extent:f32)->f32{
 let sun=g.sun.xyz;
 let depth=-dot(local,sun);
 let radial=local+depth*sun;
 if depth< -extent || depth>2200. || dot(radial,radial)>sq(extent+depth*.00465) {return 1.;}
 let v=g.light*vec4f(local,1.);
 let uv=v.xy*(12./extent)*vec2f(.5,-.5)+.5;
 // Close to touchdown the shadow is stretched along the sun. Preserve
 // strut detail at the wheels and broaden the filter over the long umbra.
 let landing=select(0.,smoothstep(.90,.995,g.controls.w)*(1.-smoothstep(4.,12.,g.power.w)),g.flap.w<.5 && layer==0u);
 let spread=landing*(1.-smoothstep(35.,65.,depth));
 let texel=1./vec2f(textureDimensions(shadow_tex));
 let baseRadius=clamp(depth*.00465/(2.*extent),.00093,.135);
 let foot=texel*mix(.73,1.42,smoothstep(1.,9.,depth));
 let discRadius=vec2f(clamp(depth*.00465/(2.*extent),0.,.135));
 let radius=mix(vec2f(baseRadius),max(foot,discRadius),spread);
 let z=v.z-mix(.000037,select(.000037,.000008,texel.y<.001),spread);
 var blocked=0.;
 if g.optics.x<0. {
    if any(abs(uv-.5)>=vec2f(.499)){return 1.;}
    return mix(textureSampleCompareLevel(shadow_tex,shadow_sampler,uv,layer,z),1.,smoothstep(300.,640.,depth));
 }
 let count=select(5u,9u,depth>65. || spread>0.);
 for(var i=0u;i<count;i++){
    let disc=array<vec2f,9>(vec2f(0.),vec2f(.66,.22),vec2f(-.66,-.22),vec2f(-.22,.66),vec2f(.22,-.66),
          vec2f(.44,.77),vec2f(-.44,-.77),vec2f(-.77,.44),vec2f(.77,-.44));
    let tap=uv+disc[i]*radius;
    if all(abs(tap-.5)<vec2f(.499)){
       blocked+=1.-textureSampleCompareLevel(shadow_tex,shadow_sampler,tap,layer,z);
    }
 }
 return 1.-blocked/f32(count)*(1.-smoothstep(640.,2200.,depth));
}

// Stable, bounded visibility queries for architecture. Cell headers contain
// a conservative upper bound over the sunward corridor, including empty cells.
// Camera ranges only. The 1150 m ray below is caster-to-receiver distance and
// must match the 18-cell corridors in reflection.rs and trace.rs.
const TOWN_FADE:f32=4500.;
const TOWN_END:f32=6500.;
const DETAIL_FADE:f32=2360.;
const DETAIL_END:f32=3300.;
fn town_sun(p:vec3f,dist:f32)->f32{
 if no_direct_sun(){return 1.;}
 // All callers use scene rays. Economy and preview use district_shadow directly.
 if dist>TOWN_END || any(abs(p.xz)>=vec2f(24576.)){return 1.;}
 let cell=vec2u((p.xz+24576.)/64.);
 let packed=u32(blocks[cell.x+768u*cell.y].w);
 if p.y>=f32(packed)-8. {return 1.;}
 let limit=1150.;
 let blocker=city_query(p+vec3f(0.,.12,0.),g.sun.xyz,limit,true);
 return 1.-.94*(1.-smoothstep(.84*limit,limit,blocker.d))*(1.-smoothstep(TOWN_FADE,TOWN_END,dist));
}

// Sample the actual receiver height. The old coarse city ceiling
// skipped narrow ridges between consecutive exponential probes.
fn ridge_eclipse(p:vec3f)->f32{
 return horizon_shadow(p);
}

@group(0) @binding(8) var<storage,read> crowns:array<vec4f>;
fn crown_angle(root:vec3f)->f32{
 return 6.2831853*fract(dot(root.xz,vec2f(.12371,.39453)));
}
fn crown_sun(p:vec3f,dist:f32)->f32{
 if no_direct_sun(){return 1.;}
 return grove_visibility(p,dist,vec3f(1e6));
}
fn street_in_leaf_pass()->bool{return false;}
fn canopy_visibility(p:vec3f,dist:f32,owner:vec3f)->f32{
 if no_direct_sun() || g.optics.x<0. {return 1.;}
 if dist>=CROWN_END || p.y>1450. || g.origin.w>.5 {return 1.;}
 let sun=g.sun.xyz;
 let right=normalize(cross(sun,vec3f(0.,1.,0.)));
 let up=cross(right,sun);
 let bin=vec2i(floor((vec2f(dot(right,p),dot(up,p))-g.canopy_origin.xy)/12.+128.));
 if any(bin<vec2i(0)) || any(bin>=vec2i(256)){return 1.;}
 let header=crowns[bin.x+256*bin.y];
 var trans=1.;
 // The index keeps all stems of a crowded cell. Reject most on arithmetic
 // alone. gpu/crowns.rs holds the matching layout and ranges.
 for(var i=0u;i<u32(header.y);i++){
    let stem=crowns[u32(header.x)+i];
    // A crown receives shadows from neighbours, never from its own card.
    if all(abs(stem.xyz-owner)<vec3f(.01)){continue;}
    // The sign marks plants below 4 m, which also carry their variant.
    let low=stem.w<0.;
    let data=u32(abs(stem.w));
    let h=f32(data&select(511u,63u,low))/14.;
    let r=f32(select((data>>9u)&511u,(data>>6u)&127u,low))/16.;
    let d=p-stem.xyz;
    let x=dot(d,right);
    if abs(x)>r {continue;}
    let t=-dot(d.xz,sun.xz)/dot(sun.xz,sun.xz);
    // The sun's penumbra is 5 to 6 m across by now, much of a crown. A fixed
    // end also keeps shadows from switching as the camera cell changes.
    var fade=1.-smoothstep(560.,700.,t);
    if fade<=0. {continue;}
    if low {
       // Same limit as grove_vs, from the actual eye. The shadow goes over
       // the last 24 metres before its plant does.
       let eye=g.eye.xyz-(stem.xyz-g.origin.xyz);
       let reach=grove_reach(h,f32((data>>13u)&31u)/32.);
       fade*=1.-smoothstep((reach-24.)*(reach-24.),reach*reach,dot(eye,eye));
       if fade<=0. {continue;}
    }
    let y=d.y+t*sun.y;
    var opacity=0.;
    if t>.04 && y>0. && y<h {
       let uv=vec2f(.5+.5*x/r,y/h);
       let tile=f32(data>>18u);
       let coord=(vec2f(tile%8.,floor(tile/8.))*vec2f(128.,112.)+uv*vec2f(127.,111.)+.5)/1024.;
       opacity=textureSampleLevel(grove_atlas,repeat_samp,coord,0.).a;
    }
    let plan=(h*select(.625,.49,h<4.)-d.y)/sun.y;
    let radial=length(d.xz+plan*sun.xz)/max(.01,r);
    if plan>0. && radial<1. {
       let tile=36.+f32(data>>18u);
       let uv=.5+.5*rotate((d.xz+plan*sun.xz)/r,-crown_angle(stem.xyz));
       let coord=(vec2f(tile%8.,floor(tile/8.))*vec2f(128.,112.)+uv*vec2f(127.,111.)+.5)/1024.;
       opacity=max(opacity,.91*textureSampleLevel(grove_atlas,repeat_samp,coord,0.).a);
    }
    trans*=1.-.86*opacity*fade;
    if trans<.09 {break;}
 }
 return mix(trans,1.,smoothstep(CROWN_FADE,CROWN_END,dist));
}

// Groups 6 and 7 hold static world triangles. Each triangle keeps its
// actual silhouette, including thin reef branches and open hangar doors.
fn detail_sun(p:vec3f,dist:f32)->f32{
 if no_direct_sun(){return 1.;}
 if g.optics.x<.5 || dist>DETAIL_END || g.origin.w>.5 {return 1.;}
 let field=all(abs(p.xz-g.pavement[0].xy)<vec2f(850.,2580.));
 let inland=p.x>3500. && p.x<10200. && p.z< -500. && p.z> -8600.;
 if !field && !inland {
    if p.y>12. || p.y< -9. {return 1.;}
    // Each rocky transect has a limited horizontal extent. Include the
    // full reach of the low sun and the lodges at the waterline.
    let q=p.xz;
    if !(all(abs(q-vec2f(3770.,21620.))<vec2f(320.,425.)) ||
         all(abs(q-vec2f(1685.,11210.))<vec2f(480.,250.)) ||
         all(abs(q-vec2f(3050.,9196.))<vec2f(480.,270.)) ||
         all(abs(q-vec2f(-2165.,-4003.))<vec2f(520.,300.)) ||
         all(abs(q-vec2f(2175.,-8190.))<vec2f(490.,490.))) {return 1.;}
 }
 let id=select(6u,7u,field);
 let sun=g.sun.xyz;
 let hit=flight_hit(id,p+sun*.017,sun,sun,Bounce(select(190.,495.,field),vec3f(0.),0.),true);
 return 1.-.97*hit.weight*(1.-smoothstep(DETAIL_FADE,DETAIL_END,dist));
}
