//! An E1 upload is a private transaction. Raw Dev still uses the unmodified
//! city_bounds::prepare. Nothing is published on shader, geometry or LUT failure.
use super::super::Mesh;
use super::{can_enable, mode, prepare, reserve, Mode, Prepared, OFF_LINE, ON_LINE};
use std::borrow::Cow;

#[derive(Default, Copy, Clone, Debug)]
struct Study {
    solar: bool,
    fine: bool,
    material: bool,
    plain_cap: Option<bool>,
}

impl Study {
    fn parse(value: &str) -> Option<Self> {
        let mut s = Self::default();
        for item in value.split(',') {
            match item {
                "1" | "sun" if !s.solar => s.solar = true,
                "sun16" if !s.solar => {
                    s.solar = true;
                    s.fine = true;
                }
                "material" if !s.material => s.material = true,
                "roof" | "roof_plain" if s.plain_cap.is_none() => {
                    s.plain_cap = Some(item == "roof_plain")
                }
                _ => return None,
            }
        }
        Some(s)
    }
}

// Coarse and fine variants share edge clamps. The one new fine-page read
// is strictly before the tree and paving trailers on the private upload.
// 767.99994 is the largest f32 below 768. Only round an in-world coordinate
// down from 768, never a ray starting outside the 49,152 m square.
const RAW_GATE:&str="let cell=vec2u((p.xz+24576.)/64.);\n let packed=u32(blocks[cell.x+768u*cell.y].w);\n if p.y>=f32(packed)-8. {return 1.;}";
const COARSE_GATE: &str = "let cell=min(vec2u((p.xz+24576.)/64.),vec2u(767u));
   let packed=u32(blocks[cell.x+768u*cell.y].w);
   if p.y>=f32(packed)-8. {return 1.;}";
const FINE_GATE: &str = "let sub=min(vec2u((p.xz+24576.)/16.),vec2u(3071u));
   let cell=sub>>vec2u(2u);
   let page=u32(blocks[cell.x+768u*cell.y].w);
   var ceiling=0.;
   if page!=0u {ceiling=blocks[page+(sub.y&3u)][sub.x&3u];}
   if p.y>=ceiling-8. {return 1.;}";

// An unknown live direction may still use the original city query, but
// never an upper bound built for another sun. Over 1150 m this tolerance
// costs <1.2 cm per axis, included in the metre of sweep padding.
fn solar_gate(city: &Mesh, fine: bool) -> Option<String> {
    let mut allowed = Vec::new();
    for [x, y, z] in city.e1_directions().into_iter().flatten() {
        if ![x, y, z].into_iter().all(f32::is_finite) {
            return None;
        }
        allowed.push(format!(
            "all(abs(g.sun.xyz-vec3f({x:.9},{y:.9},{z:.9}))<=vec3f(.00001))"
        ));
    }
    if allowed.is_empty() {
        return None;
    }
    Some(format!(
        "if {} {{\n   {}\n }}",
        allowed.join(" || "),
        if fine { FINE_GATE } else { COARSE_GATE }
    ))
}
const SUN: &[(&str, &str, usize)] = &[
    (
        "let tile=vec2u((p.xz+24576.)/64.);",
        "let tile=min(vec2u((p.xz+24576.)/64.),vec2u(767u));",
        2,
    ),
    (
        "let uv=(p.xz+24576.)/64.;\n var cell=vec2i(floor(uv));",
        "let raw_uv=(p.xz+24576.)/64.;\n let uv=select(raw_uv,min(raw_uv,vec2f(767.99994)),abs(p.xz)<vec2f(24576.));\n var cell=vec2i(floor(uv));",
        1,
    ),
];
const MATERIAL: &[(&str, &str, usize)] = &[
    (
        "if hit.color.w>=1. && hit.color.w<=5. {",
        "if hit.color.w>=1. && (hit.color.w<=5. || hit.color.w==5.25) {",
        1,
    ),
    (
        "hit.color.w==3.);",
        "(hit.color.w==3. || hit.color.w==3.25));",
        1,
    ),
];
// -6 is exclusive to new cap boxes. Keep all original screens on their
// near-field branch. Even the thin cap side uses the roof mix and local haze.
const CAP: &[(&str, &str, usize)] = &[(
    "if hit.color.w<0. {return wall;}\n var result=wall;\n if abs(hit.face.y)<.5 {",
    "if hit.color.w<0. && hit.color.w!= -6. {return wall;}\n var result=wall;\n if abs(hit.face.y)<.5 && hit.color.w!= -6. {",
    1,
)];

