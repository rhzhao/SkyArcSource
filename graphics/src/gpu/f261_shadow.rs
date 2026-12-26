//! F2, Arc07 Dev flight only. Apply to the already validated scene so that
//! city_bounds keeps its table. Leave pages::HEAD and all bindings unchanged.
use std::borrow::Cow;

const HELPERS: &str = include_str!("f261_shadow.wgsl");
const ENTRY: &str = "fn landscape(s:Surface)->vec4f{";
const LIGHT: &str = " let shade=fbm(p.xz*.00073);
 let light=select((.9+.1*shade)*sun_visibility(p),1.,nosun);";
const NEED: &str = " if !nosun {
    let plane=flight_sun(s.p);";
const EXACT: &str = r#" let f261_rt=g.optics.x>.5 && g.origin.w<.5 && !nosun;
 let f261_nl=dot(n,g.sun.xyz);
 let f261_skip=f261_rt && f261_independent(s.part,s.paint.w,f261_nl);
 if f261_rt { /*F261_COUNT(16)*/ }
 if f261_skip { /*F261_COUNT(17)*/ }
 var light=1.;
 if !nosun && !f261_skip {
    let plane=flight_sun(s.p);"#;
const CITY: &str = "    city=city_shade(p,s.p,dist);";
const SHADE: &str = r#"    var f261_weighted=0.;
    var f261_hull=-1.;
    let f261_ground=base && dist<3290.;
    let f261_wall=f261_nl>0. && vis>.68 && f261_matte(s.part,s.paint.w,n);
    if f261_rt && !airport && !landing && (f261_ground || f261_wall) &&
       dist<TOWN_END && all(abs(p.xz)<vec2f(24576.)) {
       let f261_span=f261_scale(s,footprint);
       if f261_span>.18 {
          /*F261_COUNT(18)*/
          if f261_ground {
             f261_ridge=relief_umbra(s.paint.w,p);
          }else{
             f261_ridge=ridge_eclipse(p);
          }
          if f261_ridge>.991 {
             // Open sky above the conservative corridor is already free.
             // Do not manufacture a blocker on empty alpine slopes.
             let cell=vec2u((p.xz+24576.)/64.);
             let top=f32(u32(blocks[cell.x+768u*cell.y].w))-8.;
             if p.y<top {
                /*F261_COUNT(19)*/
                if f261_wall {f261_hull=vessel_sun(p,0.);}
                f261_weighted=f261_weight(f261_ridge,f261_span,vis*max(f261_hull,0.),dist,f261_ground);
             }
          }
       }
    }
    // Keep the 4500..6500 m range fade. This interval midpoint minimises
    // the worst error in the building visibility factor for an unknown hit.
    let f261_mid=1.-.47*(1.-smoothstep(TOWN_FADE,TOWN_END,dist));
    if f261_weighted>=1. {
       if f261_ground { /*F261_COUNT(20)*/ }else{ /*F261_COUNT(21)*/ }
       city=f261_mid;
    }else{
       city=city_shade(p,s.p,dist);
       if f261_weighted>0. {
          /*F261_COUNT(22)*/
          city=mix(city,f261_mid,f261_weighted);
       }
    }"#;

fn replace(src: &mut String, anchor: &str, new: &str) -> Option<()> {
    if src.matches(anchor).count() != 1 {
        return None;
    }
    let at = src.find(anchor)?;
    src.replace_range(at..at + anchor.len(), new);
    Some(())
}
// For ambient-only masonry, keep local casts but shorten distant city rays
// smoothly when the projected detail scale becomes sub-raster. Unlike the
// umbra midpoint this path still intersects geometry at every active scale.
const RANGE: &str = r#"       var f261_limit=1150.;
       if f261_rt && !airport && !landing && s.part==3.5 && f261_nl< -.01 && abs(n.y)<.70 {
          let f261_k=round(s.paint.w);
          if (f261_k>=1. && f261_k<=5.) || (f261_k>=33. && f261_k<=35.) ||
             (f261_k>=38. && f261_k<=45.) || (f261_k>=54. && f261_k<=58.) || f261_k==64. {
             /*F261_COUNT(23)*/
             let r=smoothstep(.30,.62,f261_scale(s,footprint))*smoothstep(.01,.18,-f261_nl);
             // Retain a longer corridor for a low sun and its long shadows.
             let nearest=mix(256.,144.,smoothstep(.15,.72,g.sun.y));
             f261_limit=mix(1150.,nearest,r);
          }
       }
       city=f261_city_shade(p,s.p,dist,f261_limit);"#;
fn cap_city(s: &mut String) -> Option<()> {
    replace(
        s,
        "fn town_sun(p:vec3f,dist:f32)->f32{",
        "fn town_sun(p:vec3f,dist:f32)->f32{return f261_town(p,dist,1150.);}
fn f261_town(p:vec3f,dist:f32,limit:f32)->f32{",
    )?;
    replace(
        s,
        " let limit=1150.;\n let blocker=city_query(",
        " if limit<1150. { /*F261_COUNT(24)*/ }\n let blocker=city_query(",
    )?;
    replace(s,"fn city_shade(p:vec3f,local:vec3f,dist:f32)->f32{",
        "fn city_shade(p:vec3f,local:vec3f,dist:f32)->f32{return f261_city_shade(p,local,dist,1150.);}
fn f261_city_shade(p:vec3f,local:vec3f,dist:f32,cap:f32)->f32{")?;
    replace(
        s,
        " return town_sun(p,dist);",
        " return f261_town(p,dist,cap);",
    )?;
    replace(s, CITY, RANGE)
}
fn build(src: &str, shade: bool, range: bool) -> Option<String> {
    if src.contains("fn f261_independent(") {
        return None;
    }
    let mut s = src.to_owned();
    // New or changed material families need a fresh dependence audit.
    for guard in [
        "let exposure=select(light*sat(dot(n,g.sun.xyz)),0.,nosun);",
        "gloss*light*smoothstep(0.,.07,dot(n,g.sun.xyz))",
        "if material==32. || material==37. || material==63.",
        "let r=facade_glass(p,n,albedo,sun,fp,true);",
        "if s.paint.w==47. || s.paint.w==53.",
        "if s.paint.w==49. {",
        "if s.paint.w==51. {",
        "if s.paint.w==52. {",
        "let reflectedSky=facade_glass(p,n,c,light*vis,footprint,false);",
        "if p.y>=f32(packed)-8. {return 1.;}",
        "return 1.-.94*(1.-smoothstep(.84*limit,limit,blocker.d))",
    ] {
        if !src.contains(guard) {
            return None;
        }
    }
    let helpers = if shade || range {
        HELPERS
    } else {
        HELPERS.split_once("// Packed rays")?.0
    };
    replace(&mut s, ENTRY, &format!("{helpers}\n{ENTRY}"))?;
    let init = if shade { " var f261_ridge=-1.;\n" } else { "" };
    replace(&mut s, NEED, &format!("{init}{EXACT}"))?;
    replace(&mut s,LIGHT," if !nosun && !f261_skip {\n    let shade=fbm(p.xz*.00073);\n    light=(.9+.1*shade)*sun_visibility(p);\n }")?;
    if shade {
        replace(&mut s, CITY, SHADE)?;
        replace(
            &mut s,
            "       let hull=vessel_sun(p,bias);",
            "       var hull=f261_hull;\n       if hull<0. {hull=vessel_sun(p,bias);}",
        )?;
        replace(
            &mut s,
            "      vis*=1.-.97*ridge_eclipse(p);",
            "      if f261_ridge<0. {f261_ridge=ridge_eclipse(p);}\n      vis*=1.-.97*f261_ridge;",
        )?;
        replace(&mut s,"   let relief_shadow=relief_umbra(s.paint.w,p);","   if f261_ridge<0. {f261_ridge=relief_umbra(s.paint.w,p);}\n   let relief_shadow=f261_ridge;")?;
    }
    if range {
        cap_city(&mut s)?;
    }
    Some(s)
}
pub(super) fn apply(src: Cow<'static, str>, flight: bool) -> Cow<'static, str> {
    if !cfg!(target_os = "macos") || !flight {
        return src;
    }
    let (shade, range) = match std::env::var("SKY261_F2").as_deref() {
        Ok("1" | "shade") => (true, false),
        Ok("range") => (false, true),
        Ok("combo") => (true, true),
        Ok("exact") => (false, false),
        _ => return src,
    };
    if let Some(scene) = build(&src, shade, range) {
        eprintln!("SKY261_F2 activated, adaptive={shade} range={range}");
        scene.into()
    } else {
        eprintln!("SKY261_F2 skipped: shader contract changed");
        src
    }
}
#[cfg(all(test, target_os = "macos"))]
#[test]
fn f261_valid() {
    let scene = super::scene_source();
    for (shade, range) in [(false, false), (true, false), (false, true), (true, true)] {
        for text in [
            scene.to_string(),
            scene.replace("CITY_BOUNDS:bool=false", "CITY_BOUNDS:bool=true"),
        ] {
            let ordinary = build(&text, shade, range).unwrap();
            assert!(build(&ordinary, shade, range).is_none());
            for src in [super::pages::source(&ordinary), ordinary] {
                let m = naga::front::wgsl::parse_str(&src).unwrap();
                naga::valid::Validator::new(
                    naga::valid::ValidationFlags::all(),
                    naga::valid::Capabilities::empty(),
                )
                .validate(&m)
                .unwrap();
            }
        }
    }
}
