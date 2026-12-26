// Horizon tracing through the triangular survey. The sky contribution is
// replaced, never added twice, by a single diffuse bounce from nearby slopes.
// Integration runs on terrain vertices, not every screen pixel. No history,
// random seed or screen-space edge sampling is involved.
fn slope_albedo(xz:vec2f,height:f32)->vec3f{
 let inland=mix(vec3f(.49,.355,.196),vec3f(.086,.158,.077),smoothstep(1.,19.,height));
 let high=mix(inland,vec3f(.185,.168,.156),smoothstep(720.,1090.,height));
 return mix(high,vec3f(.76,.803,.84),snow_coverage(xz,height));
}
fn terrain_irradiance(p:vec3f,n:vec3f)->vec3f{
 let range=length(p-g.origin.xyz-g.eye.xyz);
 let mobile=g.optics.y>.5;
 let reach=select(4850.,3080.,mobile);
 if at_night() || g.optics.x<.5 || g.origin.w>.5 || range>=reach { return vec3f(0.); }
 // Four world-locked directions. A constant rotation avoids aligning
 // every probe with either axis of the elevation grid.
 var dir=vec2f(.93412,.35696);
 var bounce=vec3f(0.);
 for(var i=0;i<4;i++){
   let first=bed(p.xz+dir*44.);
   let second=bed(p.xz+dir*137.);
   var slope=(first-p.y-1.2)/44.;
   var hit=first; var reachHit=44.;
   let mid=(second-p.y-1.2)/137.;
   if mid>slope{ slope=mid; hit=second; reachHit=137.; }
   if !mobile {
     let third=bed(p.xz+dir*384.);
     let far=(third-p.y-1.2)/384.;
     if far>slope { slope=far; hit=third; reachHit=384.; }
   }
   // Measure the visible solid angle above the receiver tangent.
   // Opposing slopes in a valley displace the brightest part of the sky.
   let rise=dot(n.xz,dir)+n.y*slope;
   let horizon_weight=sat(rise*inverseSqrt(1.+slope*slope));
   let occluded=horizon_weight*horizon_weight;
   let sunlight=sat(g.sun.y-.86*dot(g.sun.xz,dir));
   let returned=slope_albedo(p.xz+dir*reachHit,hit)*(.09+sunlight*sunColor()*.66);
   bounce+=occluded*(returned-vec3f(.144,.194,.232));
   dir=vec2f(-dir.y,dir.x);
 }
 return bounce*.25*(1.-smoothstep(reach*.58,reach,range));
}

fn architectural_surface(part:f32)->bool{
 return part==1. || part==3. || part==3.5 || part==8. || part==9. || part==85.;
}
fn land_radiance(albedo:vec3f,p:vec3f,n:vec3f,dist:f32,sunlit:f32,part:f32,transfer:vec3f)->vec3f{
 return ground_radiance(albedo,p,n,dist,sunlit,part,transfer,1.,1.);
}
fn ground_radiance(albedo:vec3f,p:vec3f,n:vec3f,dist:f32,sunlit:f32,part:f32,transfer:vec3f,jet:f32,contact:f32)->vec3f{
 // Twilight: every receiver is in the uniform solar umbra. No incidence,
 // beam or shadow pattern; sky fill and contact darkening are kept.
 let nosun=no_direct_sun();
 let visibility=select(sunlit,0.,nosun);
 let up=sat(n.y);
 let day=g.sun.w;
 let wet=sat(g.climate.x-1.);
 let sky=mix(vec3f(.149,.157,.196),vec3f(.157,.207,.271),day);
 var ambient=sky*(.53+.47*up)+vec3f(.038,.042,.043);
 if part==0. {
    ambient+=transfer;
 }else{
    // Architectural surfaces get warm upward irradiance from the ground,
    // attenuated near the foundation. Skip below the mirrored horizon.
    if g.optics.x>.5 && g.origin.w<.5 && dist<1550. && n.y<.9 {
      let h=bed(p.xz);
      let dh=max(p.y-h,0.);
      let blend=1.-smoothstep(740.,1550.,dist);
      let foot=(1.-smoothstep(.0,5.,dh))*blend;
      ambient*=1.-.32*foot;
      let pigment=mix(vec3f(.028,.152,.162),vec3f(.234,.188,.146),smoothstep(-.8,2.,h));
      // A shaded wall can see illuminated ground. Keep the contribution
      // diffuse and bounded, even if the wall faces away from the sun.
      let fill=mix(sky*.66,sunColor(),sat(visibility)*(.26+.74*sat(dot(n,g.sun.xyz))));
      ambient+=pigment*fill*(.29*blend*(1.-up)/(1.+dh*.026));
    }
 }
 let incidence=select(sat(dot(n,g.sun.xyz)),0.,nosun);
 if architectural_surface(part) {
    let side=(1.-up)*sat(1.-g.climate.x*.39);
    ambient*=mix(vec3f(1.),vec3f(.84,.94,1.06),side*(1.-smoothstep(0.,.42,incidence*visibility*jet)));
 }
 // Warm directional light on facades and roof planes at low elevation.
 let lowSun=(1.-smoothstep(.13,.59,g.sun.y))*(1.-sat(g.climate.x));
 let dusk=twilight();
 let beam=incidence*visibility;
 let diffuse=sunColor()*((1.38+.87*lowSun+.59*dusk)*beam);
 ambient*=late_fill();
 // Without a direct beam the old dusk curve treats even skylit
 // horizontal surfaces as deep solar shadow. Keep contact and AO below.
 // The plane only masks a small part of the sky. Fade back to the
 // unmodified sky coupling above the airport as the gear retracts.
 let penumbra=(1.-jet)*smoothstep(.90,.995,g.controls.w)*(1.-smoothstep(4.,12.,g.power.w));
 let skyVis=visibility*(jet+penumbra);
 let dusk_loss=select(.51-.42*smoothstep(0.,.37,incidence*skyVis),.10,nosun);
 ambient*=1.-dusk*dusk_loss;
 ambient*=1.-.26*(1.-sat(skyVis))*(.46+.54*up);
 let fill=ambient+sky*(.18*dusk*penumbra*visibility);
 var lit=albedo*(max(fill,vec3f(.036))*contact+diffuse*jet);
 if wet>0. && up>.58 && dist<850. {
    let v=normalize(g.origin.xyz+g.eye.xyz-p);
    let sheen=.045+.215*pow(1.-sat(dot(v,n)),4.);
    let water=wet*smoothstep(.58,.97,up)*(1.-smoothstep(180.,850.,dist));
    lit=mix(lit,.80*lit+horizon()*sheen*.56,water);
 }
 return lit;
}

