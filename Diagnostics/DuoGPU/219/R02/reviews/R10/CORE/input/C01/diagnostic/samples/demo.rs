//! C01 R5 · stand-in for the dry222a build, for `compare222.py --self-test`.
//!
//! Drives the collector that dry222a locked (R4dyn `dyn219_evidence.rs`,
//! referenced in place, never formatted or copied) the way C03's R4dynB glue
//! does: pages of a fixed size, one vertex paint table per page plus
//! `city/paint`, every face a shadow caster, two ray-tracing classes with a
//! surface table each, the reflection `shell_grid`, and the same full-detail
//! expectation for every channel. The city is a toy. Not device data.
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R4dyn/C01/dyn219_evidence.rs"]
mod evidence;
use evidence::{Channel, Collector, Obs, Region, Shot};

/// x position, material class, colour.
type Tower = (f32, u8, u8);
const VIEWS: [&str; 6] = [
    "old_front",
    "old_back",
    "move_front",
    "move_back",
    "rebuild_front",
    "rebuild_back",
];
const PAGE: usize = 2;

fn quad(x: f32) -> [[f32; 3]; 4] {
    [[x, 0., 0.], [x + 1., 0., 0.], [x + 1., 1., 0.], [x, 1., 0.]]
}
/// One face of every tower: face 0 is the coarse tier, face 1 the fine tier.
fn tier(towers: &[Tower], face: usize) -> Vec<[f32; 3]> {
    let pick = [[0, 1, 2], [0, 2, 3]][face];
    towers
        .iter()
        .flat_map(|t| pick.map(|i| quad(t.0)[i]))
        .collect()
}
fn surfaces(towers: &[Tower]) -> Vec<u8> {
    towers.iter().flat_map(|t| [t.2, t.2, t.2, t.1]).collect()
}

