//! Mac Dev, independent of quality selection and of city grid construction.
//! Only two procedural window emitters are rerouted. No new bindings or reads
//! from the city grid. Keep the original shading for any incompatible source.
use std::borrow::Cow;

const LIB: &str = include_str!("f1_261.wgsl");

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Mode {
    Exact,
    Filtered,
}

fn mode(value: Option<&str>) -> Option<Mode> {
    match value {
        Some("1") => Some(Mode::Filtered),
        Some("exact") => Some(Mode::Exact),
        _ => None,
    }
}

pub(super) fn source(scene: Cow<'static, str>) -> Cow<'static, str> {
    let Some(mode) = mode(std::env::var("SKY261_F").ok().as_deref()) else {
        return scene;
    };
    match generate(&scene, mode) {
        Some(active) => {
            eprintln!("SKY261_F: {mode:?} (ordinary window emitters)");
            active.into()
        }
        None => {
            eprintln!("SKY261_F: unexpected shader source, preserving incoming scene");
            scene
        }
    }
}

fn edit(src: &mut String, old: &str, new: &str) -> Option<()> {
    let at = src.find(old)?;
    if src.rfind(old)? != at {
        return None;
    }
    src.replace_range(at..at + old.len(), new);
    Some(())
}

// The referenced functions have unindented closing braces. Fail closed if
// this layout or any of the surgical anchors changes.
fn function(scene: &str, signature: &str) -> Option<String> {
    let i = scene.find(signature)?;
    if scene.rfind(signature)? != i {
        return None;
    }
    let j = i + scene[i..].find("\n}")? + 2;
    let f = &scene[i..j];
    (f.matches('{').count() == f.matches('}').count()).then(|| f.to_string())
}

const GLASS: &str =
    "fn facade_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool)->vec3f{";
const FILM: &str = "let film=facade_glass(p,n,coating,light,fp,false);";
const GENERIC: &str = "let reflectedSky=city_reflection(p,n,paneRay,footprint,window_sky(p,paneRay,light*vis*sat(dot(n,g.sun.xyz))));";
const FACE: &str = "let faceWeight=select(.15+.18*clear,.25+.39*clear,g.optics.x>.5);";
const RELIEF: &str = "fn relief_hit(p:vec3f,r:vec3f,best:Bounce,water:bool)->Bounce{";
const BUILDING: &str = "fn building_light(o:vec3f,ray:vec3f,hit:CityHit,fp:f32,dist:f32)->vec3f{";

fn generate(scene: &str, mode: Mode) -> Option<String> {
    // Preserve the installed renderer if an unrelated mode replaces the
    // reflection path. A changed city traversal must still go through city_ray.
    if scene.contains("fn f1_")
        || !scene.contains("let hit=scene_ray(o,ray,fp,dist,false);")
        || !scene.contains("let reach=mix(500.,1100.,1.-smoothstep(650.,2450.,dist));")
        || !scene.contains("hit=relief_hit(p,r,hit,water);")
        || !scene.contains("let b=city_ray(p,r,limit);")
    {
        return None;
    }
    let mut out = scene.to_owned();
    // Use the existing gloss lobe's sqrt(2/(exponent+2)) angular width.
    // Generic walls have only a filtered aperture, not a measured roughness.
    edit(
        &mut out,
        FILM,
        r#"let f1_coverage=4.*w.x*w.y;
      let f1_rough=sqrt(2./(2.+1650./(1.+min(fp,3.)*2.)));
      let film=f1_glass(p,n,coating,light,fp,false,vec4f(f1_coverage*pitch.x*pitch.y,f1_coverage,mask*select(.42,.69,k==1.||k==5.),f1_rough));"#,
    )?;
    edit(
        &mut out,
        GENERIC,
        r#"let f1_window=vec4f((.832*.64)/((.254+.09*k)*.292),glazing,window*(.086+.11*k),mix(.049,.089,blur));
   let reflectedSky=f1_reflection(p,n,paneRay,footprint,window_sky(p,paneRay,light*vis*sat(dot(n,g.sun.xyz))),f1_window);"#,
    )?;

    // An optional exterior profile can restore *real* glazing at a
    // different share. Exclude that glass instead of assuming the stock mix.
    if scene.contains("const A2_FILM:bool=") {
        if !scene.contains("let filmWeight=select(0.,cover,A2_FILM && a2.pane.w>0.);") {
            return None;
        }
        edit(
            &mut out,
            "let f1_coverage=4.*w.x*w.y;",
            "let f1_coverage=select(4.*w.x*w.y,1.,filmWeight>0. || k==3.);",
        )?;
    }

    // Specialize the actual incoming glass code. All uninterrupted glass,
    // framed or otherwise, still calls the original facade_glass.
    let mut glass = function(scene, GLASS)?;
    edit(
        &mut glass,
        GLASS,
        "fn f1_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool,pane:vec4f)->vec3f{",
    )?;
    edit(
        &mut glass,
        "let env=city_reflection(p,n,ray,fp,environment);",
        "",
    )?;
    edit(
        &mut glass,
        FACE,
        &format!(
            "{FACE}{}",
            r#"
 let f1_share=pane.z*mix(faceWeight,.965,fresnel)*(1.-twilight()*(.43-.52*smoothstep(0.,.46,exposure)));
 let env=f1_reflection(p,n,ray,fp,environment,vec4f(pane.xy,f1_share,pane.w));"#
        ),
    )?;

    // Same hit, same sky and BRDF. In unresolved panes move the *secondary*
    // grid towards its existing .35 coverage, never replace the hit by a sky.
    let mut building = function(scene, BUILDING)?;
    edit(
        &mut building,
        BUILDING,
        "fn f1_building(o:vec3f,ray:vec3f,hit:CityHit,fp:f32,dist:f32,coarse:f32)->vec3f{",
    )?;
    let band = r#"    let uv=vec2f(dot(q.xz,vec2f(hit.face.z,-hit.face.x)),q.y)/vec2f(3.4,3.65);
    let window=abs(fract(uv)-.5);
    let band=1.-smoothstep(vec2f(.245,.232),vec2f(.351,.37),window);"#;
    edit(&mut building, band, "")?;
    edit(
        &mut building,
        "    let filtered=mix(band.x*band.y,.35,smoothstep(.48,2.7,fp*(1.+hit.d/max(12.,dist))));",
        &format!(
            r#"    let blur=max(coarse,smoothstep(.48,2.7,fp*(1.+hit.d/max(12.,dist))));
    var filtered=.35;
    if blur<1. {{
{band}
       filtered=mix(band.x*band.y,.35,blur);
    }}"#
        ),
    )?;

    // Retain the complete march, depth refinement, shadow, terrain normal,
    // snow field and low-frequency variation. Reorder only overwritten work.
    let mut relief = function(scene, RELIEF)?;
    edit(
        &mut relief,
        RELIEF,
        "fn f1_relief(p:vec3f,r:vec3f,best:Bounce,water:bool,coarse:f32)->Bounce{",
    )?;
    let sea =
        "       if level<.2 {shade=mix(vec3f(.015,.079,.109),horizon(),.29*pow(1.-sat(-r.y),3.));}";
    let urban = "       let urban=1.-smoothstep(.71,1.22,length((h.xz-vec2f(2160.,-2430.))/vec2f(1730.,3370.)));";
    let level = "       let level=bed(h.xz);";
    edit(&mut relief, sea, "")?;
    edit(&mut relief, urban, "")?;
    edit(
        &mut relief,
        level,
        &format!(
            r#"{level}
       if level<.2 {{
          /*F261_COUNT(6)*/
          return f1_ground(hi,mix(vec3f(.015,.079,.109),horizon(),.29*pow(1.-sat(-r.y),3.)));
       }}
{urban}
       let paved=level>.2 && level<90. && urban>0.;
       if paved && urban>=1. && no_direct_sun() {{
          /*F261_COUNT(6)*/
          return f1_ground(hi,f1_paving(h,0.,coarse));
       }}"#
        ),
    )?;
    let sun = "       if sun>0. {sun*=1.-.97*horizon_shadow(vec3f(h.x,level,h.z));}";
    let i = relief.find("       // No direct sun in twilight:")?;
    let j = relief.find(sun)? + sun.len();
    let lighting = relief.get(i..j)?.to_owned();
    relief.replace_range(i..j, "");
    let rock = "       let rock=smoothstep(.10,.58,1.-n.y);";
    edit(
        &mut relief,
        rock,
        &format!(
            r#"{lighting}
       if paved && urban>=1. {{
          /*F261_COUNT(6)*/
          return f1_ground(hi,f1_paving(h,sun,coarse));
       }}
{rock}"#
        ),
    )?;
    edit(
        &mut relief,
        "let variation=noise(h.xz*.0059)+.46*noise(h.xz*.023);",
        r#"var detail=.5;
       if coarse<1. {detail=mix(noise(h.xz*.023),.5,coarse);}
       let variation=noise(h.xz*.0059)+.46*detail;"#,
    )?;
    edit(
        &mut relief,
        r#"       if level>.2 && level<90. && urban>0. {
          let block=noise(h.xz*.013)+.38*noise(h.xz*.09);
          let paving=mix(vec3f(.071,.117,.104),vec3f(.262,.269,.271),smoothstep(.24,.66,block));
          shade=mix(shade,paving*(.31+.61*sun),urban);
       }"#,
        "       if paved {shade=mix(shade,f1_paving(h,sun,coarse),urban);}",
    )?;
    let filtering = mode == Mode::Filtered;
    out.push_str(&format!(
        "\nconst F1_FILTER:bool={filtering};\n{LIB}\n{building}\n{relief}\n{glass}\n"
    ));
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::gpu::{pages, SCENE};

    #[test]
    fn f1_switch_and_drift() {
        assert_eq!(mode(Some("1")), Some(Mode::Filtered));
        assert_eq!(mode(Some("exact")), Some(Mode::Exact));
        for value in [None, Some(""), Some("0"), Some("garbage")] {
            assert_eq!(mode(value), None);
        }
        for token in [
            FILM,
            GENERIC,
            FACE,
            RELIEF,
            BUILDING,
            "let b=city_ray(p,r,limit);",
        ] {
            assert!(
                generate(&SCENE.replacen(token, "", 1), Mode::Filtered).is_none(),
                "{token}"
            );
        }
        let applied = generate(SCENE, Mode::Filtered).unwrap();
        assert!(generate(&applied, Mode::Filtered).is_none());
    }

    #[test]
    fn f1_naga_and_routing() {
        use naga::valid::{Capabilities, ValidationFlags, Validator};
        for bounds in [false, true] {
            let key = format!("const CITY_BOUNDS:bool={bounds};");
            let src = SCENE.replace("const CITY_BOUNDS:bool=false;", &key);
            for mode in [Mode::Exact, Mode::Filtered] {
                let scene = generate(&src, mode).expect("F1 failed to install");
                assert_eq!(scene.matches(&key).count(), 1);
                assert_eq!(scene.matches("let film=f1_glass(").count(), 1);
                assert_eq!(scene.matches("let reflectedSky=f1_reflection(").count(), 1);
                for original in [
                    GLASS,
                    BUILDING,
                    RELIEF,
                    "fn city_query(",
                    "fn scene_ray(",
                    "fn water_radiance(",
                ] {
                    assert!(
                        scene.contains(&function(&src, original).unwrap()),
                        "{original}"
                    );
                }
                for original in [
                    "facade_glass(p,n,c,light*vis,footprint,material==37.)",
                    "facade_glass(p,n,albedo,sun,fp,true)",
                    "facade_glass(p,n,c,light*vis,footprint,false)",
                ] {
                    assert!(scene.contains(original));
                }
                assert!(scene.contains("if hi>=best.d {break;}"));
                for shader in [pages::source(&scene), scene] {
                    let module = naga::front::wgsl::parse_str(&shader)
                        .unwrap_or_else(|e| panic!("{}", e.emit_to_string(&shader)));
                    Validator::new(ValidationFlags::all(), Capabilities::empty())
                        .validate(&module)
                        .unwrap_or_else(|e| panic!("{e:?}"));
                }
            }
        }
    }
}
