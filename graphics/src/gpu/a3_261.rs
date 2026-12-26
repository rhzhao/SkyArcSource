//! Mac Dev, Arc07 flight only. Specialize *after* the bounds decision and
//! *before* deriving page_fs. Mirror runs can reuse land_fs/page_fs verbatim,
//! so an entry-point name is not a valid main-view predicate.
//! Only read camera/material data. No new grid reads, writes or bindings.
use std::borrow::Cow;

const MAIN: &str = r#"
fn a3_main()->bool {
 return g.origin.w==0. && g.canopy_origin.z==0. && (g.optics.x==0. || g.optics.x==1.) &&
        g.flap.w==0. && g.seat.z>= -5.;
}
"#;

// Only legacy "ordinary" shells carry +.25. +.375 marks the separate
// low-glare design. At sub-cell scale, average the occupation mask before
// fading to the existing far-room mean. Keep the glass, sky, and wall intact.
const OCCUPANCY: &str = r#"
fn a3_ordinary(tag:f32)->bool {
 let delta=tag-round(tag);
 return abs(delta-.25)<.001;
}
fn a3_occupancy(tag:f32,cells:vec2f,p:vec3f,fade:f32)->f32 {
 if !a3_main() || !a3_ordinary(tag) || g.sun.w>=1. {return 1.;}
 // occupied_room uses a 0x66666666 threshold, i.e. a 40% duty cycle.
 if fade>=1. {return .4;}
 let group=floor(cells*vec2f(.333,1.))+floor(p.xz*.012);
 return mix(select(0.,1.,occupied_room(floor(cells),group)),.4,fade);
}
"#;

// Keep the first-round occupancy branch as a controlled comparator. The
// analytic branch instead applies occupation BEFORE a single footprint mix.
// The tag is checked inside district_paving's vertical 1..5 branch only.
const RAW_ROOM: &str = "let room=mix(noise(floor(cells)),.5,fade);";
const LAMPS: &str = "let lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);";
const ANALYTIC_GATE: &str = r#"let a3_active=g.sun.w<1. && a3_main() && abs((a.w-k)-.25)<.001;
   let a3_partial=fade<1. && mask>0.;"#;
const ANALYTIC_ROOM: &str = r#"
   var a3_raw=.5;
   if !a3_active || a3_partial {a3_raw=noise(floor(cells));}
   let room=mix(a3_raw,.5,fade);"#;
const ANALYTIC_LAMPS: &str = r#"var lit=0.;
   if a3_active {
      // E[occupied * L_0] for the resolved, unfiltered room. Do not
      // multiply this expectation by the old .166 attenuation.
      let a3_mean=.12690249;
      var a3_lamp=a3_mean;
      if a3_partial {
         let a3_cell=floor(cells);
         let a3_group=vec2f(floor(a3_cell.x/3.),a3_cell.y+k);
         // Signed plane offset is constant along one flat wall. Blend near
         // an offset boundary so derivative noise cannot switch a whole room.
         let a3_plane=dot(p,n)*.125;
         let a3_seed=a3_group+vec2f(17.*floor(a3_plane),0.);
         let a3_w=smoothstep(.25,.75,fract(a3_plane));
         var a3_on=0.;
         if a3_w<1. {
            a3_on=select(0.,1.,occupied_room(a3_cell,a3_seed));
         }
         if a3_w>0. {
            let a3_next=occupied_room(a3_cell,a3_seed+vec2f(17.,0.));
            a3_on=mix(a3_on,select(0.,1.,a3_next),a3_w);
         }
         let a3_single=smoothstep(.589,.78,.68*a3_raw+.23*room_cluster+.21*level);
         a3_lamp=mix(a3_on*a3_single,a3_mean,fade);
      }
      lit=(1.-g.sun.w)*a3_lamp;
   }else{
      let lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);
      lit=(1.-g.sun.w)*mix(lamps,.166,fade);
   }"#;

