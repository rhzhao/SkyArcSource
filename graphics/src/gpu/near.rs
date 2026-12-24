//! Experimental fragment entries for the streamed foreground terrain. Built only
//! with SKYARC_DEV_NEAR4=1 and a 4x main target. Unset, nothing here is created.
//!
//! `land_vs` writes a literal part 0 and `Surface.part` is flat, so every other
//! material of landscape() is unreachable. As in pages.rs the text is derived
//! from the scene at start-up. Each edit below only removes a branch that part 0
//! cannot take, or the night test that the host has already made for the frame.
//! If the scene text no longer fits, source() fails and land_fs stays in use.
//!
//! Do not split by distance. At 4x a partly covered pixel extrapolates `s.p`
//! outside its triangle, so tile bounds say nothing about `dist` in the shader.
use super::{Mesh, TimeOfDay};

/// Day, dusk and sunset first, night second. See `index`.
pub(super) const ENTRIES: [&str; 2] = ["near_fs", "near_night_fs"];

pub(super) fn wanted() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("SKYARC_DEV_NEAR4").is_some_and(|v| v == "1"))
}
pub(super) fn applies(samples: u32, wanted: bool) -> bool {
    wanted && samples == 4
}
/// Same frame value as at_night() in common.wgsl.
pub(super) fn index(time: TimeOfDay) -> usize {
    usize::from(time == TimeOfDay::Night)
}
/// The vertex stage ignores the stored part. Still refuse a page that has one.
pub(super) fn ground(m: &Mesh) -> bool {
    m.tiles.is_empty()
        && m.scenery.is_empty()
        && m.indices
            .get(..m.cut as usize)
            .is_some_and(|ix| ix.iter().all(|&i| m.vertices.get(i as usize).is_some_and(|v| v.part == 0.)))
}

/// Stderr evidence for a run, printed when the split changes.
pub(super) fn report(fitted: usize, drawn: usize) {
    use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};
    static LAST: AtomicUsize = AtomicUsize::new(usize::MAX);
    let now = fitted * 65536 + drawn;
    if LAST.swap(now, Relaxed) != now {
        eprintln!("near4: {fitted} of {drawn} tiles use the terrain entry");
    }
}
/// None keeps land_fs for every tile.
pub(super) fn module(samples: u32, scene: &str) -> Option<String> {
    if !applies(samples, wanted()) {
        return None;
    }
    source(scene).map_err(|e| eprintln!("near4: off, {e}")).ok()
}

const LAND_VS: &str = "@vertex fn land_vs(v:MeshIn)->Surface{\n let p=v.p-g.origin.xyz;\n let payload=vec4f(terrain_irradiance(v.p,v.n),grove_occlusion(v.c,v.p));\n return Surface(g.vp*vec4f(p,1.),p,v.n,payload,v.p,0.,vec2f(0.));\n}";
const FLAT: &str = "@location(4) @interpolate(flat) part:f32";
const NIGHT: &str = "fn at_night()->bool {return g.sun.w==0.&&!sunset();}";

