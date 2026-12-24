// The burn grid is world-anchored. Leave unburned ground (including roads
// and water) untouched. Fade inside only the open edges of a burned patch,
// keeping a continuous bed of charcoal between fully burned neighbours.
fn battle_scorch(p:vec3<f32>, base:vec3<f32>) -> vec3<f32> {
    let amount = clamp(battle_char(p), 0., 1.);
    if amount <= 0. { return base; }

    let flecks = noise(p.xz * 1.48);
    let soot = noise(p.xz * .29 + vec2f(17., 53.));
    let width = .65 + 1.12 * soot + .32 * flecks;
    let local = fract(p.xz / 8.) * 8. - vec2f(4.);
    let edge = vec2f(4.) - abs(local);
    var coverage = amount;
    if edge.x < width {
        let other = battle_char(p + vec3f(sign(local.x) * 8., 0., 0.));
        coverage = mix(clamp(other, 0., amount), amount, smoothstep(0., width, edge.x));
    }
    if edge.y < width {
        let other = battle_char(p + vec3f(0., 0., sign(local.y) * 8.));
        coverage = min(coverage, mix(clamp(other, 0., amount), amount, smoothstep(0., width, edge.y)));
    }

    // Work in linear reflectance. Keep the original rock and soil detail
    // under a desaturated carbon layer with a few pale ash deposits.
    let value = dot(base, vec3f(.2126, .7152, .0722));
    let ash = smoothstep(.61, .88, .66 * soot + .34 * flecks);
    let carbon = mix(vec3f(.116, .085, .065), vec3f(.38, .35, .31), ash);
    // A soft floor preserves texture on dark soil. Cap the result against
    // the input so even black surfaces stay black without illumination.
    let charcoal = max(value, .18 + .4 * value);
    let charred = min(vec3f(value * .80), charcoal * carbon * (.77 + .46 * flecks));
    return mix(base, charred, coverage);
}

// p is the world-space stem (Surface.local in tree_fs), shared by the top,
// side and bough cards. The silhouette, alpha test and sun caster stay intact.
fn battle_tree_scorch(p:vec3<f32>, base:vec3<f32>) -> vec3<f32> {
    let amount = clamp(battle_char(p), 0., 1.);
    if amount <= 0. { return base; }
    let value = dot(base, vec3f(.2126, .7152, .0722));
    let bark = value * vec3f(.59, .31, .135);
    let charcoal = max(value, .122 + .38 * value);
    let soot = min(vec3f(value * .5), charcoal * vec3f(.151, .127, .109)
        * (.76 + .46 * noise(p.xz * .43)));
    let dry = mix(base, bark, smoothstep(0., .47, amount));
    return mix(dry, soot, smoothstep(.22, .97, amount));
}
// A point light has no solar direction or camera-dependent shadow map. Both
// endpoints are in world metres, including on mirrors and secondary hits.
fn flame_below_ground(q:vec3f)->bool{
    return all(abs(q.xz)<=vec2f(24576.)) && q.y+.24<bed(q.xz);
}

fn flame_terrain_blocked(a:vec3f,b:vec3f)->bool{
    if flame_below_ground(a) || flame_below_ground(b) {return true;}

    // bed() is linear on each triangle. The lowest clearance on the segment
    // must occur at an endpoint or a crossing of x, z or x+z grid lines.
    // Walking all three also catches a ridge entirely inside one 16 m cell.
    let scale=f32(textureDimensions(height_tex,0).x-1u)/49152.;
    let d=b-a;
    let phase=fract(vec3f(a.xz,a.x+a.z)*scale);
    let slope=vec3f(d.xz,d.x+d.z)*scale;
    let interval=1./max(abs(slope),vec3f(1e-7));
    var boundary=select(1.-phase,phase,slope<vec3f(0.))*interval;
    // Negative directions starting exactly on an edge visit the next one.
    boundary=select(boundary,boundary+interval,boundary==vec3f(0.));
    // At 400 m maximum radius the three families contribute at most
    // sqrt(8)*400/16 + 3 crossings. Keep malformed inputs bounded too.
    for(var i=0;i<80;i++){
        let t=min(boundary.x,min(boundary.y,boundary.z));
        if t>=1. {break;}
        if flame_below_ground(a+d*t) {return true;}
        boundary+=select(vec3f(0.),interval,boundary==vec3f(t));
    }
    return false;
}