// The planar image is already tonemapped. Its strength must go to zero
// before the atmospheric horizon or it draws a second, dark waterline.
fn water_reflection_visibility(local:vec3f)->f32 {
 let ray=local-g.eye.xyz;
 let elevation=max(0.,g.origin.y+g.eye.y);
 let near_sea=1./(1.+elevation*.002);
 let ext=.000024+near_sea*(.00027*sat(g.climate.x)+.00059*sat(g.climate.x-1.));
 let cap=select(0.,3.912/max(g.atmosphere.x,1.),g.atmosphere.x>0.);
 return exp(-length(ray)*max(ext,cap));
}

// Elevated and inland water uses the same scene as the ocean.
fn r47_lake_relief(p:vec3f,r:vec3f,best:Bounce,water:bool)->Bounce{
 if r.y>.78 || (water && r.y<=0.) {return best;}
 var prev=0.;
 var t=6.;
 var r47_endpoints=0u;
 for(var r47_iter=0u;r47_iter<160u;r47_iter++){
    let r47_end=min(t,best.d);
    let d=min(prev+96.,r47_end);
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
       let albedo=mix(mix(slope_albedo(h.xz,min(970.,level)),vec3f(.173,.162,.161),rock),vec3f(.73,.81,.87),snow);
       // No direct sun in twilight: skip the solar ridge mask as well.
       var sun=select(sat(dot(n,g.sun.xyz)),0.,no_direct_sun());
       // Evaluate the actual reflected slope, not the water hit point.
       if sun>0. {sun*=1.-.97*horizon_shadow(vec3f(h.x,level,h.z));}
       var shade=albedo*(vec3f(.145,.194,.25)+sunColor()*sun)*(.73+.39*variation);
       if level<.2 {shade=mix(vec3f(.015,.079,.109),horizon(),.29*pow(1.-sat(-r.y),3.));}
       let urban=1.-smoothstep(.71,1.22,length((h.xz-vec2f(2160.,-2430.))/vec2f(1730.,3370.)));
       if level>.2 && level<90. && urban>0. {
          let block=noise(h.xz*.013)+.38*noise(h.xz*.09);
          let paving=mix(vec3f(.071,.117,.104),vec3f(.262,.269,.271),smoothstep(.24,.66,block));
          shade=mix(shade,paving*(.31+.61*sun),urban);
       }
       let haze=exp(-hi*(.000092+.00024*g.climate.x));
       return Bounce(hi,mix(horizon(),shade,haze),1.-smoothstep(8200.,12600.,hi));
    }
    prev=d;
    if d<r47_end {continue;}
    r47_endpoints+=1u;
    if t>=best.d || r47_endpoints>=24u {break;}
    t=1.29*t+8.;
 }
 return best;
}

fn r47_lake_ray(p:vec3f,r:vec3f,fp:f32,dist:f32,water:bool)->Bounce{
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
 hit=r47_lake_relief(p,r,hit,water);
 let extinction=select(.000035,3.912/max(1.,g.atmosphere.x),g.atmosphere.x>0.);
 hit.weight*=exp(-hit.d*extinction);
 return hit;
}

fn water_radiance(p:vec3f,r:vec3f,dist:f32)->vec3f{
 let sky=sky_from(p,vec3f(r.x,max(.018,r.y),r.z));
 if g.optics.x<.5 || g.origin.w>.5 || dist>=3900. || r.y<=0. {return sky;}
 // R47 dense diagnostic, local stage only. Never for production.
 if abs(p.y-19.6)<.002 {
    let r47_lake_hit=r47_lake_ray(p+vec3f(0.,.04,0.),r,dist*.001,dist,true);
    return mix(sky,r47_lake_hit.rgb,r47_lake_hit.weight*(1.-smoothstep(2350.,3900.,dist)));
 }
 let hit=scene_ray(p+vec3f(0.,.04,0.),r,dist*.001,dist,true);
 return mix(sky,hit.rgb,hit.weight*(1.-smoothstep(2350.,3900.,dist)));
}