fn rewrite_scene(source: &str, s: Study, gate: &str, undo: bool) -> Option<String> {
    let mut text = source.to_owned();
    if s.solar {
        let (from, to) = if undo {
            (gate, RAW_GATE)
        } else {
            (RAW_GATE, gate)
        };
        if text.matches(from).count() != 1 || text.contains(to) {
            return None;
        }
        text = text.replacen(from, to, 1);
    }
    for (enabled, rules) in [
        (s.solar, SUN),
        (s.material, MATERIAL),
        (s.plain_cap.is_some(), CAP),
    ] {
        if !enabled {
            continue;
        }
        for &(a, b, n) in rules {
            let (from, to) = if undo { (b, a) } else { (a, b) };
            if text.matches(from).count() != n || text.contains(to) {
                return None;
            }
            text = text.replace(from, to);
        }
    }
    Some(text)
}

// Both branches of the gate must pass. The complete raw reader is admitted
// by the existing city_bounds revision check. Undoing just the audited WGSL
// replacements on the candidate must reproduce that exact reader byte for byte.
fn checked_scene(city: &Mesh, raw: &str, study: Study) -> Option<String> {
    if !can_enable(raw)
        || raw.matches(OFF_LINE).count() != 1
        || raw.contains(ON_LINE)
        || (study.solar && !raw.contains("let limit=1150.;\n let blocker=city_query(p+vec3f(0.,.12,0.),g.sun.xyz,limit,true);"))
    {
        return None;
    }
    let gate = if study.solar {
        solar_gate(city, study.fine)?
    } else {
        String::new()
    };
    let proposed = rewrite_scene(raw, study, &gate, false)?;
    (rewrite_scene(&proposed, study, &gate, true)?.as_str() == raw).then_some(proposed)
}

type Upload = (Prepared, Cow<'static, str>);
fn candidate(
    city: &Mesh,
    base: (usize, usize),
    raw: &str,
    study: Study,
    requested: Mode,
) -> Option<Upload> {
    if sky_world::plan::studio_attached() {
        return None;
    }
    let mut scene = checked_scene(city, raw, study)?;
    let mut records = city.e1_grid(
        base,
        study.solar,
        study.fine,
        study.material,
        study.plain_cap,
    )?;
    let active = requested != Mode::Off;
    if active {
        // Reserve only on this candidate's new grid, including its own caps.
        // A failed reserve discards even a partially built, cleared table.
        if let Err(why) = reserve(&mut records, requested) {
            eprintln!("SKY261_E LUT rejected: {why}");
            return None;
        }
        scene = scene.replacen(OFF_LINE, ON_LINE, 1);
    }
    if sky_world::plan::studio_attached() {
        return None;
    }
    Some((
        Prepared {
            records,
            #[cfg(test)]
            active,
        },
        scene.into(),
    ))
}

pub(crate) fn prepare_e1(city: &Mesh, base: (usize, usize), raw: Cow<'static, str>) -> Upload {
    if let Some(mut study) = std::env::var("SKY261_E")
        .ok()
        .and_then(|v| Study::parse(&v))
    {
        study.solar &= city.e1_has_sun();
        study.fine &= study.solar;
        if !study.solar && !study.material && study.plain_cap.is_none() {
            return prepare(city.reflection_grid(), raw);
        }
        if let Some(pair) = candidate(city, base, &raw, study, mode()) {
            #[cfg(all(test, target_os = "macos"))]
            eprintln!("SKY261_E R3 committed {study:?}");
            return pair;
        }
        eprintln!("SKY261_E R3 unsupported upload, restoring Dev grid and source");
    }
    prepare(city.reflection_grid(), raw)
}

// Optional full-city CPU test for the integrated Dev test binary. No window,
// device, render pass or process environment mutation. With SKY261_E set this
// also runs the production flag parser on the altered active shader.
#[cfg(all(test, target_os = "macos"))]
#[test]
fn e1_real_city_rejects_foreign_reader() {
    use crate::{period::TimeOfDay, world};
    let mut city = world::map_settlements(true, TimeOfDay::Dusk.bake(), Some(127));
    let base = city.e1_base_range();
    world::kovik::districts(&mut city, drop);
    let start = city.reflection_grid();
    let study = Study::parse("sun16,material,roof").unwrap();
    let raw = super::super::scene_source();
    let (adapted, source) = candidate(&city, base, &raw, study, Mode::On)
        .expect("Dev source and the packaged city must trigger the E1 study");
    assert!(adapted.active && source.contains(ON_LINE));
    assert!(source.contains(FINE_GATE));
    assert!(source.contains("hit.color.w!= -6.") && source.contains("hit.color.w==3.25"));
    assert!(adapted.records().len() > start.len());
    for edited in [
        raw.replace("hit.color.w==3.);", "hit.color.w == 3.);"),
        raw.replace("let limit=1150.;", "let limit=1180.;"),
        format!(
            "{raw}\nfn extra_read()->vec2f{{let i=arrayLength(&blocks)-1u;return blocks[i].xy;}}"
        ),
    ] {
        assert!(candidate(&city, base, &edited, study, Mode::On).is_none());
        let (saved, source) = prepare_e1(&city, base, Cow::Owned(edited.clone()));
        assert!(!saved.active && source == edited && saved.records() == start.as_slice());
    }
    assert!(city.reflection_grid() == start);
}
