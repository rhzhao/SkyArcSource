//! Mac Dev Arc07. Transform one reviewed primary procedural-wall slice after A3T.
//! The incoming scene remains the fallback. No changes to city data or ray identities.
use std::borrow::Cow;
const ORIGINAL: &str = r#" if k>=1.&&k<=5.&&abs(n.y)<.58{
   let tangent=normalize(vec2f(n.z,-n.x)+vec2f(.00001));
   let u=dot(p.xz,tangent);
   let pitch=select(vec2f(2.45,3.63),vec2f(4.25,3.19),k==3.);
   let floor_bands=curb_line(fract(p.y/14.3+.028)-.5,.058,fp/14.3);
   let ribs=curb_line(fract(u/(pitch.x*2.))-.5,.071,fp/(pitch.x*2.));
   let cells=vec2f(u,p.y)/pitch;
   let panes=abs(fract(cells)-.5);
   var w=vec2f(.355,.313);
   if k==2.{w=vec2f(.332,.31);}
   if k==3.{w=vec2f(.211,.246);}
   if k==4.{w=vec2f(.286,.32);}
   if k==5.{w=vec2f(.401,.362);}
   let masonry=select(vec3f(.35,.338,.30),vec3f(.36,.179,.111),k==3.);
   c=mix(c,masonry,select(.59,.31,k==5.));
   let aa=clamp(vec2f(.55*fp)/pitch,vec2f(.005),vec2f(.45));
   let band=1.-smoothstep(w-aa,w+aa,panes);
   let fade=smoothstep(.75,3.8,fp);
   let mask=mix(band.x*band.y,w.x*w.y*4.,fade);
   let dir=reflect(normalize(p-g.origin.xyz-g.eye.xyz),n);
   let exposure=select(sat(dot(n,g.sun.xyz))*light,0.,no_direct_sun());
   let sky=window_sky(p,dir,exposure);
   let room=mix(noise(floor(cells)),.5,fade);
   let room_cluster=noise(floor(cells*vec2f(.25,.5))+vec2f(k,12.));
   let level=noise(vec2f(floor(cells.y),k*7.14));
   let lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);
   let lit=(1.-g.sun.w)*mix(lamps,.166,fade);
   let shade=mix(vec3f(1.,.436,.153),vec3f(.7,.844,1.),smoothstep(.39,.87,room_cluster+.11*level));
   let horizonFade=smoothstep(17.,102.,p.y);
   let view=normalize(p-g.origin.xyz-g.eye.xyz);
   let grazing=pow(1.-sat(abs(dot(n,view))),3.);
   let coating=mix(vec3f(.025,.082,.113),vec3f(.052,.068,.072),.26+.46*level);
   var glass=(coating+c*.083)*(.48+.77*exposure)+sky*(.101+.113*room+.24*grazing+.058*horizonFade)+shade*lit*1.41;
   if a.w-k>.3125 {
      // Low-glare tower at distances where the Blender veneer is culled.
      glass=(coating+c*.083)*(.52+.53*exposure)+sky*.072+shade*lit*1.41;
   }else if g.optics.x>.5 && mask>.025 && k!=3. {
      let film=facade_glass(p,n,coating,light,fp,false);
      glass=mix(glass,film,select(.42,.69,k==1.||k==5.))+shade*lit*.54;
   }
   let sill=curb_line(panes.y-w.y,.025,fp/pitch.y);
   let mullion=curb_line(panes.x,.012,fp/pitch.x);
   let frame=select(vec3f(.203,.217,.231),vec3f(.424,.399,.342),k==4.);
   // A window reflects incoming radiance, even on the shaded side.
   let d=length(p-g.origin.xyz-g.eye.xyz);
   let wall=land_radiance(c,p,n,d,light,3.5,vec3f(0.));
   let frameLit=land_radiance(frame,p,n,d,light,3.5,vec3f(0.));
   let surface=mix(wall,glass,mask*(1.-.26*mullion))*(1.-.22*sill);
   let frontage=mix(surface,frameLit,ribs*select(.44,.19,k==3.))*(1.-.27*floor_bands);
   let lobby=(1.-smoothstep(25.,38.,p.y))*mask*near*noise(floor(cells)+.91);"#;