// Clip the finite segment against one live oriented box. A reflection
// proxy can extend past a recessed wall, at either end of the segment.
fn flame_shell_blocked(index:u32,p:vec3f,ray:vec3f,reach:f32,bias:f32)->bool{
    let center=blocks[index];
    let size=blocks[index+1u];
    if any(size.xyz<=vec3f(0.)) {return false;}
    var lower=-size.xyz;
    let material=blocks[index+2u].w;
    // Some facades start above grade. Close small gaps only for buildings
    // and their breached or falling replacements (-9), never for awnings.
    // Leave both the shared grid and the current top of the box untouched.
    if material>=0. || material== -9. {
        let grade=bed(center.xz);
        let gap=center.y-size.y-grade;
        if gap>0. && gap<=12. {lower.y=grade-center.y;}
    }
    let x=vec3f(center.w,0.,size.w);
    let z=vec3f(-size.w,0.,center.w);
    let rel=p-center.xyz;
    let o=vec3f(dot(rel,x),rel.y,dot(rel,z));
    let r=vec3f(dot(ray,x),ray.y,dot(ray,z));
    let inv=select(vec3f(-1.),vec3f(1.),r>=vec3f(0.))/max(abs(r),vec3f(1e-7));
    let a=(lower-o)*inv;
    let b=(size.xyz-o)*inv;
    let lo=min(a,b);
    let hi=max(a,b);
    let enter=max(0.,max(lo.x,max(lo.y,lo.z)));
    let leave=min(reach,min(hi.x,min(hi.y,hi.z)));
    if leave<=enter {return false;}

    // Measure depth at the midpoint of the part *inside* the proxy. A
    // shallow recess can see its own light, but opposite faces of the
    // same building still shadow one another. Ignore grazing contacts.
    let mid=o+.5*(enter+leave)*r;
    let near_surface=enter<=bias || leave>=reach-bias;
    let inset=select(.02,1.5,near_surface);
    return all(min(mid-lower,size.xyz-mid)>vec3f(inset));
}

fn flame_city_blocked(p:vec3f,ray:vec3f,reach:f32,bias:f32)->bool{
    let uv=(p.xz+24576.)/64.;
    var cell=vec2i(floor(uv));
    let step=select(vec2i(-1),vec2i(1),ray.xz>=vec2f(0.));
    let stride=64./max(abs(ray.xz),vec2f(1e-7));
    var next=stride*select(fract(uv),1.-fract(uv),step>vec2i(0));
    next=select(vec2f(1e6),next,abs(ray.xz)>vec2f(1e-7));
    let lowest=p.y+min(ray.y*reach,0.);
    // A 400 m segment crosses at most seven 64 m boundaries per axis.
    for(var i=0;i<16;i++){
        if all(cell>=vec2i(0)) && all(cell<vec2i(768)){
            let h=blocks[u32(cell.x+cell.y*768)];
            // h.z bounds actual roofs. The sunward bound is zero at night.
            if lowest<h.z {
                for(var j=0u;j<u32(h.y);j++){
                    if flame_shell_blocked(u32(h.x)+3u*j,p,ray,reach,bias) {return true;}
                }
            }
        }
        let edge=min(next.x,next.y);
        if edge>=reach {break;}
        let crossed=next==vec2f(edge);
        cell+=select(vec2i(0),step,crossed);
        next+=select(vec2f(0.),stride,crossed);
    }
    return false;
}

fn flame_visibility(p:vec3<f32>,light:vec3<f32>)->f32{
    let delta=light-p;
    let distance_to_light=length(delta);
    let bias=.58;
    if distance_to_light<=2.*bias {return 1.;}
    let ray=delta/distance_to_light;
    if flame_city_blocked(p,ray,distance_to_light,bias) {return 0.;}
    if flame_terrain_blocked(p+ray*bias,light-ray*bias) {return 0.;}
    return 1.;
}
@fragment fn firelight_probe(@builtin(position) at:vec4f)->@location(0) vec4f{
 // Both sides of factory 29, as in fire_shadow.rs. The lamp is 8 m in front.
 let axis=normalize(vec3f(73.0889,0.,11.5762));
 let rear=vec3f(994.8045,29.886,-4048.7952);
 let front=vec3f(1059.5475,29.886,-4038.5408);
 // Tower 74 and the paved ground west of it.
 let tower=vec3f(2226.02,0.,-3566.518);
 let u=vec3f(.8062406,0.,.5915878);
 let up=vec3f(0.,1.,0.);
 var out=vec4f(0.);
 switch i32(at.x) {
  case 0: {
   out=vec4f(flame_spread(rear,axis).r,flame_lighting(rear,axis,axis,1.).diffuse.r,
             flame_spread(front,axis).r,flame_lighting(front,axis,axis,1.).diffuse.r);
  }
  case 1: {
   let x=vec2f(2198.02,-3566.518);
   let hit=relief_hit(vec3f(x.x,bed(x)+30.,x.y),normalize(vec3f(.05,-1.,.05)),Bounce(1000.,vec3f(0.),0.),false);
   out=vec4f(hit.rgb,hit.d);
  }
  case 2: {
   let p=vec3f(1596.,14.5,236.);
   out=vec4f(battle_char(p),burn_cell(vec2i(199,29)).y,battle_scorch(p,vec3f(.3)).g,battle_char(p+vec3f(48.,0.,0.)));
  }
  case 3: {
   out=vec4f(street_contact(tower+u*12.5+up*22.,10.).y,city_ray(tower-u*18.+up*23.3,u,36.).color.w,
             flame_visibility(tower-u*18.+up*60.,tower+u*18.+up*60.),0.);
  }
  default: {
   // Open sea under a lamp. Towards the mirror direction, then away from it.
   let p=vec3f(1596.,0.,372.);
   out=vec4f(flame_lighting(p,up,normalize(vec3f(0.,1.,1.)),.085).gloss.r,
             flame_lighting(p,up,normalize(vec3f(0.,1.,-1.)),.085).gloss.r,0.,0.);
  }
 }
 return out;
}
