//! C01 R4 · stand-in for the dry222a build, for `compare222.py --self-test`.
//!
//! It drives the collector that dry222a locked (R4dyn `dyn219_evidence.rs`,
//! referenced in place, not copied) the way C03's R4dynB glue does: pages of
//! a fixed size, a per-page vertex paint table, a ray-tracing input that
//! keeps only part of each building, and the same expectation for every
//! channel. The city is a toy. These logs are not device data.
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

fn mesh(towers: &[Tower], faces_each: usize) -> (Vec<[f32; 3]>, Vec<u32>, Vec<u8>, Vec<u8>) {
    let (mut pos, mut idx, mut class, mut paint) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
    for &(x, k, rgb) in towers {
        let base = pos.len() as u32;
        pos.extend([[x, 0., 0.], [x + 1., 0., 0.], [x + 1., 1., 0.], [x, 1., 0.]]);
        idx.extend([base, base + 1, base + 2, base, base + 2, base + 3][..faces_each * 3].iter());
        class.extend(std::iter::repeat(k).take(faces_each));
        paint.extend([rgb, rgb, rgb, k].repeat(4));
    }
    (pos, idx, class, paint)
}

fn main() {
    let case = std::env::args().nth(1).expect("case");
    let edit = match case.as_str() {
        "base" | "remove" | "move" | "rebuild" | "paint" | "undo" | "redo" | "reject" => {
            case.as_str()
        }
        "stale-vertex-paint" | "stale-surfaces" => "paint",
        _ => "remove",
    };
    let original: Vec<Tower> = vec![
        (5., 9, 40),
        (10., 7, 90),
        (50., 7, 90),
        (70., 3, 20),
        (75., 3, 20),
    ];
    let mut towers = original.clone();
    match edit {
        "remove" => drop(towers.remove(1)),
        "move" | "redo" => towers[1].0 = 30.,
        "rebuild" => {
            let k06 = towers.remove(1);
            towers.push((90., k06.1, k06.2));
        }
        // The shared material is repainted wherever it is used.
        "paint" => towers
            .iter_mut()
            .filter(|t| t.1 == 7)
            .for_each(|t| t.2 = 200),
        _ => {}
    }
    if case == "leak" {
        towers.pop();
    }
    let boxed = |name, x: f32| Region {
        name,
        lo: [x - 1., -1., -1.],
        hi: [x + 2., 2., 1.],
    };
    let regions = [boxed("old", 10.), boxed("near", 30.), boxed("far", 90.)];
    let mut c = Collector::new(edit, 222, &regions).unwrap();
    c.claimed("publisher parts", &[4; 7]);
    // What reaches the vertex buffers and what reaches the ray-tracing input.
    let raster = if case == "stale-vertex-paint" {
        &original
    } else {
        &towers
    };
    let traced = match case.as_str() {
        "stale-surfaces" | "blas-stale" => &original,
        _ => &towers,
    };
    for (n, page) in raster.chunks(PAGE).enumerate() {
        let (pos, idx, class, paint) = mesh(page, 2);
        let name = format!("district/{n}");
        c.triangles(Channel::Main, &name, &pos, &idx, Some(&class));
        c.triangles(Channel::Mirror, &name, &pos, &idx, None);
        // Only the first face of each building is a caster.
        c.triangles(Channel::Shadow, &name, &pos, &mesh(page, 1).1, None);
        c.table(Channel::Material, &format!("{name}/paint"), &paint, 4);
    }
    // The mobile ray-tracing input keeps the coarse tier only: one face each.
    let (pos, idx, _, _) = mesh(traced, 1);
    let soup: Vec<[f32; 3]> = idx.iter().map(|&i| pos[i as usize]).collect();
    c.soup(Channel::Blas, "class/0", &soup, None);
    let surfaces: Vec<u8> = traced.iter().flat_map(|t| [t.2, t.2, t.2, t.1]).collect();
    c.table(Channel::Material, "surfaces/0", &surfaces, 4);
    c.table(Channel::Light, "city/lights", &[7; 48], 16);
    c.unavailable(
        Channel::Blas,
        "structure/contents",
        "acceleration structure is not read back",
    );
    // C03's glue passes the full-detail expectation to every channel.
    let lost = if case == "wrong-count" { -3 } else { -2 };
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
    let planes: [&[[f32; 4]]; 3] = [
        &[[-1., 0., 0., 20.]],
        &[[1., 0., 0., -25.], [-1., 0., 0., 35.]],
        &[[1., 0., 0., -85.]],
    ];
    let faces = (towers.len() * 2) as u64;
    for (n, view) in VIEWS.iter().enumerate() {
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
        c.shot(&Shot {
            image: n as u32 + 1,
            view,
            serial: 100 + n as u64,
            uniforms: &[n as f32],
            crc32: Some(0x2000 + n as u32),
            pose: &[n as f32 + drift, 0.5, 43.],
            planes: planes[n / 2],
            origin: [0.; 3],
            states: &states,
        });
    }
    eprintln!("Duo219 load phase scene_build_start");
    for line in c.lines() {
        eprintln!("{line}");
    }
}
