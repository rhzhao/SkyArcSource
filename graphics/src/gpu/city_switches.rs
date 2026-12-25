//! SKY259 A10 design3: one strict place that reads the A10, A10B and A05
//! switches and hands every candidate only its own text and data.
//!
//! Values are exact. "0", "off", an empty value, a misspelt value or key stops
//! the renderer, because each of them used to switch the candidate on or was
//! ignored in silence. Fault modes exist in test builds only.
//!
//! | key                               | values                                        |
//! |-----------------------------------|-----------------------------------------------|
//! | SKY259_A10                        | 1, open; test builds: wrong                   |
//! | SKY259_A10B                       | 1, top, base, empty; test builds: wrong, wrong-base, miss |
//! | SKY259_A05                        | 1 (both arms, not together with the next two) |
//! | SKY259_A05_TERRAIN, _BUILDINGS    | 1                                             |
//! | SKY259_A05_DATA                   | test builds, with an arm: open, low, miss     |
//!
//! Text order is A05, A10, A10B. The lake copies are therefore made from the
//! original `city_query`, and each switch leaves the others' functions and data
//! bit-identical. With only the A05 terrain arm, lakes still call the shared
//! `city_ray` and so use A10 and A10B when those are on.
use super::{a05, a10, a10b};
use std::{borrow::Cow, sync::OnceLock};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct Switches {
    pub(super) boxes: Option<a10::Mode>,
    pub(super) walk: Option<a10b::Mode>,
    pub(super) lake: a05::Arms,
}
const OFF: Switches = Switches { boxes: None, walk: None, lake: a05::Arms { terrain: false, buildings: false } };