const REPLACEMENT: &str = r#" if k>=1.&&k<=5.&&abs(n.y)<.58{
   let tangent=normalize(vec2f(n.z,-n.x)+vec2f(.00001));
   let u=dot(p.xz,tangent);
   let pitch=select(vec2f(2.45,3.63),vec2f(4.25,3.19),k==3.);
   let floor_bands=curb_line(fract(p.y/14.3+.028)-.5,.058,fp/14.3);
   let ribs=curb_line(fract(u/(pitch.x*2.))-.5,.071,fp/(pitch.x*2.));
   let cells=vec2f(u,p.y)/pitch;
   let panes=abs(fract(cells)-.5);
   var w=vec2f(.355,.313);
   if k==2.{w=vec2f(.332,.31);}
   if k==3.{w=vec2f(.211,.246);}
   if k==4.{w=vec2f(.286,.32);}
   if k==5.{w=vec2f(.401,.362);}
   let masonry=select(vec3f(.35,.338,.30),vec3f(.36,.179,.111),k==3.);
   c=mix(c,masonry,select(.59,.31,k==5.));
   let aa=clamp(vec2f(.55*fp)/pitch,vec2f(.005),vec2f(.45));
   // The two derivatives were evaluated with the original per-fragment footprint.
   // u/y are the same coordinates used by the procedural window mask below.
   let f37_primary=g.optics.x==1. && g.origin.w==0. && g.canopy_origin.z==0. &&
      g.flap.w==0. && g.seat.z>= -5. && !at_night();
   let f37_tag=a.w-k;
   let f37_ordinary=(k==1. || k==2. || k==4.) &&
      (abs(f37_tag)<.001 || abs(f37_tag-.25)<.001);
   let f37_regular=f37_primary && f37_ordinary;
   let fade=smoothstep(.75,3.8,fp);
   let f37_saturated=f37_regular && fp>=3.8 && fade==1. && near==0.;
   var f37_would=false;
   if f37_saturated {
      let f37_u=vec2f(dot(f37_dx.xz,tangent),dot(f37_dy.xz,tangent));
      let f37_y=vec2f(f37_dx.y,f37_dy.y);
      let f37_det=f37_u.x*f37_y.y-f37_u.y*f37_y.x;
      let f37_det2=f37_det*f37_det;
      let f37_uu=dot(f37_u,f37_u);
      let f37_yy=dot(f37_y,f37_y);
      let f37_norm=f37_uu+f37_yy;
      let f37_size=2.*w*pitch;
      // Maximum squared diagonal of the local inverse-Jacobian rectangle,
      // multiplied by det^2. No division at grazing incidence.
      let f37_diag2=f37_yy*f37_size.x*f37_size.x+f37_uu*f37_size.y*f37_size.y+
         2.*abs(dot(f37_u,f37_y))*f37_size.x*f37_size.y;
      f37_would=f37_norm>1e-6 && f37_norm<65536. &&
         f37_det2>1e-6*f37_norm*f37_norm && f37_diag2<=1.5625*f37_det2;
   }
   let f1_shared=f37_would;
   let f1_many=f1_shared;
   // Probe-only observables. The radial split is measured, never used for selection.
   if f37_regular { /*F37_COUNT(0)*/ }
   if f37_primary && !f37_ordinary { /*F37_COUNT(13)*/ }
   if f37_saturated {
      /*F37_COUNT(1)*/
      if !f37_would { /*F37_COUNT(5)*/ }
      if length(p-g.origin.xyz-g.eye.xyz)<=480. {
         /*F37_COUNT(6)*/
         if f37_would { /*F37_COUNT(7)*/ }
      }
   }
   if f37_would {
      /*F37_COUNT(2)*/
      if k==1. { /*F37_COUNT(8)*/ }
      if k==2. { /*F37_COUNT(9)*/ }
      if k==4. { /*F37_COUNT(10)*/ }
      if !f1_shared { /*F37_COUNT(15)*/ }
   }
   if f1_shared && !f37_would { /*F37_COUNT(14)*/ }
   var mask=w.x*w.y*4.;
   if f1_many { /*F37_COUNT(3)*/ }
   if !f1_many {
      if f37_regular { /*F37_COUNT(12)*/ }
      let band=1.-smoothstep(w-aa,w+aa,panes);
      mask=mix(band.x*band.y,mask,fade);
   }
   let dir=reflect(normalize(p-g.origin.xyz-g.eye.xyz),n);
   let exposure=select(sat(dot(n,g.sun.xyz))*light,0.,no_direct_sun());
   let sky=window_sky(p,dir,exposure);
   var room=.5;
   if !f1_many {room=mix(noise(floor(cells)),.5,fade);}
   let room_cluster=noise(floor(cells*vec2f(.25,.5))+vec2f(k,12.));
   let level=noise(vec2f(floor(cells.y),k*7.14));
   var lamps=.166;
   if !f1_many {lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);}
   let lit=(1.-g.sun.w)*mix(lamps,.166,fade);
   let shade=mix(vec3f(1.,.436,.153),vec3f(.7,.844,1.),smoothstep(.39,.87,room_cluster+.11*level));
   let horizonFade=smoothstep(17.,102.,p.y);
   let view=normalize(p-g.origin.xyz-g.eye.xyz);
   let grazing=pow(1.-sat(abs(dot(n,view))),3.);
   let coating=mix(vec3f(.025,.082,.113),vec3f(.052,.068,.072),.26+.46*level);
   var glass=(coating+c*.083)*(.48+.77*exposure)+sky*(.101+.113*room+.24*grazing+.058*horizonFade)+shade*lit*1.41;
   if a.w-k>.3125 {
      // Low-glare tower at distances where the Blender veneer is culled.
      glass=(coating+c*.083)*(.52+.53*exposure)+sky*.072+shade*lit*1.41;
   }else if g.optics.x>.5 && mask>.025 && k!=3. {
      if f37_would { /*F37_COUNT(11)*/ }
      let film=facade_glass(p,n,coating,light,fp,false);
      glass=mix(glass,film,select(.42,.69,k==1.||k==5.))+shade*lit*.54;
   }
   let sill=curb_line(panes.y-w.y,.025,fp/pitch.y);
   let mullion=curb_line(panes.x,.012,fp/pitch.x);
   let frame=select(vec3f(.203,.217,.231),vec3f(.424,.399,.342),k==4.);
   // A window reflects incoming radiance, even on the shaded side.
   let d=length(p-g.origin.xyz-g.eye.xyz);
   let f1_lit=land_radiance(select(c,vec3f(1.),f1_shared),p,n,d,light,3.5,vec3f(0.));
   var wall=f1_lit;
   var frameLit=vec3f(0.);
   if f1_shared {
      /*F37_COUNT(4)*/
      wall=c*f1_lit;
      frameLit=frame*f1_lit;
   }else{frameLit=land_radiance(frame,p,n,d,light,3.5,vec3f(0.));}
   let surface=mix(wall,glass,mask*(1.-.26*mullion))*(1.-.22*sill);
   let frontage=mix(surface,frameLit,ribs*select(.44,.19,k==3.))*(1.-.27*floor_bands);
   var lobby=0.;
   if !f1_many {lobby=(1.-smoothstep(25.,38.,p.y))*mask*near*noise(floor(cells)+.91);}"#;
