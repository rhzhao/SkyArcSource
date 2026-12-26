//! Mac Dev, view-dependent scheduling for isolated window emitters.
//! The main draw and all intersection and receiver shaders remain in place.
use crate::world::Mesh;
use std::borrow::Cow;
#[path = "f1_group.rs"]
mod grouped;
#[path = "f1_panes.rs"]
mod panes;

const LIB: &str = include_str!("f1_261.wgsl");
const PENDING: &str = "const F1_PHYSICAL:bool=false;";
const ENABLED: &str = "const F1_PHYSICAL:bool=true;";

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Mode {
    Exact,
    Procedural,
    Filtered,
    Early,
    Emit,
    Share,
    Group,
}
fn mode(value: Option<&str>) -> Option<Mode> {
    match value {
        Some("1") => Some(Mode::Filtered),
        Some("exact") => Some(Mode::Exact),
        Some("proc") => Some(Mode::Procedural),
        Some("early") => Some(Mode::Early),
        Some("share") => Some(Mode::Share),
        Some("group") => Some(Mode::Group),
        Some("emit") => Some(Mode::Emit),
        _ => None,
    }
}
// Exactly one optional wall treatment and one emitter treatment. Parse
// before touching the shader so any invalid pair restores the entire scene.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct Selection {
    mode: Mode,
    walls: Option<Mode>,
}
impl Selection {
    fn parse(value: &str) -> Option<Self> {
        let Some((a, b)) = value.split_once(',') else {
            return Some(Self {
                mode: mode(Some(value))?,
                walls: None,
            });
        };
        let (a, b) = (mode(Some(a))?, mode(Some(b))?);
        let wall = |m| matches!(m, Mode::Share | Mode::Group);
        if wall(a) == wall(b) {
            return None;
        }
        let (walls, mode) = if wall(a) { (a, b) } else { (b, a) };
        Some(Self {
            mode,
            walls: Some(walls),
        })
    }
    fn name(self) -> String {
        match self.walls {
            None => format!("{:?}", self.mode),
            Some(wall) => format!("{wall:?}+{:?}", self.mode),
        }
    }
    fn build(self, scene: &str, read_only: bool) -> Option<String> {
        if let Some(wall) = self.walls {
            if scene.contains("fn f1_") || scene.contains("let f1_shared=") {
                return None;
            }
            let staged = grouped::layer(scene, wall == Mode::Group)?;
            let mut out = generate_for(&staged, self.mode, read_only)?;
            // F1 single-mode layouts reuse slots 0..15. A compound candidate
            // is evaluated only on a clean build and owns no atomic markers.
            for i in 0..16 {
                out = out.replace(&format!("/*F261_COUNT({i})*/"), "");
            }
            return Some(out);
        }
        generate_for(scene, self.mode, read_only)
    }
}
fn active(name: &str) -> bool {
    !matches!(
        std::env::var(name).ok().as_deref().map(str::trim),
        None | Some("") | Some("0") | Some("off") | Some("OFF") | Some("base")
    )
}
// B validates the city before this point, and its direct, shared and fallback
// submissions can all own distinct vertex storage. This entry takes no Mesh.
// The same entry is used even with B disabled within a B-enabled executable.
#[allow(dead_code)]
pub(super) fn readonly(scene: Cow<'static, str>) -> Cow<'static, str> {
    install(scene, true)
}
fn immutable_request() -> bool {
    active("SKY261_B") || active("SKY261_F_READONLY")
}
#[allow(dead_code)]
pub(super) fn source(scene: Cow<'static, str>) -> Cow<'static, str> {
    install(scene, immutable_request())
}
fn install(scene: Cow<'static, str>, read_only: bool) -> Cow<'static, str> {
    let Ok(value) = std::env::var("SKY261_F") else {
        return scene;
    };
    if matches!(value.as_str(), "" | "off" | "OFF" | "base" | "0") {
        return scene;
    }
    let Some(choice) = Selection::parse(&value) else {
        eprintln!("SKY261_F: R6 rejected unknown or conflicting selection {value:?}, preserving incoming scene");
        return scene;
    };
    if choice.walls.is_some() && std::env::var("SKY261_F_COUNTS").as_deref() == Ok("1") {
        eprintln!("SKY261_F: R6 rejected combined counters, test each mode separately");
        return scene;
    }
    if active("SKY261_A2") && !scene.contains("const A2_FILM:bool=") {
        eprintln!(
            "SKY261_F: A2 requested but inactive or wired too late, preserving incoming scene"
        );
        return scene;
    }
    match choice.build(&scene, read_only) {
        Some(active) => {
            let physical = match choice.mode {
                Mode::Procedural | Mode::Share | Mode::Group => "original",
                _ if read_only => "exact-quarter",
                _ => "isolated-pending",
            };
            eprintln!(
                "SKY261_F: R6 {} readonly={read_only} physical={physical} (Arc07 Dev windows)",
                choice.name()
            );
            active.into()
        }
        None => {
            eprintln!("SKY261_F: unexpected shader source, preserving incoming scene");
            scene
        }
    }
}

fn exclusive_tag_reader(enabled: impl Fn(&str) -> bool) -> bool {
    [
        "SKY261_A",
        "SKY261_A1",
        "SKY261_A5",
        "SKY261_A6",
        "SKY261_A6R2",
        "SKY261_A6R3",
        "SKY261_A6R4",
        "SKY261_A6R5",
        "SKY261_B_WINDOW",
        "SKY261_B_BASE",
        "SKY261_D2",
        "SKY261_HOUSE",
        "SKY261_WINDOW",
    ]
    .into_iter()
    .any(enabled)
}

// Derive and commit the labels on the same upload, after the reflection
// grid and the vehicle ray trees were built. No cache or frame state.
#[allow(dead_code)]
pub(super) fn prepare(scene: Cow<'static, str>, city: &mut Mesh, map: bool) -> Cow<'static, str> {
    prepare_after_sources(scene, city, map, false)
}

// Only a recognized D2 host that captures its labels before A2/F1, then
// consumes final indices exclusively, can call this narrower exception.
#[allow(dead_code)]
pub(super) fn after_d2(scene: Cow<'static, str>, city: &mut Mesh, map: bool) -> Cow<'static, str> {
    prepare_after_sources(scene, city, map, true)
}
fn prepare_after_sources(
    scene: Cow<'static, str>,
    city: &mut Mesh,
    map: bool,
    d2_checked: bool,
) -> Cow<'static, str> {
    if !scene.contains("const F1_CAN_PANES:bool=true;") || scene.matches(PENDING).count() != 1 {
        return scene;
    }
    assert!(
        !immutable_request(),
        "F1: refusing city stamps after B verification"
    );
    if exclusive_tag_reader(|k| {
        if (d2_checked && k == "SKY261_D2") || !active(k) {
            return false;
        }
        eprintln!("SKY261_F: R6 original physical panes reserved by {k}");
        true
    }) {
        return scene;
    }
    if map
        || cfg!(feature = "survey143")
        || cfg!(test) && (active("ATLAS_REFERENCE") || active("ATLAS_DISTRICTS"))
    {
        eprintln!(
            "SKY261_F: preserving original physical panes for this data source or tag reader"
        );
        return scene;
    }
    stamp(scene, city)
}
fn stamp(scene: Cow<'static, str>, city: &mut Mesh) -> Cow<'static, str> {
    let Some(plan) = panes::plan(city) else {
        eprintln!("SKY261_F: unsupported geometry or tags, preserving physical panes");
        return scene;
    };
    eprintln!(
        "SKY261_F: isolated {}/{} rectangles (32 {}, 37 {})",
        plan.stamps.len(),
        plan.candidates,
        plan.clear,
        plan.stamps.len() - plan.clear
    );
    if plan.stamps.is_empty() {
        return scene;
    }
    let output = scene.replacen(PENDING, ENABLED, 1);
    for (ids, w) in plan.stamps {
        for j in ids {
            city.vertices[j as usize].paint[3] = w;
        }
    }
    output.into()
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

// The derivatives remain in uniform control flow. Restrict the extra cross
// and dot to relevant surface families. No extra operations for exact/emit/share.
fn footprint(out: &mut String, measure: bool, physical: bool) -> Option<()> {
    let jac = "let footprint=max(.01,length(fwidth(s.local)));";
    if !measure {
        return edit(out, jac, &format!("{jac}\n let f1_j=0.;"));
    }
    // The new cross product is only useful on filterable senders. k=3
    // never emits a film. k=5 has coverage .580648, above the .56 cap.
    let physical_gate = if physical {
        " || ((f1_kind==32. || f1_kind==37.) && s.paint.w-f1_kind>.26)"
    } else {
        ""
    };
    edit(
        out,
        jac,
        &format!(
            r#"{jac}
 let f1_dy=dpdy(s.local);let f1_dx=dpdx(s.local);
 var f1_j=0.;
 if f1_main() {{
    let f1_kind=round(s.paint.w);
    let f1_proc=abs(n.y)<.58 && (f1_kind==1. || f1_kind==2. || f1_kind==4.) && s.paint.w-f1_kind<=.3125;
    if (s.part==3.5 && (f1_proc{physical_gate})) || (s.part>=.5 && s.part<1.5 && n.y<.7) {{
       let f1_cross=cross(f1_dy,f1_dx);
       f1_j=dot(f1_cross,f1_cross);
    }}
 }}"#
        ),
    )
}

const DISC: &str = "let disc=.454*pow(a,23.)+.81*pow(a,162.)+1.02*pow(a,920.);";
const ZENITH: &str = "var c=mix(horizon(),zenith,1.-exp(-y*mix(6.2,3.6,moist)));";
#[cfg(test)]
fn generate(scene: &str, mode: Mode) -> Option<String> {
    generate_for(scene, mode, false)
}

fn generate_for(scene: &str, mode: Mode, read_only: bool) -> Option<String> {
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
    if matches!(mode, Mode::Group | Mode::Share) {
        return grouped::source(scene, mode == Mode::Group);
    }
    // The exact sky shortcuts require these facts
    // independently of the emitter tier. Never infer a new sky model.
    for anchor in [
        "const EARTH_RADIUS=6371000.;",
        "const TW_MID_ALT=3000.;",
        "const TW_HIGH_ALT=8500.;",
        "if t<=0.||t>=limit||t>=far.y{return c;}",
        "let sea=smoothstep(max(0.,dep-.005),dep+.005,-rd.y);",
        "let haze=mix(twilight_sky(rd),marine_scatter(rd)*.82,sea);",
        "if no_direct_sun(){return vec3f(0.);}",
        "let y=max(rd.y,0.);",
        "if afterglow(){",
        "return max(vec3f(0.),sky_from(p,dir)-sunColor()*disc*(1.-sat(exposure)));",
        "c+=sunColor()*(.166*pow(a,4.)+.454*pow(a,23.)+.81*pow(a,162.)+1.02*pow(a,920.));",
        "let blend=smoothstep(-.04,.06,ray.y);",
        "environment=mix(vec3f(.042,.097,.105),environment,blend);",
        "sunColor()*gloss*light*smoothstep(0.,.07,dot(n,g.sun.xyz))*(.69+1.6*fresnel)*blend;",
        DISC,
        ZENITH,
    ] {
        if !scene.contains(anchor) {
            return None;
        }
    }
    // The sender whitelist is tied to these exact material and angle rules.
    // If they drift, the original shader remains in place.
    if matches!(mode, Mode::Filtered | Mode::Early | Mode::Procedural)
        && [
            "if k>=1.&&k<=5.&&abs(n.y)<.58{",
            "if k==5.{w=vec2f(.401,.362);}",
            "let k=round(a.w);",
            "}else if s.part<1.5&&n.y<.7{",
        ]
        .iter()
        .any(|&key| !scene.contains(key))
    {
        return None;
    }
    let mut out = scene.to_owned();
    let _ = function(scene, BUILDING)?;
    footprint(
        &mut out,
        !matches!(mode, Mode::Exact | Mode::Emit),
        !read_only && mode != Mode::Procedural,
    )?;
    edit(
        &mut out,
        "fn district_paving(a:vec4f,p:",
        "fn district_paving(f1_j:f32,a:vec4f,p:",
    )?;
    edit(
        &mut out,
        "district_paving(s.paint,p,footprint,n,light",
        "district_paving(f1_j,s.paint,p,footprint,n,light",
    )?;
    let film="f1_glass(p,n,coating,light,fp,false,vec4f(f1_coverage*pitch.x*pitch.y,f1_coverage,mask*select(.42,.69,k==1.||k==5.),f1_j),k,sky)";
    let route = if scene.contains("const A2_FILM:bool=") {
        if !scene.contains("let filmWeight=select(0.,cover,A2_FILM && a2.pane.w>0.);") {
            return None;
        }
        format!(
            r#"var film=vec3f(0.);
      if filmWeight>0. || k==3. {{
         /*F261_COUNT(15)*/
         film=facade_glass(p,n,coating,light,fp,false);
      }} else {{
         film={film};
      }}"#
        )
    } else {
        format!("let film={film};")
    };
    edit(
        &mut out,
        FILM,
        &format!("let f1_coverage=4.*w.x*w.y;\n      {route}"),
    )?;
    edit(
        &mut out,
        GENERIC,
        r#"let f1_fill=mix(.832*.64,glazing,blur);
   let f1_window=vec4f((.832*.64)/((.254+.09*k)*.292),f1_fill,window*(.086+.11*k),f1_j);
   let reflectedSky=f1_reflection(p,n,paneRay,footprint,window_sky(p,paneRay,light*vis*sat(dot(n,g.sun.xyz))),f1_window,-1.);"#,
    )?;
    let physical = "    if material==32. || material==37. || material==63.{";
    let allow_stamps = !read_only && mode != Mode::Procedural;
    if allow_stamps {
        edit(
            &mut out,
            physical,
            &format!(
                "{physical}{}",
                r#"
       if F1_PHYSICAL && f1_main() && (material==32. || material==37.) && s.paint.w-material>.26 {
          let stamp=round((s.paint.w-material-.25)*4096.);
          let fill=floor(stamp/64.);
          let area=stamp-64.*fill;
          if fill>=1. && fill<=8. && area>=1. && area<=44. {
             /*F261_COUNT(12)*/
             let pane=vec4f(area*.125,fill*.0625,1.,f1_j);
             return tonemap(fog(f1_glass(p,n,c,light*vis,footprint,material==37.,pane,material,vec3f(0.)),s.p));
          }
       }"#
            ),
        )?;
    } else if read_only && mode != Mode::Procedural {
        // The authored .25 material is enough to schedule an algebraically
        // exact emitter. It proves neither size nor isolation. Without a live
        // mesh estimate the physical emitter cannot simplify the receiver.
        let exact = r#"
       if f1_main() && (material==32. || material==37.) && abs(s.paint.w-material-.25)<.0001 {
          /*F261_COUNT(12)*/
          let plain=vec4f(0.,0.,1.,0.);
          return tonemap(fog(f1_glass(p,n,c,light*vis,footprint,material==37.,plain,material,vec3f(0.)),s.p));
       }"#;
        edit(&mut out, physical, &format!("{physical}{exact}"))?;
    }
    let mut glass = function(scene, GLASS)?;
    edit(&mut glass,GLASS,"fn f1_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool,pane:vec4f,kind:f32,known_sky:vec3f)->vec3f{")?;
    edit(
        &mut glass,
        "var environment=window_sky(p,ray,exposure);",
        "var environment=known_sky;\n if kind>30. {environment=f1_sky(p,ray,exposure);}",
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
 let f1_weight=mix(faceWeight,.965,fresnel);
 let f1_twilight=1.-twilight()*(.43-.52*smoothstep(0.,.46,exposure));
 let f1_share=pane.z*f1_weight*f1_twilight;
 let env=f1_reflection(p,n,ray,fp,environment,vec4f(pane.xy,f1_share,pane.w),kind);"#
        ),
    )?;
    edit(
        &mut glass,
        "env*(1.-twilight()*(.43-.52*smoothstep(0.,.46,exposure))),mix(faceWeight,.965,fresnel)",
        "env*f1_twilight,f1_weight",
    )?;
    emitter_sky(scene, &mut out, &mut glass)?;
    if mode == Mode::Emit {
        let main = function(LIB, "fn f1_main(")?;
        out.push_str(&format!("\nconst F1_FILTER:bool=false;\nconst F1_CAN_PANES:bool={allow_stamps};\n{PENDING}\n{main}\n{SKY}\n{EMIT}\n{glass}\n"));
        return (scene.matches("reflected").count() == out.matches("reflected").count())
            .then_some(out);
    }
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
          return f1_ground(hi,mix(vec3f(.015,.079,.109),horizon(),.29*pow(1.-sat(-r.y),3.)));
       }}
{urban}
       let paved=level>.2 && level<90. && urban>0.;
       if paved && urban>=1. && no_direct_sun() {{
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
    edit(
        &mut relief,
        "water:bool,coarse:f32)",
        "water:bool,sender:f32,fp:f32,dist:f32)",
    )?;
    // The sea always uses its exact material and has no coarse detail.
    // Avoid evaluating either distance ramp before its early return.
    edit(
        &mut relief,
        urban,
        &format!(
            r#"       let coarse=sender*smoothstep(32.,96.,hi)*smoothstep(1.25,2.05,fp*(1.+hi/max(12.,dist)));
       if coarse>=1. {{ /*F261_COUNT(14)*/ }}
{urban}"#
        ),
    )?;
    // E2 verifies a fixed set of texture references including comment text.
    let relief = relief
        .lines()
        .filter(|line| !line.trim_start().starts_with("//"))
        .collect::<Vec<_>>()
        .join("\n");
    let filtering = mode != Mode::Exact;
    let mut library = LIB.to_owned();
    if read_only && mode != Mode::Procedural {
        edit(
            &mut library,
            "if !f1_main() || !(pane.x>0. && pane.y>0. && pane.z>=0.) {",
            "if !f1_main() || (kind<=30. && !(pane.x>0. && pane.y>0. && pane.z>=0.)) {",
        )?;
        edit(
            &mut library,
            "let eligible=f1_filter(n,ray,dist,fade,pane,kind);",
            "var eligible=0.;\n if kind<=30. {eligible=f1_filter(n,ray,dist,fade,pane,kind);}",
        )?;
    }
    let defer = mode != Mode::Early;
    out.push_str(&format!(
        "\nconst F1_FILTER:bool={filtering};\nconst F1_DEFER:bool={defer};\nconst F1_CAN_PANES:bool={allow_stamps};\n{PENDING}\n{library}\n{SKY}\n{relief}\n{glass}\n"
    ));
    if scene.matches("reflected").count() != out.matches("reflected").count() {
        return None;
    }
    Some(out)
}

// Only the separately instrumented host has this call. A clean cfg(test)
// binary stays unchanged even when both diagnostic variables are inherited.
#[cfg(all(test, target_os = "macos"))]
#[allow(dead_code)]
pub(super) fn diagnostic_angles(scene: Cow<'static, str>, active: bool) -> Cow<'static, str> {
    if !active
        || std::env::var("SKY261_F_COUNTS").as_deref() != Ok("1")
        || std::env::var("SKY261_F_ANGLE").as_deref() != Ok("1")
        || !scene.contains("const F1_FILTER:bool=true;")
        || !matches!(
            mode(std::env::var("SKY261_F").ok().as_deref()),
            Some(Mode::Filtered | Mode::Early | Mode::Procedural)
        )
    {
        return scene;
    }
    let out = angle_probes(scene.into_owned()).expect("F1 R6 angle probe layout changed");
    eprintln!("SKY261_F_ANGLE: generic wall probes in F1 slots 0..6, primary district control 7");
    out.into()
}
// Dedicated diagnostic layout. Never reserve any of F2's 16..31.
#[cfg(all(test, target_os = "macos"))]
fn angle_probes(mut out: String) -> Option<String> {
    for i in 0..16 {
        out = out.replace(&format!("/*F261_COUNT({i})*/"), "");
    }
    edit(
        &mut out,
        "}else if s.part<1.5&&n.y<.7{",
        r#"}else if s.part<1.5&&n.y<.7{
   if f1_main() {
      /*F261_COUNT(0)*/
      if abs(n.y)>=.54 && abs(n.y)<.62 { /*F261_COUNT(1)*/ }
   }"#,
    )?;
    let district = "if k>=1.&&k<=5.&&abs(n.y)<.58{";
    edit(
        &mut out,
        district,
        &(String::from(district) + "\n   if f1_main() { /*F261_COUNT(7)*/ }"),
    )?;
    let anchor = "let coarse=eligible*(1.-smoothstep(.54,.58,abs(n.y)));";
    edit(
        &mut out,
        anchor,
        &(String::from(anchor)
            + r#"
 if kind<0. {
    /*F261_COUNT(2)*/
    if abs(n.y)>=.54 && abs(n.y)<.58 {
       /*F261_COUNT(3)*/
       if eligible>0. { /*F261_COUNT(5)*/ }
    }
    if abs(n.y)>=.58 && abs(n.y)<.62 {
       /*F261_COUNT(4)*/
       if eligible>0. { /*F261_COUNT(6)*/ }
    }
 }
"#),
    )?;
    Some(out)
}
// Emitter-only experiment. No second traversal, no modification of the
// material on any hit, no projected-area cost and no approximate BRDF.
const SKY: &str = r#"
fn f1_sky(p:vec3f,r:vec3f,exposure:f32)->vec3f{
 if !f1_main() {return window_sky(p,r,exposure);}
 if afterglow() && p.y>0. && p.y<TW_MID_ALT && r.y< -.037 {
    /*F261_COUNT(11)*/
    return marine_scatter(r)*.82;
 }
 if !sunset() && r.y<=0. {
    // sky_from has zero zenith contribution on a descending ray. If
    // exposure is zero, window_sky subtracts the entire narrow sun disc.
    let a=sat(dot(r,g.sun.xyz));
    if a==0. { /*F261_COUNT(10)*/ return max(vec3f(0.),horizon()); }
    if exposure<=0. {
       /*F261_COUNT(10)*/
       return max(vec3f(0.),horizon()+sunColor()*(.166*pow(a,4.)));
    }
 }
 return window_sky(p,r,exposure);
}

fn f1_generic(p:vec3f,r:vec3f,exposure:f32,window:f32,fill:f32)->vec3f{
 if f1_main() {
    if window==0. {return vec3f(0.);}
    if fill<.56 {return f1_sky(p,r,exposure);}
 }
 return window_sky(p,r,exposure);
}
"#;
const EMIT: &str = r#"
fn f1_reflection(p:vec3f,n:vec3f,ray:vec3f,fp:f32,background:vec3f,pane:vec4f,kind:f32)->vec3f{
 if f1_main() {
    let d=length(p-g.origin.xyz-g.eye.xyz);
    if d<3200. {
       if pane.z==0. { /*F261_COUNT(7)*/ return background; }
       if pane.y<.56 { /*F261_COUNT(0)*/ }
       if kind>30. { /*F261_COUNT(8)*/ }
    }
 }
 return city_reflection(p,n,ray,fp,background);
}
"#;

fn emitter_sky(scene: &str, out: &mut String, glass: &mut String) -> Option<()> {
    let extra = if scene.contains("const A2_FILM:bool=") {
        " && filmWeight<=0."
    } else {
        ""
    };
    edit(
        out,
        "let sky=window_sky(p,dir,exposure);",
        &format!(
            r#"var sky=vec3f(0.);
   if k!=3. && k!=5. && a.w-k<=.3125 && mask>.025{extra} {{
      sky=f1_sky(p,dir,exposure);
   }}else{{sky=window_sky(p,dir,exposure);}}"#
        ),
    )?;
    edit(
        out,
        "window_sky(p,paneRay,light*vis*sat(dot(n,g.sun.xyz)))",
        "f1_generic(p,paneRay,light*vis*sat(dot(n,g.sun.xyz)),window,f1_fill)",
    )?;
    edit(
        glass,
        "if kind>30. {environment=f1_sky(p,ray,exposure);}",
        r#"if kind>30. {
    if ray.y<= -.04 {
       // The original blend below would overwrite environment completely.
       /*F261_COUNT(6)*/
       environment=vec3f(.042,.097,.105);
    }else{environment=f1_sky(p,ray,exposure);}
 }"#,
    )?;
    edit(
        glass,
        "let gloss=select(pow(sat(dot(ray,g.sun.xyz)),1650./(1.+min(fp,3.)*2.)),0.,nosun);",
        r#"var gloss=0.;
 if !nosun && blend>0. && light!=0. && dot(n,g.sun.xyz)>0. && dot(ray,g.sun.xyz)>0. {
    gloss=pow(sat(dot(ray,g.sun.xyz)),1650./(1.+min(fp,3.)*2.));
 }"#,
    )?;
    Some(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::gpu::{pages, SCENE};

    #[test]
    fn f1_switch_and_drift() {
        assert_eq!(mode(Some("1")), Some(Mode::Filtered));
        assert_eq!(mode(Some("exact")), Some(Mode::Exact));
        for value in [None, Some(""), Some("0"), Some("garbage"), Some("shade")] {
            assert_eq!(mode(value), None);
        }
        for token in [
            FILM,
            GENERIC,
            FACE,
            RELIEF,
            BUILDING,
            "let b=city_ray(p,r,limit);",
            "const TW_MID_ALT=3000.;",
            DISC,
            ZENITH,
            "let blend=smoothstep(-.04,.06,ray.y);",
        ] {
            assert!(
                generate(&SCENE.replacen(token, "", 1), Mode::Filtered).is_none(),
                "{token}"
            );
        }
        for anchor in [DISC, ZENITH, "let blend=smoothstep(-.04,.06,ray.y);"] {
            assert!(generate(&SCENE.replacen(anchor, "", 1), Mode::Emit).is_none());
        }
        for flag in [
            "A", "A1", "A5", "A6", "A6R2", "A6R3", "A6R4", "A6R5", "B_WINDOW", "B_BASE", "D2",
            "HOUSE", "WINDOW",
        ] {
            assert!(exclusive_tag_reader(|key| key == format!("SKY261_{flag}")));
        }
        assert!(!exclusive_tag_reader(|key| matches!(
            key,
            "SKY261_A2" | "SKY261_A3"
        )));
        let applied = generate(SCENE, Mode::Filtered).unwrap();
        assert!(generate(&applied, Mode::Filtered).is_none());
    }

    #[test]
    fn f1_r5_restricted_work_and_early_sea() {
        for readonly in [false, true] {
            for mode in [
                Mode::Filtered,
                Mode::Early,
                Mode::Procedural,
                Mode::Exact,
                Mode::Emit,
                Mode::Share,
                Mode::Group,
            ] {
                let shader = generate_for(SCENE, mode, readonly).unwrap();
                let filtered = matches!(mode, Mode::Filtered | Mode::Early | Mode::Procedural);
                assert_eq!(shader.contains("let f1_cross=cross("), filtered);
                assert_eq!(shader.contains("let f1_kind=round(s.paint.w);"), filtered);
                assert_eq!(
                    shader.contains("f1_kind==32."),
                    filtered && !readonly && mode != Mode::Procedural
                );
                if filtered {
                    assert!(shader.contains("f1_kind==1. || f1_kind==2. || f1_kind==4."));
                    assert!(shader.contains("s.part>=.5 && s.part<1.5 && n.y<.7"));
                    assert!(!shader.contains("f1_kind==5."));
                }
                if filtered || mode == Mode::Exact {
                    let relief = function(&shader, "fn f1_relief(").unwrap();
                    assert!(
                        relief.find("if level<.2").unwrap()
                            < relief.find("let coarse=sender").unwrap()
                    );
                }
            }
        }
        let altered = SCENE.replacen(
            "if k==5.{w=vec2f(.401,.362);}",
            "if k==5.{w=vec2f(.3,.3);}",
            1,
        );
        assert!(generate(&altered, Mode::Filtered).is_none());
    }
    #[test]
    fn f1_r5_saturated_mean_thin_footprint() {
        let fp = (3.6f32).hypot(1.5);
        assert!(fp >= 3.8 && 3.6 * 1.5 < 2.45 * 3.63);
        let shader = generate(SCENE, Mode::Group).unwrap();
        assert!(shader.contains("f1_shared && fp>=3.8 && fade==1. && near==0."));
        assert!(shader.contains("let fade=smoothstep(.75,3.8,fp);"));
        assert!(shader.contains("let near=1.-smoothstep(.35,1.8,fp);"));
        assert!(!shader.contains("f1_j"));
    }
    #[test]
    fn f1_verify_immutable_shader() {
        use naga::valid::{Capabilities, ValidationFlags, Validator};
        for mode in [
            Mode::Emit,
            Mode::Exact,
            Mode::Early,
            Mode::Filtered,
            Mode::Procedural,
            Mode::Share,
            Mode::Group,
        ] {
            let built = generate_for(SCENE, mode, true).unwrap();
            assert!(!built.contains("const F1_CAN_PANES:bool=true;"));
            assert!(!built.contains("let stamp=round("));
            assert!(!built.contains(ENABLED));
            assert_eq!(
                built.contains("let plain=vec4f(0.,0.,1.,0.);"),
                !matches!(mode, Mode::Procedural | Mode::Share | Mode::Group)
            );
            if matches!(mode, Mode::Filtered | Mode::Early | Mode::Exact) {
                assert!(built.contains("if kind<=30. {eligible=f1_filter("));
                assert!(!built.contains("let eligible=f1_filter("));
            }
            if mode == Mode::Emit {
                assert!(!built.contains("fn f1_relief("));
            }
            if matches!(mode, Mode::Share | Mode::Group | Mode::Procedural) {
                assert_eq!(built, generate(SCENE, mode).unwrap());
            }
            for src in [built.as_str(), pages::source(&built).as_str()] {
                let module = naga::front::wgsl::parse_str(src)
                    .unwrap_or_else(|e| panic!("{}", e.emit_to_string(src)));
                Validator::new(ValidationFlags::all(), Capabilities::empty())
                    .validate(&module)
                    .unwrap();
            }
        }
    }
    #[test]
    fn f1_group_contract() {
        use naga::valid::{Capabilities, ValidationFlags, Validator};
        for mode in [Mode::Share, Mode::Group] {
            for anchor in [
                "if wet>0. && up>.58 && dist<850. {",
                "var lit=albedo*(max(fill,vec3f(.036))*contact+diffuse*jet);",
                "let fade=smoothstep(.75,3.8,fp);",
                "let frameLit=land_radiance(frame,p,n,d,light,3.5,vec3f(0.));",
                "let near=1.-smoothstep(.35,1.8,fp);",
                "if k>=1.&&k<=5.&&abs(n.y)<.58{",
            ] {
                assert!(
                    generate(&SCENE.replacen(anchor, "", 1), mode).is_none(),
                    "{anchor}"
                );
            }
            for bounds in [false, true] {
                let src = SCENE.replace(
                    "CITY_BOUNDS:bool=false",
                    &format!("CITY_BOUNDS:bool={bounds}"),
                );
                let s = generate(&src, mode).expect("window group installation failed");
                assert!(s.contains("frameLit=frame*f1_lit;"));
                assert_eq!(s.contains("let f1_many="), mode == Mode::Group);
                for forbidden in ["f1_j", "f1_cross", "f1_cell", "f1_dy", "f1_dx"] {
                    assert!(!s.contains(forbidden));
                }
                if mode == Mode::Group {
                    assert!(s.contains("let f1_many=f1_shared && fp>=3.8 && fade==1. && near==0.;"));
                }
                assert!(!s.contains("fn f1_reflection("));
                assert!(!s.contains("F1_CAN_PANES"));
                assert!(s.contains(FILM) && s.contains(GENERIC));
                for original in [
                    GLASS,
                    BUILDING,
                    RELIEF,
                    "fn city_query(",
                    "fn scene_ray(",
                    "fn city_reflection(",
                    "fn water_radiance(",
                    "fn sky_from(",
                    "fn window_sky(",
                    "fn fog(",
                    "fn ground_radiance(",
                    "fn land_radiance(",
                ] {
                    assert!(s.contains(&function(&src, original).unwrap()), "{original}");
                }
                for shader in [pages::source(&s), s] {
                    let module = naga::front::wgsl::parse_str(&shader)
                        .unwrap_or_else(|e| panic!("{}", e.emit_to_string(&shader)));
                    Validator::new(ValidationFlags::all(), Capabilities::empty())
                        .validate(&module)
                        .unwrap();
                }
            }
        }
    }

    #[test]
    fn f1_naga_and_routing() {
        use naga::valid::{Capabilities, ValidationFlags, Validator};
        for bounds in [false, true] {
            let key = format!("const CITY_BOUNDS:bool={bounds};");
            let src = SCENE.replace("const CITY_BOUNDS:bool=false;", &key);
            for mode in [
                Mode::Exact,
                Mode::Filtered,
                Mode::Early,
                Mode::Procedural,
                Mode::Emit,
            ] {
                let scene = generate(&src, mode).expect("F1 failed to install");
                assert_eq!(scene.matches(&key).count(), 1);
                assert_eq!(scene.matches("let film=f1_glass(").count(), 1);
                assert_eq!(scene.matches("let reflectedSky=f1_reflection(").count(), 1);
                assert_eq!(scene.matches("reflected").count(), 31);
                assert_eq!(scene.matches("textureSampleLevel(reflected,").count(), 4);
                assert_eq!(
                    scene
                        .matches("if hit.color.w>=1. && hit.color.w<=5. {")
                        .count(),
                    1
                );
                assert_eq!(scene.matches("hit.color.w==3.);").count(), 1);
                assert!(!scene.contains("fn f1_building("));
                assert_eq!(
                    scene.contains("1.-smoothstep(.54,.58,abs(n.y))"),
                    mode != Mode::Emit
                );
                assert_eq!(
                    scene.contains("sender*smoothstep(32.,96.,hi)"),
                    mode != Mode::Emit
                );
                for anchor in [
                    "fn f1_generic(",
                    "if ray.y<= -.04 {",
                    "if window==0.",
                    "dot(ray,g.sun.xyz)>0.",
                    "/*F261_COUNT(6)*/",
                    "/*F261_COUNT(10)*/",
                    "/*F261_COUNT(11)*/",
                ] {
                    assert!(scene.contains(anchor), "{anchor}");
                }
                for token in ["F1_SHADE", "f1_hidden(", "f1_level("] {
                    assert!(!scene.contains(token));
                }
                assert_eq!(
                    scene.contains("let f1_cross="),
                    !matches!(mode, Mode::Exact | Mode::Emit)
                );
                if mode == Mode::Emit {
                    assert!(!scene.contains("fn f1_relief("));
                    assert!(!scene.contains("let f1_cross="));
                    assert!(scene.contains("fn f1_generic("));
                }
                for rule in [
                    "g.optics.x==1.",
                    "g.origin.w==0.",
                    "g.canopy_origin.z==0.",
                    "g.flap.w==0.",
                    "g.seat.z>= -5.",
                    "!at_night()",
                    "let f1_fill=mix(.832*.64,glazing,blur);",
                    "return city_reflection(p,n,ray,fp,background);",
                ] {
                    assert!(scene.contains(rule), "{rule}");
                }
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
