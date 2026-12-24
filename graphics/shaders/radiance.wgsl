// Horizon tracing through the triangular survey. The sky contribution is
// replaced, never added twice, by a single diffuse bounce from nearby slopes.
// Integration runs on terrain vertices, not every screen pixel. No history,
// random seed or screen-space edge sampling is involved.
fn slope_base(xz:vec2f,height:f32)->vec3f{
 let inland=mix(vec3f(.49,.355,.196),vec3f(.086,.158,.077),smoothstep(1.,19.,height));
 let high=mix(inland,vec3f(.185,.168,.156),smoothstep(720.,1090.,height));
 return mix(high,vec3f(.76,.803,.84),snow_coverage(xz,height));
}
// Burnt slopes return less light to their neighbours.
fn slope_albedo(xz:vec2f,height:f32)->vec3f{
 return slope_base(xz,height)*(1.-.80*burn_state(vec3f(xz.x,height,xz.y)).x);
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
fn water_radiance(p:vec3f,r:vec3f,dist:f32)->vec3f{
 let sky=sky_from(p,vec3f(r.x,max(.018,r.y),r.z));
 if g.optics.x<.5 || g.origin.w>.5 || dist>=3900. || r.y<=0. {return sky;}
 let hit=scene_ray(p+vec3f(0.,.04,0.),r,dist*.001,dist,true);
 return mix(sky,hit.rgb,hit.weight*(1.-smoothstep(2350.,3900.,dist)));
}