fn analytic(s: &mut String, probe: bool) -> Result<(), &'static str> {
    for key in [
        "if k>=1.&&k<=5.&&abs(n.y)<.58{",
        "let fade=smoothstep(.75,3.8,fp);",
        "let mask=mix(band.x*band.y,w.x*w.y*4.,fade);",
        "let room_cluster=noise(floor(cells*vec2f(.25,.5))+vec2f(k,12.));",
        "let level=noise(vec2f(floor(cells.y),k*7.14));",
        "fn occupied_room(cell:vec2f,group:vec2f)->bool {",
        "return (seed^(seed>>16u))<0x66666666u;",
    ] {
        if s.matches(key).count() != 1 {
            return Err(key);
        }
    }
    let mut setup = ANALYTIC_GATE.to_owned();
    #[cfg(test)]
    if probe {
        // The same activation test as the candidate. Colored only where
        // a room contributes; caller still applies atmospheric fog.
        setup.push_str(
            r#"
   if a3_active && mask>0. {
      return select(vec3f(.02,.99,.04),vec3f(.03,.55,1.),a3_partial);
   }"#,
        );
    }
    #[cfg(not(test))]
    let _ = probe;
    setup.push_str(ANALYTIC_ROOM);
    change(s, RAW_ROOM, &setup)?;
    change(s, LAMPS, ANALYTIC_LAMPS)?;
    change(s, LIT, "")?;
    Ok(())
}

#[cfg(test)]
const FACADE: &str = r#"
fn a3_facade(part:f32,tag:f32,n:vec3f)->bool {
 let k=round(tag);
 return a3_main() && part==3.5 && abs(n.y)<.58 &&
        (k==0. || (k>=1. && k<=5.) || (k>=32. && k<=35.) || k==37. ||
         (k>=38. && k<=46.) || k==49. || (k>=54. && k<=60.) || k==64.);
}
"#;

const LIT: &str = "let lit=(1.-g.sun.w)*mix(lamps,.166,fade);";
#[cfg(test)]
const NIGHT: &str = "if at_night(){return tonemap(fog(night_scene(s,p,n,footprint),s.p));}";
#[cfg(test)]
const WALL: &str = "let wall=land_radiance(c,p,n,d,light,3.5,vec3f(0.));";