fn main() {
    let case = std::env::args().nth(1).expect("case");
    let edit = match case.as_str() {
        "base" | "remove" | "move" | "rebuild" | "paint" | "undo" | "redo" | "reject" => {
            case.as_str()
        }
        c if c.starts_with("paint-") => "paint",
        "redo-differs" => "redo",
        "undo-residue" => "undo",
        _ => "remove",
    };
    // (30, 4) sits in the near box, (90, 4) in the far box: neighbours that must not change.
    let original: Vec<Tower> = vec![
        (5., 9, 40),
        (10., 7, 90),
        (31.5, 4, 60),
        (50., 7, 90),
        (70., 3, 20),
        (91.5, 4, 60),
    ];
    let mut towers = original.clone();
    match edit {
        "remove" => drop(towers.remove(1)),
        "move" | "redo" => towers[1].0 = 29.,
        "rebuild" => {
            let k06 = towers.remove(1);
            towers.push((89., k06.1, k06.2));
        }
        "paint" => towers
            .iter_mut()
            .filter(|t| t.1 == 7)
            .for_each(|t| t.2 = 200),
        _ => {}
    }
    match case.as_str() {
        "leak" => drop(towers.pop()),
        "near-corrupt" => towers[1].0 = 31.25,
        "redo-differs" => towers[1].0 = 29.25,
        "undo-residue" => towers[1].0 = 10.25,
        _ => {}
    }
    let boxed = |name, x: f32| Region {
        name,
        lo: [x - 1., -1., -1.],
        hi: [x + 3., 2., 1.],
    };
    let regions = [boxed("old", 10.), boxed("near", 29.), boxed("far", 89.)];
    let mut c = Collector::new(edit, 222, &regions).unwrap();
    c.claimed("publisher parts", &[4; 7]);
    if case != "claimed-only" {
        // Vertex buffers. Half-done repaints leave some pages on the old colours.
        for (n, page) in towers.chunks(PAGE).enumerate() {
            let old_page = original.chunks(PAGE).nth(n).unwrap_or(page);
            let k06_page = page.iter().any(|t| t.0 == 10.);
            let stale = match case.as_str() {
                "paint-stale-vertex" => true,
                "paint-other-page-only" => k06_page,
                _ => false,
            };
            let shown = if stale { old_page } else { page };
            let pos: Vec<[f32; 3]> = shown.iter().flat_map(|t| quad(t.0)).collect();
            let idx: Vec<u32> = (0..shown.len() as u32)
                .flat_map(|i| [0, 1, 2, 0, 2, 3].map(|k| i * 4 + k))
                .collect();
            let class: Vec<u8> = shown.iter().flat_map(|t| [t.1, t.1]).collect();
            let paint: Vec<u8> = shown
                .iter()
                .flat_map(|t| [t.2, t.2, t.2, t.1].repeat(4))
                .collect();
            let name = format!("district/{n}");
            c.triangles(Channel::Main, &name, &pos, &idx, Some(&class));
            if case != "no-mirror" {
                c.triangles(Channel::Mirror, &name, &pos, &idx, None);
            }
            c.triangles(Channel::Shadow, &name, &pos, &idx, None);
            c.table(Channel::Material, &format!("{name}/paint"), &paint, 4);
        }
        // The clustered city page carries its own paint table; it always follows the edit.
        c.table(Channel::Material, "city/paint", &surfaces(&towers), 4);
        // Ray-tracing input: two classes, one surface row per face.
        let coarse = match case.as_str() {
            "blas-stale" | "paint-stale-surfaces" | "paint-other-class-only" => &original,
            _ => &towers,
        };
        let fine = match case.as_str() {
            "blas-stale" | "blas-residue" | "paint-stale-surfaces" => &original,
            _ => &towers,
        };
        c.soup(Channel::Blas, "class/0", &tier(coarse, 0), None);
        let rows0 = if case == "remove-stale-surfaces" {
            &original
        } else {
            coarse
        };
        c.table(Channel::Material, "surfaces/0", &surfaces(rows0), 4);
        c.soup(Channel::Blas, "class/1", &tier(fine, 1), None);
        let rows1 = if case == "remove-stale-surfaces" {
            &original
        } else {
            fine
        };
        c.table(Channel::Material, "surfaces/1", &surfaces(rows1), 4);
        // Reflection blocks derived from the building shells.
        let shells = if case == "remove-stale-shell" {
            &original
        } else {
            &towers
        };
        let grid: Vec<u8> = shells.iter().flat_map(|t| t.0.to_le_bytes()).collect();
        c.table(Channel::Mirror, "shell_grid", &grid, 4);
        c.table(Channel::Light, "city/lights", &[7; 48], 16);
        c.unavailable(
            Channel::Blas,
            "structure/contents",
            "acceleration structure is not read back",
        );
    }
    // C03's glue passes the full-detail expectation to every channel.
    let lost = if case == "wrong-count" { -3 } else { -2 };
    if case != "no-expect" {
        for ch in [
            Channel::Main,
            Channel::Mirror,
            Channel::Shadow,
            Channel::Blas,
        ] {
            match edit {
                "remove" => c.expect(ch, "old", lost),
                "move" | "redo" => {
                    c.expect(ch, "old", lost);
                    c.expect(ch, "near", 2);
                }
                "rebuild" => {
                    c.expect(ch, "old", lost);
                    c.expect(ch, "far", 2);
                }
                _ => {}
            }
        }
    }
    let towards: [&[[f32; 4]]; 3] = [
        &[[-1., 0., 0., 20.]],
        &[[1., 0., 0., -25.], [-1., 0., 0., 35.]],
        &[[1., 0., 0., -85.]],
    ];
    let away: &[[f32; 4]] = &[[1., 0., 0., -500.]];
    let faces = (towers.len() * 2) as u64;
    for (n, view) in VIEWS.iter().enumerate() {
        if case == "claimed-only" || (case == "missing-shot" && n == 5) {
            continue;
        }
        let cars = if case == "lights-unknown" {
            Obs::Unknown
        } else {
            Obs::No
        };
        let states = [
            ("shadow/district", Obs::No),
            ("shadow/district_drawn", Obs::No),
            ("shadow/rt", Obs::Yes(faces)),
            ("mirror/planar", Obs::No),
            ("rt", Obs::Yes(faces)),
            ("light/sun", Obs::Yes(0)),
            ("light/beacons", Obs::Yes(3)),
            ("light/cars", cars),
        ];
        let drift = if case == "pose-drift" && n == 2 {
            0.001
        } else {
            0.
        };
        let planes = match case.as_str() {
            "no-frustum" => &[][..],
            "paint-camera-away" | "base-camera-away" => away,
            _ => towards[n / 2],
        };
        c.shot(&Shot {
            image: n as u32 + 1,
            view,
            serial: 100 + n as u64,
            uniforms: &[n as f32],
            crc32: Some(0x2000 + n as u32),
            pose: &[n as f32 + drift, 0.5, 43.],
            planes,
            origin: [0.; 3],
            states: &states,
        });
    }
    eprintln!("Duo219 load phase scene_build_start");
    for line in c.lines() {
        eprintln!("{line}");
    }
}