impl Switches {
    /// Read once per process. Shader modules, grid and height map are built from
    /// separate calls and can never see different settings.
    pub(super) fn from_env() -> Self {
        static READ: OnceLock<Switches> = OnceLock::new();
        *READ.get_or_init(Self::read)
    }
    fn read() -> Self {
        if !cfg!(target_os = "macos") {
            return OFF;
        }
        let vars = std::env::vars_os().filter_map(|(key, value)| {
            let key = key.into_string().ok()?;
            // A value that is not UTF-8 matches nothing below and is refused.
            Some((key, value.into_string().unwrap_or_else(|_| "?".into())))
        });
        Self::parse(vars, cfg!(test)).unwrap_or_else(|why| panic!("SKY259 switches: {why}"))
    }
    fn parse(vars: impl Iterator<Item = (String, String)>, faults: bool) -> Result<Self, String> {
        let mut out = OFF;
        let (mut both, mut arm, mut data) = (false, false, false);
        for (key, value) in vars {
            if !key.starts_with("SKY259_A10") && !key.starts_with("SKY259_A05") {
                continue;
            }
            match (key.as_str(), value.as_str()) {
                ("SKY259_A10", "1") => out.boxes = Some(a10::Mode::On),
                ("SKY259_A10", "open") => out.boxes = Some(a10::Mode::Open),
                ("SKY259_A10", "wrong") if faults => out.boxes = Some(a10::Mode::Wrong),
                ("SKY259_A10B", "1") => out.walk = Some(a10b::Mode::Both),
                ("SKY259_A10B", "top") => out.walk = Some(a10b::Mode::Top),
                ("SKY259_A10B", "base") => out.walk = Some(a10b::Mode::Base),
                ("SKY259_A10B", "empty") => out.walk = Some(a10b::Mode::Empty),
                ("SKY259_A10B", "wrong") if faults => out.walk = Some(a10b::Mode::Wrong),
                ("SKY259_A10B", "wrong-base") if faults => out.walk = Some(a10b::Mode::WrongBase),
                ("SKY259_A10B", "miss") if faults => out.walk = Some(a10b::Mode::Miss),
                ("SKY259_A05", "1") => both = true,
                ("SKY259_A05_TERRAIN", "1") => (out.lake.terrain, arm) = (true, true),
                ("SKY259_A05_BUILDINGS", "1") => (out.lake.buildings, arm) = (true, true),
                // a05.rs reads this one itself, in test builds only.
                ("SKY259_A05_DATA", "open" | "low" | "miss") if faults => data = true,
                _ => return Err(format!("{key}={value} is not accepted here. Unset the key to switch it off")),
            }
        }
        if both && arm {
            return Err("SKY259_A05 already selects both arms, drop _TERRAIN and _BUILDINGS".into());
        }
        if both {
            out.lake = a05::Arms { terrain: true, buildings: true };
        }
        if data && !out.lake.any() {
            return Err("SKY259_A05_DATA has no effect without an A05 arm".into());
        }
        Ok(out)
    }
    /// Complete scene in and out, before `pages::source`. With everything off the
    /// text is returned as it came.
    pub(super) fn text(self, scene: Cow<'static, str>) -> Cow<'static, str> {
        // Text swapped in from a file (S259_WGSL) brings no table with it. These
        // shaders would then run without any effect and look like "no gain".
        for (mark, name) in [("fn city_lid(", "A10B"), ("fn lake_ceiling(", "A05")] {
            assert!(!scene.contains(mark), "SKY259: the scene text already holds {name}. Use its switch, a text alone has no data");
        }
        let mut out = scene;
        if self.lake.any() {
            out = self.lake.source(&out).into();
        }
        if let Some(mode) = self.boxes {
            out = a10::source(&out, mode).into();
        }
        if self.walk.is_some() {
            out = a10b::source(&out).into();
        }
        out
    }
    /// Takes `Mesh::reflection_grid`. Only A10B changes values. `scene` returns the
    /// text with these switches applied (before C05, A07G and the pages). It is not
    /// called when everything is off, except in test builds.
    pub(super) fn grid(self, mut data: Vec<[f32; 4]>, scene: impl FnOnce() -> Cow<'static, str>) -> CityGrid {
        if self.boxes.is_some() || self.walk.is_some() {
            let cut = data.len().checked_sub(a10b::TAIL).expect("SKY259: city grid layout");
            let (city, tail) = data.split_at_mut(cut);
            a10b::validate(city);
            if let Some(mode) = self.walk {
                a10b::bounds(city, tail, mode);
            }
        }
        // Test builds also log the original, so that each run names its arm.
        if self != OFF || cfg!(test) {
            let text = scene();
            assert_eq!(text.contains("fn city_lid("), self.walk.is_some(), "SKY259: A10B text and table disagree");
            assert_eq!(text.contains("fn lake_ceiling("), self.lake.any(), "SKY259: A05 text and data disagree");
            eprintln!("SKY259 city {self:?} text={:016x} grid={:016x}", hash(text.as_bytes()), hash(bytemuck::cast_slice(&data)));
        }
        CityGrid(data)
    }
}
/// FNV-1a. Tells arms apart in a log, nothing more.
fn hash(bytes: &[u8]) -> u64 {
    bytes.iter().fold(0xcbf2_9ce4_8422_2325, |h, &b| (h ^ u64::from(b)).wrapping_mul(0x100_0000_01b3))
}

pub(super) struct CityGrid(Vec<[f32; 4]>);
impl CityGrid {
    /// The whole storage buffer, for the GPU only.
    pub(super) fn upload(&self) -> &[[f32; 4]] {
        &self.0
    }
    /// All that A05 may read: one header per 64 m cell. No boxes and no tail.
    pub(super) fn headers(&self) -> &[[f32; 4]] {
        &self.0[..a10b::SIDE * a10b::SIDE]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const CELLS: usize = a10b::SIDE * a10b::SIDE;
    const POSTS: usize = 3073 * 3073;

    fn parse(vars: &[(&str, &str)], faults: bool) -> Result<Switches, String> {
        Switches::parse(vars.iter().map(|&(k, v)| (k.to_string(), v.to_string())), faults)
    }
    fn lakes() -> [a05::Arms; 4] {
        [(false, false), (true, false), (false, true), (true, true)]
            .map(|(terrain, buildings)| a05::Arms { terrain, buildings })
    }

    #[test]
    fn city_switches_accept_only_exact_values() {
        assert_eq!(parse(&[("PATH", "x"), ("SKY259_A02", "1"), ("S259_IDS", "7")], false), Ok(OFF));
        assert_eq!(parse(&[("SKY259_A10", "1")], false).unwrap(), Switches { boxes: Some(a10::Mode::On), ..OFF });
        assert_eq!(parse(&[("SKY259_A10B", "1")], false).unwrap(), Switches { walk: Some(a10b::Mode::Both), ..OFF });
        assert_eq!(parse(&[("SKY259_A05", "1")], false).unwrap().lake, lakes()[3]);
        assert_eq!(parse(&[("SKY259_A05_TERRAIN", "1")], false).unwrap().lake, lakes()[1]);
        assert_eq!(parse(&[("SKY259_A05_BUILDINGS", "1")], false).unwrap().lake, lakes()[2]);
        // The null controls are harmless and stay available everywhere.
        for (key, value) in [("SKY259_A10", "open"), ("SKY259_A10B", "empty"), ("SKY259_A10B", "top"), ("SKY259_A10B", "base")] {
            assert!(parse(&[(key, value)], false).is_ok());
        }
        for key in ["SKY259_A10", "SKY259_A10B", "SKY259_A05", "SKY259_A05_TERRAIN", "SKY259_A05_BUILDINGS"] {
            for value in ["", "0", "off", "false", "true", "ON", " 1", "1 ", "2", "?", "wrnog"] {
                assert!(parse(&[(key, value)], true).is_err(), "{key}={value:?}");
            }
        }
        for key in ["SKY259_A10b", "SKY259_A10_B", "SKY259_A10BB", "SKY259_A05_TERAIN", "SKY259_A05B"] {
            assert!(parse(&[(key, "1")], true).is_err(), "{key}");
        }
        assert!(parse(&[("SKY259_A05", "1"), ("SKY259_A05_TERRAIN", "1")], true).is_err());
    }

    #[test]
    fn city_switches_keep_faults_out_of_the_app() {
        for (key, value) in [("SKY259_A10", "wrong"), ("SKY259_A10B", "wrong"), ("SKY259_A10B", "wrong-base"), ("SKY259_A10B", "miss")] {
            assert!(parse(&[(key, value)], true).is_ok());
            assert!(parse(&[(key, value)], false).is_err(), "{key}={value}");
        }
        for value in ["open", "low", "miss"] {
            let vars = [("SKY259_A05", "1"), ("SKY259_A05_DATA", value)];
            assert!(parse(&vars, true).is_ok() && parse(&vars, false).is_err());
            assert!(parse(&vars[1..], true).is_err(), "data control without an arm");
        }
    }

    // From one function head to its closing brace.
    fn body(text: &str, name: &str) -> Option<String> {
        let head = format!("\nfn {name}(");
        assert!(text.matches(&head).count() <= 1, "{name}");
        text.find(&head).map(|a| text[a..a + text[a..].find("\n}").unwrap()].to_owned())
    }

    #[test]
    fn city_switches_keep_the_texts_apart_and_valid() {
        let scene: &'static str = super::super::SCENE;
        assert_eq!(OFF.text(scene.into()), scene);
        for lake in lakes() {
            let alone = Switches { lake, ..OFF }.text(scene.into());
            for (boxes, walk) in [
                (None, None),
                (Some(a10::Mode::On), None),
                (None, Some(a10b::Mode::Both)),
                (Some(a10::Mode::On), Some(a10b::Mode::Both)),
                (Some(a10::Mode::Open), Some(a10b::Mode::Empty)),
                (Some(a10::Mode::Wrong), None),
            ] {
                let text = Switches { boxes, walk, lake }.text(scene.into());
                for name in ["lake_ceiling", "lake_relief", "lake_city", "lake_ray", "lake_radiance"] {
                    assert_eq!(body(&text, name), body(&alone, name), "{name}");
                }
                let same = Switches { boxes, walk, ..OFF }.text(scene.into());
                assert_eq!(body(&text, "city_query"), body(&same, "city_query"));
                for src in [text.to_string(), super::super::pages::source(&text)] {
                    let module = naga::front::wgsl::parse_str(&src).unwrap();
                    naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
                        .validate(&module)
                        .unwrap();
                }
            }
        }
        // A10 and A10B do not depend on their order.
        let on = a10::Mode::On;
        assert_eq!(a10b::source(&a10::source(scene, on)), a10::source(&a10b::source(scene), on));
        // New callers of the walk need a look at the 2000 m limit of A10.
        assert_eq!(scene.matches("city_query(").count(), 3);
        assert_eq!(scene.matches("city_ray(").count(), 5);
    }

    #[test]
    #[should_panic(expected = "already holds A10B")]
    fn city_switches_refuse_a_text_without_its_table() {
        OFF.text(a10b::source(super::super::SCENE).into());
    }
    #[test]
    #[should_panic(expected = "text and table disagree")]
    fn city_switches_refuse_a_table_without_its_text() {
        Switches { walk: Some(a10b::Mode::Both), ..OFF }.grid(city(), || super::super::SCENE.into());
    }

    // Headers, records and a tail with a paving mask, as reflection_grid lays them out.
    fn city() -> Vec<[f32; 4]> {
        let mut data = vec![[0.; 4]; CELLS];
        for (x, z, y, h) in [(0, 0, 10., 5.), (400, 360, 150., 160.), (401, 372, 60., 60.), (767, 767, 45., 45.)] {
            data[z * a10b::SIDE + x] = [data.len() as f32, 1.25, y + h, 3.];
            data.extend([[0., y, 0., 1.], [5., h, 5., 0.], [1.; 4]]);
        }
        data.extend((0..a10b::TAIL).map(|i| [0., 0., i as f32, 9.]));
        data
    }

    // Run without SKY259_A05_DATA: a05.rs applies it to the ceilings below.
    #[test]
    fn city_switches_keep_the_data_apart() {
        assert!(std::env::var_os("SKY259_A05_DATA").is_none());
        let scene: &'static str = super::super::SCENE;
        let bits = |v: &[[f32; 4]]| v.iter().map(|r| r.map(f32::to_bits)).collect::<Vec<_>>();
        let raw = city();
        let (was, tail) = (bits(&raw), raw.len() - a10b::TAIL);
        let posts = vec![25f32; POSTS];
        let walks = [None, Some(a10b::Mode::Empty), Some(a10b::Mode::Both), Some(a10b::Mode::Miss)];
        let mut ceilings: [Option<Vec<u32>>; 4] = [None, None, None, None];
        for walk in walks {
            let mut uploaded: Option<Vec<[u32; 4]>> = None;
            for (i, lake) in lakes().into_iter().enumerate() {
                let switches = Switches { walk, lake, ..OFF };
                let grid = switches.grid(raw.clone(), || switches.text(scene.into()));
                let now = bits(grid.upload());
                assert!(now.len() == was.len() && now[..tail] == was[..tail], "headers or boxes changed");
                assert!(now[tail..].iter().zip(&was[tail..]).all(|(a, b)| a[2..] == b[2..]), "paving changed");
                assert_eq!(now == was, matches!(walk, None | Some(a10b::Mode::Empty)));
                if lake.any() {
                    let heights: Vec<u32> = lake.heights(&posts, grid.headers()).iter().map(|h| h.to_bits()).collect();
                    assert!(*ceilings[i].get_or_insert_with(|| heights.clone()) == heights, "A05 follows A10B");
                }
                assert!(*uploaded.get_or_insert_with(|| now.clone()) == now, "A10B follows A05");
            }
        }
    }
}
