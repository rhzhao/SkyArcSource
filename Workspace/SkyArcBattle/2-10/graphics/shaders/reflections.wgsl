// Primary reflection rays, in metres. Geometry is queried even outside the
// screen. Aircraft use rigid local-space triangle trees with escape links.
// flight_hit() takes a slot of the player's tree, tree_hit() any root.
@group(0) @binding(7) var<storage,read> flightTree:array<vec4f>;
@group(0) @binding(9) var ridge_mask:texture_2d<f32>;
struct Bounce { d:f32, rgb:vec3f, weight:f32 }
fn flight_hit(id:u32,o:vec3f,r:vec3f,sun:vec3f,best:Bounce,anyHit:bool)->Bounce{
 return tree_hit(u32(flightTree[id].x),id,g.power.z,o,r,sun,best,anyHit);
}
fn tree_hit(root:u32,id:u32,heat:f32,o:vec3f,r:vec3f,sun:vec3f,best:Bounce,anyHit:bool)->Bounce{
 var result=best;
 let inv=select(vec3f(-1.),vec3f(1.),r>=vec3f(0.))/max(abs(r),vec3f(1e-8));
 var i=root;
 if i==0u {return best;}
 let end=u32(flightTree[i].w);
 loop {
    if i>=end {break;}
    let boxA=flightTree[i];
    let boxB=flightTree[i+1u];
    let a=(boxA.xyz-o)*inv;
    let b=(boxB.xyz-o)*inv;
    let lo=min(a,b);
    let hi=max(a,b);
    if max(max(lo.x,lo.y),max(lo.z,.035))>min(min(hi.x,hi.y),min(hi.z,result.d)){
       i=u32(boxA.w);
       continue;
    }
    i+=2u;
    for(var t=0u;t<u32(boxB.w);t++){
       let point=flightTree[i];
       let e1=flightTree[i+1u];
       let e2=flightTree[i+2u];
       i+=3u;
       let h=cross(r,e2.xyz);
       let det=dot(e1.xyz,h);
       if abs(det)<1e-9 {continue;}
       let v=o-point.xyz;
       let u=dot(v,h)/det;
       if u<0. || u>1. {continue;}
       let q=cross(v,e1.xyz);
       let w=dot(r,q)/det;
       if w<0. || w+u>1. {continue;}
       let d=dot(e2.xyz,q)/det;
       if d<=.035 || d>=result.d {continue;}
       if anyHit {return Bounce(d,vec3f(0.),1.);}
       let n=normalize(cross(e1.xyz,e2.xyz))*sign(det);
       let paint=vec3f(point.w,e1.w,e2.w);
       let edge=pow(1.-sat(-dot(r,n)),4.);
       let gloss=pow(sat(dot(reflect(r,n),sun)),76.);
       var color=paint*(vec3f(.19,.245,.31)+sunColor()*sat(dot(n,sun)))+horizon()*(.046+.27*edge)+sunColor()*gloss;
       if id<3u {color+=paint*vec3f(.047,.098,.135)*sat(-n.y)+vec3f(.009,.023,.032);}
       if id==0u{
          let p=o+r*d;
          let radial=max(abs(abs(p.x)-.925),abs(p.y)*2.78);
          if p.z>6.29 && p.z<6.81 && radial<.66 {color+=vec3f(1.,.237,.046)*(2.15*heat);}
       }
       result=Bounce(d,color,1.);
    }
 }
 return result;
}

// World to body axes. The player keeps the exact matrix of its own frame.
fn craft_axes(i:u32)->mat3x3f{
 if i==0u {return transpose(mat3x3f(g.body[0].xyz,g.body[1].xyz,g.body[2].xyz));}
 let q=fleet.crafts[i].q;
 let a=q.xyz*2.;
 let x=vec3f(1.-a.y*q.y-a.z*q.z,a.x*q.y+a.z*q.w,a.x*q.z-a.y*q.w);
 let y=vec3f(a.x*q.y-a.z*q.w,1.-a.x*q.x-a.z*q.z,a.y*q.z+a.x*q.w);
 let z=vec3f(a.x*q.z+a.y*q.w,a.y*q.z-a.x*q.w,1.-a.x*q.x-a.y*q.y);
 return transpose(mat3x3f(x,y,z));
}
// The player, every other aircraft and each falling part.
fn flying(p:vec3f,r:vec3f,hit:Bounce)->Bounce{
 var best=hit;
 let count=u32(fleet.head.x);
 for(var i=0u;i<count;i++){
    let craft=fleet.crafts[i];
    if craft.info.x<.5 {continue;}
    let diff=p-craft.p.xyz;
    let near=diff+r*clamp(-dot(diff,r),0.,best.d);
    if i==0u && dot(near,near)>=128. {continue;}
    if i>0u && dot(near,near)>=craft.p.w*craft.p.w {continue;}
    let inv=craft_axes(i);
    let liner=craft.info.x>1.5;
    let mask=u32(craft.info.y);
    let whole=!liner && mask==15u;
    let before=best.d;
    // One traversal call site for all rigid groups, to limit shader expansion.
    // An intact fighter uses its three hinged groups, a broken one its parts.
    for(var k=0u;k<4u;k++){
       var root=0u;
       if liner {
          if k==0u {root=u32(fleet.head.y);}
       }else if whole {
          if k<3u {root=u32(flightTree[k].x);}
       }else if ((mask>>k)&1u)==1u {root=u32(fleet.roots[k]);}
       if root==0u {continue;}
       var a=inv*diff;var b=inv*r;var l=inv*g.sun.xyz;
       if i==0u && whole && k>0u {
          // Invert the pivot used by articulate() on the main view.
          let joint=aircraft_hinge(k);
          let angle=-joint.z;
          a=vec3f(a.x,rotate(a.yz-joint.xy,angle)+joint.xy);
          b=vec3f(b.x,rotate(b.yz,angle));
          l=vec3f(l.x,rotate(l.yz,angle));
       }
       let id=select(select(0u,k,whole),1u,liner);
       best=tree_hit(root,id,craft.info.z,a,b,l,best,false);
    }
    if craft.info.w>.5 && best.d<before {best.rgb*=vec3f(.62,.46,.44);}
 }
 return best;
}

