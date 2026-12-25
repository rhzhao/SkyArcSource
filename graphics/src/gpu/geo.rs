//! B01 diag4: how much the shading of the visible buildings can cost at most.
//! Mac test builds only, never a candidate. All draws, vertex stages, depth
//! states, the mirror, the sun map and the ray scene stay as they are. Only the
//! main image gets other fragment code for walls, roofs or both.
//!
//! `SKY259_B01GEO=<arm>` picks a line of geo.arms. `SKY259_B01GEO_RAW=1` leaves
//! out the edge filter, for captures that are compared pixel by pixel.
use super::w;
use std::{borrow::Cow, cell::RefCell};

const BODY: &str = include_str!("geo.wgsl");
const ARMS: &str = include_str!("geo.arms");
/// The last derivative of landscape() is taken here. A return behind it cannot
/// disturb the neighbours in a quad.
const ANCHOR: &str = " let footprint=max(.01,length(fwidth(s.local)));\n let base=s.part<.5;\n";
const TAGGED: &str = "fn tagged(s:Surface,tag:f32)->vec4f{";
pub(super) const PREFIX: &str = "geo_";

#[derive(Clone, Copy, Debug)]
pub(super) struct Arm {
    name: &'static str,
    cond: Option<&'static str>,
    fill: &'static str,
    flat: Option<&'static str>,
}

fn arms() -> impl Iterator<Item = Arm> {
    ARMS.lines().map(|line| {
        // `||` occurs in conditions, the separator has spaces around it.
        let cells: Vec<_> = line.split(" | ").map(str::trim).collect();
        let &[name, cond, fill, flat] = &cells[..] else { panic!("geo.arms: {line}") };
        let some = |s: &'static str| (s != "-").then_some(s);
        Arm { name, cond: some(cond), fill, flat: some(flat) }
    })
}
fn active() -> bool {
    cfg!(all(test, target_os = "macos"))
}
pub(super) fn from_env() -> Option<Arm> {
    if !active() {
        return None;
    }
    let name = std::env::var("SKY259_B01GEO").ok()?;
    let arm = arms().find(|a| a.name == name);
    eprintln!("SKY259_B01GEO {name}: replaced shading, experiment only");
    Some(arm.unwrap_or_else(|| panic!("SKY259_B01GEO: unknown arm {name}")))
}
pub(crate) fn raw() -> bool {
    active() && std::env::var_os("SKY259_B01GEO_RAW").is_some()
}

/// Notes the text that is really compiled, after all other switches.
/// The city pages come second and replace the scene, as they do in the pipelines.
pub(super) fn tap<'a>(slot: &RefCell<String>, text: Cow<'a, str>) -> Cow<'a, str> {
    if active() {
        *slot.borrow_mut() = text.to_string();
    }
    text
}

impl Arm {
    /// A module of its own. The mirror, terrain and near tiles keep theirs.
    pub(super) fn module(self, text: &str) -> String {
        let mut out = self.insert(text, "");
        out += "\n@fragment fn geo_land_fs(s:Surface)->@location(0) vec4f{return landscape(s);}\n";
        if text.contains(TAGGED) {
            out += "@fragment fn geo_page_fs(s:Surface)->@location(0) vec4f{var f=s;f.part=3.5;return tagged(f,s.part);}\n";
        }
        if let Some(body) = self.flat {
            out += &format!("@fragment fn geo_flat_fs(s:Surface)->@location(0) vec4f{{{body}}}\n");
        }
        out
    }
    fn insert(self, text: &str, guard: &str) -> String {
        assert!(!text.contains("fn geo_class("), "B01 geo: applied twice");
        assert_eq!(text.matches(ANCHOR).count(), 1, "B01 geo: landscape() changed");
        let test = self.cond.map_or(String::new(), |cond| {
            format!(
                " let geo_k=geo_class(s.part,s.paint.w,n.y);\n if {guard}({cond}) {{return vec4f({},1.);}}\n",
                self.fill
            )
        });
        text.replacen(ANCHOR, &format!("{ANCHOR}{test}"), 1) + BODY
    }
    /// Fragment entry of the main pipeline that had `plain`.
    pub(super) fn entry(self, vs: &str, plain: &str) -> &'static str {
        match (vs, plain) {
            ("facade_vs", _) if self.flat.is_some() => "geo_flat_fs",
            (_, "page_fs") => "geo_page_fs",
            (_, "land_fs") => "geo_land_fs",
            _ => panic!("B01 geo: unexpected entry {plain}"),
        }
    }
}