/// (from, up to but excluding, replacement). An empty second item replaces `from` alone.
type Edit = (&'static str, &'static str, &'static str);
const FLIP: Edit = (" if s.part==3.5 && s.paint.w>=53.9 && s.paint.w<60.1 && dot(n,s.local)>0. {n=-n;}\n", "", "");

const LANDSCAPE: &[Edit] = &[
    ("fn landscape(", "", "fn near_landscape("),
    FLIP,
    (" let base=s.part<.5;\n", "", ""),
    (" if at_night(){return tonemap(fog(night_scene(s,p,n,footprint),s.p));}\n", "", ""),
    ("if base&&dist>=5180.&&!airport{return hills_lit(", "", "if dist>=5180.&&!airport{return near_hills("),
    ("let blended=base && !airport", "", "let blended=!airport"),
    ("let landing=airport && (base || (s.part==1. && n.y>.9)) && ", "", "let landing=airport && "),
    ("    if base || s.part==1. ||", "vis*=detail_sun(p,dist);", "    "),
    ("vis*=detail_sun(p,dist);}\n", "", "vis*=detail_sun(p,dist);\n"),
    ("    if s.part==7. {vis*=", "    if (base || afloat", ""),
    ("    if (base || afloat ||", "       if blended {share.hull=hull;}", "    if vis>.0 {\n       let hull=vessel_sun(p,0.);\n"),
    ("    if s.part==86. || s.part==89. {vis", " }\n var c=s.paint.rgb;", ""),
    (" if s.part==7.{\n", " }else if s.part<.5 {\n", ""),
    (" }else if s.part<.5 {\n", "", " {\n"),
    (" }else if s.part>=90.{\n", " var contact=1.;\n", " }\n"),
    ("ground_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb,jet,gear_contact(s.p))", "", "near_radiance(c,p,n,dist,light*vis,s.paint.rgb,jet,gear_contact(s.p))"),
    ("land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb)", "", "near_radiance(c,p,n,dist,light*vis,s.paint.rgb,1.,1.)"),
    ("hills_lit(s,city,footprint,share)", "", "near_hills(s,city,footprint,share)"),
    ("ground_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb,jet,contact)*(1.-.18*select(s.occlusion.y,0.,base))", "", "near_radiance(c,p,n,dist,light*vis,s.paint.rgb,jet,contact)"),
];
const RADIANCE: &[Edit] = &[
    ("fn ground_radiance(", "", "fn near_radiance("),
    ("sunlit:f32,part:f32,", "", "sunlit:f32,"),
    (" if part==0. {\n", " let incidence=", " ambient+=transfer;\n"),
    (" if architectural_surface(part) {\n", " // Warm directional light", ""),
];
const HILLS: &[Edit] = &[
    ("fn hills_lit(", "", "fn near_hills("),
    (" if at_night(){\n", " var rock=city_floor(", ""),
];
const NIGHT_GROUND: &[Edit] = &[
    ("fn night_scene(", "", "fn near_night("),
    (" if s.part<.5{\n", "", ""),
    ("(ambient+warm*.25);\n }\n", "\n}\n", "(ambient+warm*.25);"),
];
const NIGHT_LANDSCAPE: &[Edit] = &[
    ("fn landscape(", "", "fn near_night_landscape("),
    FLIP,
    (" let base=s.part<.5;\n", "\n}\n", " return tonemap(fog(near_night(s,p,n,footprint),s.p));"),
];
const MAIN: &str = "
@fragment fn near_fs(s:Surface)->@location(0) vec4f{return near_landscape(s);}
@fragment fn near_night_fs(s:Surface)->@location(0) vec4f{return near_night_landscape(s);}
";

fn function<'a>(scene: &'a str, name: &str) -> Result<&'a str, String> {
    let head = format!("\nfn {name}(");
    if scene.matches(&head).count() != 1 {
        return Err(format!("{name}() is not unique"));
    }
    let start = scene.find(&head).unwrap() + 1;
    let end = scene[start..].find("\n}\n").ok_or("open function")?;
    Ok(&scene[start..start + end + 3])
}
fn derive(scene: &str, name: &str, edits: &[Edit]) -> Result<String, String> {
    let mut text = function(scene, name)?.to_owned();
    for (from, to, with) in edits {
        if text.matches(from).count() != 1 {
            return Err(format!("{name}(): {from:?} is not unique"));
        }
        let a = text.find(from).unwrap();
        let after = a + from.len();
        let b = if to.is_empty() {
            after
        } else {
            after + text[after..].find(to).ok_or_else(|| format!("{name}(): {to:?} is missing"))?
        };
        text.replace_range(a..b, with);
    }
    Ok(text)
}
pub(super) fn source(scene: &str) -> Result<String, String> {
    for fixed in [LAND_VS, FLAT, NIGHT] {
        if scene.matches(fixed).count() != 1 {
            return Err(format!("contract changed: {fixed:?}"));
        }
    }
    let day = derive(scene, "landscape", LANDSCAPE)?;
    let radiance = derive(scene, "ground_radiance", RADIANCE)?;
    let hills = derive(scene, "hills_lit", HILLS)?;
    let night = derive(scene, "night_scene", NIGHT_GROUND)?;
    let dark = derive(scene, "landscape", NIGHT_LANDSCAPE)?;
    // Position and normal keep their runtime test, exactly as land_fs reads them.
    for (text, count) in [(&day, 2), (&dark, 2), (&radiance, 0), (&hills, 0), (&night, 0)] {
        if text.matches("s.part").count() != count || text.contains("part==0") || text.contains("(part)") {
            return Err("a material test was left over".into());
        }
    }
    if day.contains("at_night(") || hills.contains("at_night(") || day.contains("base") {
        return Err("a removed value is still read".into());
    }
    Ok([scene, "\n", radiance.as_str(), hills.as_str(), day.as_str(), night.as_str(), dark.as_str(), MAIN].concat())
}