/// Never retain a partially edited experiment on an unknown shader.
fn change(s: &mut String, key: &'static str, new: &str) -> Result<(), &'static str> {
    let mut hits = s.match_indices(key);
    let (at, _) = hits.next().ok_or(key)?;
    if hits.next().is_some() {
        return Err(key);
    }
    s.replace_range(at..at + key.len(), new);
    Ok(())
}

fn variant(src: &str, mode: &str) -> Result<String, &'static str> {
    let mut s = src.to_owned();
    match mode {
        "analytic" => analytic(&mut s, false)?,
        #[cfg(test)]
        "analytic_probe" => analytic(&mut s, true)?,
        "occupancy" => {
            // Occupancy only gates the normal room lights. The independently
            // lit ground-floor lobby and the frame terms are not room lights.
            change(
                &mut s,
                LIT,
                "let lit=(1.-g.sun.w)*mix(lamps,.166,fade)*a3_occupancy(a.w,cells,p,fade);",
            )?;
            s.push_str(OCCUPANCY);
        }
        #[cfg(test)]
        "clay" => {
            // Keep the geometry's actual normal and visibility. At night,
            // feed a neutral opaque masonry tag to the existing lighting path.
            change(
                &mut s,
                NIGHT,
                r#"if at_night(){
    var a3_night=s;
    if a3_facade(s.part,s.paint.w,n) {a3_night.paint=vec4f(vec3f(.3),39.);}
    return tonemap(fog(night_scene(a3_night,p,n,footprint),s.p));
 }"#,
            )?;
            let start = "}else if s.part==3.5{\n    if s.paint.w==51. {";
            change(
                &mut s,
                start,
                r#"}else if s.part==3.5{
    if a3_facade(s.part,s.paint.w,n) {
       let neutral=land_radiance(vec3f(.3),p,n,dist,light*vis,3.5,vec3f(0.));
       return tonemap(fog(neutral*(1.-.18*s.occlusion.y),s.p));
    }
    if s.paint.w==51. {"#,
            )?;
            s.push_str(FACADE);
        }
        #[cfg(test)]
        "probe" => {
            // Semantic routing marker, not a quality candidate. Fog and
            // tonemap bypass on the marked surfaces makes the labels legible.
            change(
                &mut s,
                NIGHT,
                &format!(
                    r#"if a3_facade(s.part,s.paint.w,n) {{
    let a3k=round(s.paint.w);
    if a3k==0. {{return vec4f(1.,1.,1.,1.);}}
    if a3k==46. {{return vec4f(.37,.20,.07,1.);}}
    if a3k==60. {{return vec4f(.47,.08,1.,1.);}}
    if a3k==64. {{return vec4f(1.,.14,.34,1.);}}
    if a3k<=5. {{
       return select(vec4f(.03,.1,1.,1.),vec4f(0.,1.,1.,1.),a3_ordinary(s.paint.w));
    }}
    if a3k==32. || a3k==37. || a3k==49. {{return vec4f(0.,1.,0.,1.);}}
    if a3k<=35. {{return vec4f(1.,.22,0.,1.);}}
    if a3k<=45. {{return vec4f(1.,0.,1.,1.);}}
    return vec4f(1.,1.,0.,1.);
 }}
 {NIGHT}"#
                ),
            )?;
            s.push_str(FACADE);
            s.push_str(OCCUPANCY);
        }
        #[cfg(test)]
        "lamps" => {
            // Both shade*lit terms (including the film remix) share this
            // source. The separately generated lobby is also emissive.
            change(
                &mut s,
                LIT,
                "let lit=select((1.-g.sun.w)*mix(lamps,.166,fade),0.,a3_main());",
            )?;
            change(
                &mut s,
                "lobby*(1.-g.sun.w);",
                "lobby*select(1.-g.sun.w,0.,a3_main());",
            )?;
        }
        #[cfg(test)]
        "glass" | "pane" => {
            // Suppress ONLY the reflected radiance on the selected glass.
            // Keep the original back-face weight, tint, lamp and mullion.
            // The shader also uses facade_glass in the terminal and in
            // Kovik. Those calls must remain unmodified.
            const HEAD: &str =
                "fn facade_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool)->vec3f{";
            change(
                &mut s,
                HEAD,
                &format!(
                    r#"{HEAD}
 return a3_film(p,n,tint,light,fp,framed,false);
}}
fn a3_film(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool,mute:bool)->vec3f{{"#
                ),
            )?;
            change(
                &mut s,
                "let env=city_reflection(p,n,ray,fp,environment);",
                "let env=select(city_reflection(p,n,ray,fp,environment),vec3f(0.),mute);",
            )?;
            change(
                &mut s,
                "sunColor()*gloss*light*smoothstep(0.,.07,dot(n,g.sun.xyz))",
                "sunColor()*select(gloss,0.,mute)*light*smoothstep(0.,.07,dot(n,g.sun.xyz))",
            )?;
            if mode == "glass" {
                change(
                    &mut s,
                    "let sky=window_sky(p,dir,exposure);",
                    "let sky=select(window_sky(p,dir,exposure),vec3f(0.),a3_main());",
                )?;
                change(
                    &mut s,
                    "let film=facade_glass(p,n,coating,light,fp,false);",
                    "let film=a3_film(p,n,coating,light,fp,false,a3_main());",
                )?;
            } else {
                change(&mut s, "facade_glass(p,n,c,light*vis,footprint,material==37.)",
                       "a3_film(p,n,c,light*vis,footprint,material==37.,a3_main() && material!=63. && abs(n.y)<.58)")?;
                change(&mut s, "let soft=sky_from(p,ray)*.092+vec3f(.008,.012,.018);",
                       "let soft=select(sky_from(p,ray)*.092,vec3f(0.),a3_main() && abs(n.y)<.58)+vec3f(.008,.012,.018);")?;
            }
        }
        #[cfg(test)]
        "wall" => {
            // Do not change the c*.083 term in the pane backs.
            change(
                &mut s,
                WALL,
                "let wall=land_radiance(select(c,vec3f(.3),a3_main()),p,n,d,light,3.5,vec3f(0.));",
            )?;
        }
        #[cfg(test)]
        "light" => {
            // Zero only the wall's received illumination. Keep wall coverage,
            // glass, frames, lobby and fog as they were.
            change(
                &mut s,
                WALL,
                "let wall=select(land_radiance(c,p,n,d,light,3.5,vec3f(0.)),vec3f(0.),a3_main());",
            )?;
        }
        _ => return Err("unknown or unavailable A3 mode"),
    }
    s.push_str(MAIN);
    Ok(s)
}

pub(super) fn for_scene(scene: Cow<'static, str>, atlas: bool) -> Cow<'static, str> {
    if atlas {
        return scene;
    }
    let Ok(mode) = std::env::var("SKY261_A3") else {
        return scene;
    };
    if matches!(mode.as_str(), "" | "off" | "0") {
        return scene;
    }
    if std::env::var("SKY261_A2").as_deref() == Ok("warm") {
        eprintln!("SKY261_A3={mode} skipped, A2 warm already controls these lamps");
        return scene;
    }
    match variant(&scene, &mode) {
        Ok(s) => {
            eprintln!("SKY261_A3={mode} installed for Arc07 main flight, balanced or raster");
            s.into()
        }
        Err(why) => {
            eprintln!("SKY261_A3={mode} skipped, original WGSL retained ({why})");
            scene
        }
    }
}