/// With one sample the mirror shares the pipeline object of the main image. It
/// must go on with the original. The arm `leak` makes that mistake on purpose.
pub(super) fn mirror<'a>(
    arm: Option<Arm>,
    changed: &'a Option<w::RenderPipeline>,
    original: &'a w::RenderPipeline,
) -> &'a w::RenderPipeline {
    match (arm, changed) {
        (Some(arm), Some(changed)) if arm.name == "leak" => changed,
        _ => original,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        gpu::{pages, scene_source},
        world::{Mesh, Vertex},
    };
    use glam::Vec3;

    fn get(name: &str) -> Arm {
        arms().find(|a| a.name == name).unwrap()
    }
    fn valid(text: &str) {
        let module = naga::front::wgsl::parse_str(text)
            .unwrap_or_else(|e| panic!("{}", e.emit_to_string(text)));
        naga::valid::Validator::new(
            naga::valid::ValidationFlags::all(),
            naga::valid::Capabilities::empty(),
        )
        .validate(&module)
        .unwrap_or_else(|e| panic!("{}", e.emit_to_string(text)));
    }
    #[test]
    fn geo_every_arm_compiles_for_day_and_twilight() {
        let scene = scene_source();
        for text in [scene.to_string(), pages::source(&scene)] {
            for arm in arms() {
                let out = arm.module(&text);
                valid(&out);
                for plain in ["land_fs", "page_fs"] {
                    if plain == "page_fs" && !text.contains(TAGGED) {
                        continue;
                    }
                    for vs in ["facade_vs", "settlement_vs"] {
                        assert!(out.contains(&format!("@fragment fn {}(", arm.entry(vs, plain))));
                    }
                }
            }
        }
    }
    #[test]
    fn geo_adds_one_test_and_nothing_else() {
        let text = pages::source(&scene_source());
        for arm in arms() {
            let out = arm.module(&text);
            let (head, tail) = out.split_once(BODY).unwrap();
            assert!(!tail.contains("landscape(s:Surface)"));
            let start = head.find(ANCHOR).unwrap() + ANCHOR.len();
            let added = head.len() - text.len();
            assert_eq!(added == 0, arm.name == "twin");
            assert_eq!([&head[..start], &head[start + added..]].concat(), text);
        }
        // Behind the anchor landscape() must not take a derivative.
        let rest = text.split_once(ANCHOR).unwrap().1;
        let body = rest.split_once("\n}\n").unwrap().0;
        assert!(["dpdx", "dpdy", "fwidth", "textureSample("].iter().all(|d| !body.contains(d)));
    }
    #[test]
    #[should_panic(expected = "landscape() changed")]
    fn geo_a_moved_anchor_is_refused() {
        get("wall").module(&scene_source().replace(ANCHOR, ""));
    }
    #[test]
    #[should_panic(expected = "applied twice")]
    fn geo_a_second_pass_is_refused() {
        let once = get("wall").module(&scene_source());
        get("roof").module(&once);
    }
    #[test]
    fn geo_only_late_can_lose_the_early_depth_test() {
        for arm in arms() {
            let added = [arm.cond.unwrap_or(""), arm.fill, arm.flat.unwrap_or("")].concat();
            assert_eq!(added.contains("discard"), arm.name == "late");
        }
        assert!(!BODY.contains("discard") && !BODY.contains("frag_depth"));
        // Neither can the original main entries.
        let scene = scene_source();
        let body = scene.split_once("fn landscape(s:Surface)->vec4f{").unwrap().1;
        assert!(!body.split_once("\n}\n").unwrap().0.contains("discard"));
    }

    /// Rust twin of geo_class() for the census only. The images use the shader.
    fn class(part: f32, k: f32, up: f32) -> usize {
        let k = k.round() as i32;
        match part {
            3.5 => match k {
                24..=28 | 31 | 46 | 48 | 50 | 65..=67 => 4,
                47 | 49 | 51..=53 => 5,
                60 => 2,
                _ if up >= 0.58 => 3,
                _ => 1,
            },
            1. | 8. | 9. if up < 0.58 => 1,
            1. => 6,
            8. | 9. => 3,
            _ => 0,
        }
    }
    #[test]
    fn geo_the_census_uses_the_limits_of_the_shader() {
        for line in [
            "if (k>=24.&&k<=28.)||k==31.||k==46.||k==48.||k==50.||(k>=65.&&k<=67.) {return 4u;}",
            "if k==47.||k==49.||(k>=51.&&k<=53.) {return 5u;}",
            "if k==60. {return 2u;}",
            "return select(1u,3u,up>=.58);",
            "return select(3u,6u,part==1.);",
        ] {
            assert_eq!(BODY.matches(line).count(), 1, "{line}");
        }
        assert_eq!([(3.5, 60., 0.), (3.5, 0., 1.), (3.5, 54., 0.), (3.5, 26., 1.), (1., 0., 1.), (7., 0., 1.)]
            .map(|(p, k, up)| class(p, k, up)), [2, 3, 1, 4, 6, 0]);
    }
    /// Triangles and square metres per class in the scenery of one page.
    fn census(m: &Mesh) -> [(u64, f64); 7] {
        let mut out = [(0, 0.); 7];
        for tile in &m.scenery {
            for t in m.indices[tile.far.start as usize..tile.far.end as usize].chunks_exact(3) {
                let v: [&Vertex; 3] = [0, 1, 2].map(|i| &m.vertices[t[i] as usize]);
                let [a, b, c] = v.map(|v| Vec3::from(v.p));
                let cross = (b - a).cross(c - a);
                let k = v[0].paint[3];
                // The marker normal and the window walls turn towards the eye.
                let up = if v[0].n == [0.6, -0.8, 0.] {
                    cross.normalize_or_zero().y.abs()
                } else if v[0].part == 3.5 && (53.9..60.1).contains(&k) {
                    v[0].n[1].abs()
                } else {
                    Vec3::from(v[0].n).normalize_or_zero().y
                };
                let slot = &mut out[class(v[0].part, k, up)];
                slot.0 += 1;
                slot.1 += f64::from(cross.length()) * 0.5;
            }
        }
        out
    }
    #[cfg(not(feature = "survey143"))]
    #[test]
    #[ignore = "loads the whole city and prints its classes"]
    fn geo_census() {
        let bake = crate::gpu::TimeOfDay::Dusk.bake();
        let mut city = crate::world::map_settlements(true, bake, Some(127));
        let mut rows = vec![];
        crate::world::kovik::districts(&mut city, |page| rows.push(census(&page)));
        rows.insert(0, census(&city));
        println!("page,class,triangles,m2");
        for (page, row) in rows.iter().enumerate() {
            for (class, (n, area)) in row.iter().enumerate().filter(|(_, r)| r.0 > 0) {
                println!("{page},{class},{n},{area:.0}");
            }
        }
        assert!(rows.iter().skip(1).all(|r| r[0].0 == 0 && r[6].0 == 0), "pages 1.. hold part 3.5 only");
    }
}
