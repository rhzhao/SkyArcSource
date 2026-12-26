//! Aggregate the current primary sample's unresolved panes. Never share a
//! visibility test across samples or use a neighbouring point's reflection.
use super::{edit, function, LIB};

// The two lighting calls are homogeneous in albedo here. Neither the additive
// wet sheen (up > .58) nor a nonzero transfer term can occur at this site.
// Require the exact source for these identities. Additional upstream shader
// changes should pass a new review before this experiment is used.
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
const MASK: &str = r#"   let band=1.-smoothstep(w-aa,w+aa,panes);
   let fade=smoothstep(.75,3.8,fp);
   let mask=mix(band.x*band.y,w.x*w.y*4.,fade);"#;
const LIT: &str = r#"   let wall=land_radiance(c,p,n,d,light,3.5,vec3f(0.));
   let frameLit=land_radiance(frame,p,n,d,light,3.5,vec3f(0.));"#;
const CELLS: &str = "let room_cluster=noise(floor(cells*vec2f(.25,.5))+vec2f(k,12.));";
const ROOM: &str = "let room=mix(noise(floor(cells)),.5,fade);";
const LAMPS: &str = "let lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);";
const LOBBY: &str = "let lobby=(1.-smoothstep(25.,38.,p.y))*mask*near*noise(floor(cells)+.91);";
const DISTRICT: &str = "fn district_paving(a:vec4f,p:";
const RAY: &str = "let film=facade_glass(p,n,coating,light,fp,false);";
pub(super) fn source(scene: &str, aggregate: bool) -> Option<String> {
    build(scene, aggregate, false)
}
// Staged input to the emitter builder. It still requires the original
// function signature and supplies both the signature change and f1_main.
pub(super) fn layer(scene: &str, aggregate: bool) -> Option<String> {
    build(scene, aggregate, true)
}
fn build(scene: &str, aggregate: bool, layer: bool) -> Option<String> {
    // The upper and lower branches must collapse to precisely the existing
    // mask, room and lamp means. Recheck source, including optional A2/A3.
    for anchor in [
        LIGHT, MASK, LIT, CELLS, LAMPS, LOBBY, RAY,
        "if k>=1.&&k<=5.&&abs(n.y)<.58{",
        "let near=1.-smoothstep(.35,1.8,fp);",
        "let pitch=select(vec2f(2.45,3.63),vec2f(4.25,3.19),k==3.);",
        "let surface=mix(wall,glass,mask*(1.-.26*mullion))*(1.-.22*sill);",
        "let frontage=mix(surface,frameLit,ribs*select(.44,.19,k==3.))*(1.-.27*floor_bands);",
        "(1.-g.sun.w)*mix(lamps,.166,fade)",
        "let coating=mix(vec3f(.025,.082,.113),vec3f(.052,.068,.072),.26+.46*level);",
        "let shade=mix(vec3f(1.,.436,.153),vec3f(.7,.844,1.),smoothstep(.39,.87,room_cluster+.11*level));",
    ]{if scene.matches(anchor).count()!=1{return None;}}
    let mut out = scene.to_owned();
    let a2 = if scene.contains("const A2_FILM:bool=") {
        if !scene.contains("let cover=a2.weight;")
            || !scene.contains("let filmWeight=select(0.,cover,A2_FILM && a2.pane.w>0.);")
        {
            return None;
        }
        " && cover<=0. && filmWeight<=0."
    } else {
        ""
    };
    let body = super::function(scene, DISTRICT)?;
    // A2 R3 includes a fourth consumer guarded by opening > 0 and g.sun.w < 1.
    // Neither is true on the daylight path that omits room_cluster.
    let warm = body
        .contains("let intensity=smoothstep(.589,.78,.68*noise(cell)+.23*room_cluster+.21*level);")
        && body.contains("if A2_WARM && a2.optics.y<a2.pane.w && g.sun.w<1. {")
        && !a2.is_empty();
    let consumers = 3 + usize::from(scene.contains("let a3_active=")) + usize::from(warm);
    if body.matches("room_cluster").count() != consumers {
        return None;
    }
    if !layer {
        // Give this specialized body its own name. The A2 shader builder must
        // run first so its cover and film gates participate in f1_shared.
        edit(&mut out, DISTRICT, "fn f1_district_paving(a:vec4f,p:")?;
        edit(
            &mut out,
            "district_paving(s.paint,p,footprint,n,light",
            "f1_district_paving(s.paint,p,footprint,n,light",
        )?;
    }
    let heading = format!(
        r#"   let f1_shared=f1_main() && (k==1. || k==2. || k==4.) && a.w-k<=.3125{a2};
   if f1_shared {{ /*F261_COUNT(0)*/ }}"#
    );
    if aggregate {
        let group = r#"
   let fade=smoothstep(.75,3.8,fp);
   // The existing material already selects all five means here. The
   // footprint may be a thin strip, so a separate area test is too strict.
   let f1_many=f1_shared && fp>=3.8 && fade==1. && near==0.;
   var mask=w.x*w.y*4.;
   if f1_many {
      /*F261_COUNT(2)*/
      if k==1. { /*F261_COUNT(9)*/ }
   }else{
      let band=1.-smoothstep(w-aa,w+aa,panes);
      mask=mix(band.x*band.y,mask,fade);
   }"#;
        edit(&mut out, MASK, &format!("{heading}{group}"))?;
        if scene.contains("let a3_active=") {
            if !scene.contains("let a3_partial=fade<1. && mask>0.;")
                || !scene.contains("let room=mix(a3_raw,.5,fade);")
                || !scene.contains("lit=(1.-g.sun.w)*a3_lamp;")
            {
                return None;
            }
            edit(
                &mut out,
                "if !a3_active || a3_partial {a3_raw=noise(floor(cells));}",
                "if !f1_many && (!a3_active || a3_partial) {a3_raw=noise(floor(cells));}",
            )?;
        } else {
            edit(
                &mut out,
                ROOM,
                "var room=.5;\n   if !f1_many {room=mix(noise(floor(cells)),.5,fade);}",
            )?;
        }
        edit(
            &mut out,
            CELLS,
            r#"var room_cluster=.5;
   if f1_many && g.sun.w==1. { /*F261_COUNT(6)*/ }
   else {room_cluster=noise(floor(cells*vec2f(.25,.5))+vec2f(k,12.));}"#,
        )?;
        edit(&mut out,LAMPS,"var lamps=.166;\n   if !f1_many {lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);}")?;
        edit(&mut out,LOBBY,"var lobby=0.;\n   if !f1_many {lobby=(1.-smoothstep(25.,38.,p.y))*mask*near*noise(floor(cells)+.91);}")?;
    } else {
        edit(&mut out, MASK, &format!("{heading}\n{MASK}"))?;
    }
    edit(
        &mut out,
        LIT,
        r#"   let f1_lit=land_radiance(select(c,vec3f(1.),f1_shared),p,n,d,light,3.5,vec3f(0.));
   var wall=f1_lit;
   var frameLit=vec3f(0.);
   if f1_shared {
      /*F261_COUNT(1)*/
      wall=c*f1_lit;
      frameLit=frame*f1_lit;
   }else{frameLit=land_radiance(frame,p,n,d,light,3.5,vec3f(0.));}"#,
    )?;
    let main = if layer {
        String::new()
    } else {
        function(LIB, "fn f1_main(")?
    };
    out.push_str(&format!("\nconst F1_AGGREGATE:bool={aggregate};\n{main}\n"));
    if !out.contains(RAY) || out.matches("reflected").count() != scene.matches("reflected").count()
    {
        return None;
    }
    Some(out)
}