// Traverse the actual elevation field, refine the first crossing and sample
// a terrain normal there. No screen UV, view horizon or fixed mountain card.
fn relief_hit(p:vec3f,r:vec3f,best:Bounce,water:bool)->Bounce{
 if r.y>.78 || (water && r.y<=0.) {return best;}
 var prev=0.;
 var t=6.;
 for(var k=0;k<24;k++){
    let d=min(t,best.d);
    let q=p+d*r;
    if any(abs(q.xz)>vec2f(24574.)) || q.y>4200. {break;}
    let y=bed(q.xz);
    if q.y<max(y,0.) && (!water || y>p.y+.26) {
       var hi=d;
       for(var j=0;j<5;j++){
          let mid=(prev+hi)*.5;
          let a=p+mid*r;
          if a.y<max(0.,bed(a.xz)){hi=mid;}else{prev=mid;}
       }
       if hi>=best.d {break;}
       let h=p+hi*r;
       let level=bed(h.xz);
       let step=vec2f(16.,0.);
       let dx=bed(h.xz+step)-bed(h.xz-step);
       let dz=bed(h.xz+step.yx)-bed(h.xz-step.yx);
       let n=normalize(vec3f(-dx,32.,-dz));
       let rock=smoothstep(.10,.58,1.-n.y);
       let variation=noise(h.xz*.0059)+.46*noise(h.xz*.023);
       let snow=snow_coverage(h.xz,level);
       // Burn the finished surface, then light it, where the survey really is.
       let ground=vec3f(h.x,level,h.z);
       var fire=vec3f(0.);
       if level>=.2 {fire=flame_spread(ground,n);}
       let albedo=battle_scorch(ground,mix(mix(slope_base(h.xz,min(970.,level)),vec3f(.173,.162,.161),rock),vec3f(.73,.81,.87),snow));
       // No direct sun in twilight: skip the solar ridge mask as well.
       var sun=select(sat(dot(n,g.sun.xyz)),0.,no_direct_sun());
       // Evaluate the actual reflected slope, not the water hit point.
       if sun>0. {sun*=1.-.97*horizon_shadow(vec3f(h.x,level,h.z));}
       var shade=albedo*(vec3f(.145,.194,.25)+sunColor()*sun+fire)*(.73+.39*variation);
       if level<.2 {shade=mix(vec3f(.015,.079,.109),horizon(),.29*pow(1.-sat(-r.y),3.));}
       let urban=1.-smoothstep(.71,1.22,length((h.xz-vec2f(2160.,-2430.))/vec2f(1730.,3370.)));
       if level>.2 && level<90. && urban>0. {
          let block=noise(h.xz*.013)+.38*noise(h.xz*.09);
          let paving=battle_scorch(ground,mix(vec3f(.071,.117,.104),vec3f(.262,.269,.271),smoothstep(.24,.66,block)));
          shade=mix(shade,paving*(.31+.61*sun+fire),urban);
       }
       if level>=.2 {shade+=burn_ember(ground);}
       let haze=exp(-hi*(.000092+.00024*g.climate.x));
       return Bounce(hi,mix(horizon(),shade,haze),1.-smoothstep(8200.,12600.,hi));
    }
    if t>=best.d {break;}
    prev=t;
    t=1.29*t+8.;
 }
 return best;
}

fn scene_ray(p:vec3f,r:vec3f,fp:f32,dist:f32,water:bool)->Bounce{
 var hit=Bounce(12600.,vec3f(0.),0.);
 let reach=mix(500.,1100.,1.-smoothstep(650.,2450.,dist));
 // Clip to the nearest dynamic object before traversing the city and terrain.
 hit=flying(p,r,hit);
 if !water || abs(p.z)<7750. {
    let limit=min(reach,hit.d);
    let b=city_ray(p,r,limit);
    if b.d<limit {
       hit=Bounce(b.d,building_light(p,r,b,fp,dist),1.-smoothstep(.80*reach,reach,b.d));
    }
 }
 hit=relief_hit(p,r,hit,water);
 let extinction=select(.000035,3.912/max(1.,g.atmosphere.x),g.atmosphere.x>0.);
 hit.weight*=exp(-hit.d*extinction);
 return hit;
}