#[test]
fn near_entries_are_additive_and_valid() {
    let scene = super::scene_source();
    let text = source(&scene).unwrap();
    assert!(text.starts_with(&*scene));
    let module = naga::front::wgsl::parse_str(&text).unwrap();
    naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
        .validate(&module)
        .unwrap();
    for e in ENTRIES {
        assert_eq!(module.entry_points.iter().filter(|p| p.name == e).count(), 1);
    }
}
#[test]
fn near_source_falls_back_when_the_contract_changes() {
    let scene = super::scene_source();
    for (old, new) in [
        ("payload,v.p,0.,vec2f(0.));", "payload,v.p,v.part,vec2f(0.));"),
        (FLAT, "@location(4) part:f32"),
        (" let base=s.part<.5;\n", " let base=s.part<.6;\n"),
        (" if architectural_surface(part) {\n", " if part==3. {\n"),
    ] {
        assert_eq!(scene.matches(old).count(), 1, "{old}");
        assert!(source(&scene.replacen(old, new, 1)).is_err(), "{old}");
    }
}
#[test]
fn near_is_off_by_default_and_only_at_four_samples() {
    assert!(applies(4, true) && !applies(1, true) && !applies(4, false));
}
#[test]
fn near_night_entry_matches_the_uniform_test() {
    for time in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        let look = time.look();
        // sunset() reads PERIOD_PURPLE_SKY.
        let line = super::SCENE.lines().find(|l| l.starts_with("const PERIOD_PURPLE_SKY")).unwrap();
        let bit: u32 = line.split('=').nth(1).unwrap().trim_end_matches(|c: char| !c.is_ascii_digit())
            .trim().parse().unwrap();
        assert_eq!(index(time) == 1, look.intensity == 0. && look.bits() & bit == 0);
    }
}
#[test]
fn near_pages_of_the_real_survey_are_ground() {
    let bake = TimeOfDay::Day.bake();
    let mut seen = 0;
    for id in (0..super::world::SIDE * super::world::SIDE).step_by(97) {
        let m = super::world::detailed_map(id, bake, None);
        assert!(ground(&m), "tile {id}");
        seen += usize::from(m.cut > 0);
    }
    assert!(seen > 0);
}
#[test]
fn near_page_check_covers_every_drawn_vertex() {
    let v = |part| super::Vertex { p: [0.; 3], n: [0., 1., 0.], paint: [0.; 4], part };
    let mut m = Mesh::default();
    m.vertices = vec![v(0.), v(0.), v(0.), v(3.5)];
    m.indices = vec![0, 1, 2, 3, 3, 3];
    m.cut = 3;
    assert!(ground(&m));
    m.cut = 6;
    assert!(!ground(&m));
    m.indices[3..].fill(9);
    assert!(!ground(&m));
    m.cut = 7;
    assert!(!ground(&m));
}