const LIGHT: &str = r#"fn land_radiance(albedo:vec3f,p:vec3f,n:vec3f,dist:f32,sunlit:f32,part:f32,transfer:vec3f)->vec3f{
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
}"#;
const HEAD: &str = "fn district_paving(a:vec4f,p:vec3f,fp:f32,n:vec3f,light:f32)->vec3f{";
const ADAPTED: &str = "fn district_paving(a:vec4f,p:vec3f,fp:f32,n:vec3f,light:f32,f37_dx:vec3f,f37_dy:vec3f)->vec3f{";
const CALL: &str = "c=district_paving(s.paint,p,footprint,n,light*vis);";
const NEW_CALL: &str = "c=district_paving(s.paint,p,footprint,n,light*vis,f37_dx,f37_dy);";
// A3T copies the derivative into its own private fragment. Bind the whole
// primary landscape prefix, preserving the page selector's exact HEAD.
const FP: &str = r#"fn landscape(s:Surface)->vec4f{
 let p=select(s.local,s.local+(g.eye.xyz+g.origin.xyz),s.part==3.5);
 var n=district_normal(s.n,s.local,s.part==3.5);let dist=length(s.p-g.eye.xyz);
 // Two-sided survey faces have a stable tangent for the window grid.
 if s.part==3.5 && s.paint.w>=53.9 && s.paint.w<60.1 && dot(n,s.local)>0. {n=-n;}
 let footprint=max(.01,length(fwidth(s.local)));"#;
const GRADIENT: &str = r#"fn landscape(s:Surface)->vec4f{
 let p=select(s.local,s.local+(g.eye.xyz+g.origin.xyz),s.part==3.5);
 var n=district_normal(s.n,s.local,s.part==3.5);let dist=length(s.p-g.eye.xyz);
 // Two-sided survey faces have a stable tangent for the window grid.
 if s.part==3.5 && s.paint.w>=53.9 && s.paint.w<60.1 && dot(n,s.local)>0. {n=-n;}
 let footprint=max(.01,length(fwidth(s.local)));
 let f37_dx=dpdx(s.local);
 let f37_dy=dpdy(s.local);"#;

pub(super) fn source<'a>(scene: Cow<'a, str>, sunset: bool) -> Cow<'a, str> {
    let period = if sunset { "Sunset" } else { "Dusk" };
    let (mode, replacement): (&str, Cow<'static,str>) = match std::env::var("SKY261_F37").as_deref() {
        Ok("control") => ("control-probe", Cow::Owned(REPLACEMENT.replacen("let f1_shared=f37_would;", "let f1_shared=false;", 1))),
        Ok("project") => ("project-probe", Cow::Borrowed(REPLACEMENT)),
        _ => { eprintln!("F1 R15 declined {period} unknown probe"); return scene; }
    };
    if ![ORIGINAL, LIGHT, HEAD, CALL, FP].iter().all(|s| scene.matches(*s).count() == 1)
        || scene.matches("district_paving(").count() != 2
        || !scene.contains("// D7_TRAIL_7")
        || !scene.contains("fn a3t_solid_fs(")
        || !scene.contains("fn a3t_stable_vs(")
        || ["f1_", "f37_", "const A2_FILM", "/*F37_COUNT("].iter().any(|s| scene.contains(*s))
    {
        eprintln!("F1 R15 declined {period} {mode} source");
        return scene;
    }
    let out = scene.replacen(ORIGINAL, replacement.as_ref(), 1)
        .replacen(HEAD, ADAPTED, 1)
        .replacen(FP, GRADIENT, 1)
        .replacen(CALL, NEW_CALL, 1);
    eprintln!("F1 R15 installed {period} {mode} Arc07 primary");
    Cow::Owned(out)
}
