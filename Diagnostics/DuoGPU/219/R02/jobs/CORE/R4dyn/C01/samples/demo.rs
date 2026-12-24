//! C01 R4dyn · stand-in for a wired build. Feeds the collector with a toy
//! city and prints what a `--dynamic219` launch would print, mixed with
//! unrelated console output. It produced every log in this folder; the
//! comparison's self-test reads those logs and needs no Rust.
#[path = "../dyn219_evidence.rs"]
mod evidence;
use evidence::{Channel, Collector, Obs, Region, Shot};

type Tower = (f32, u8);
const NUMBERED: [&str; 6] = ["DYN-01", "DYN-02", "DYN-03", "DYN-04", "DYN-05", "DYN-06"];
const VIEWS: [&str; 6] = [
    "old_front",
    "old_back",
    "move_front",
    "move_back",
    "rebuild_front",
    "rebuild_back",
];

fn mesh(towers: &[Tower]) -> (Vec<[f32; 3]>, Vec<u32>, Vec<u8>) {
    let (mut pos, mut idx, mut class) = (Vec::new(), Vec::new(), Vec::new());
    for &(x, c) in towers {
        let base = pos.len() as u32;
        pos.extend([[x, 0., 0.], [x + 1., 0., 0.], [x + 1., 1., 0.], [x, 1., 0.]]);
        idx.extend([base, base + 1, base + 2, base, base + 2, base + 3]);
        class.extend([c, c]);
    }
    (pos, idx, class)
}

fn main() {
    let case = std::env::args().nth(1).expect("case");
    let edit = match case.as_str() {
        "base" | "remove" | "move" | "rebuild" | "paint" | "undo" | "redo" | "reject" => {
            case.as_str()
        }
        "undo-residue" => "undo",
        "paint-moved" => "paint",
        "wrong-destination" => "move",
        "redo-differs" | "redo-nolike" => "redo",
        "dyn-names" | "swapped-views" => "base",
        _ => "remove",
    };
    let original: Vec<Tower> = vec![(5., 9), (10., 7), (50., 7), (70., 3)];
    let mut towers = original.clone();
    match edit {
        "remove" => drop(towers.remove(1)),
        "move" | "redo" => towers[1].0 = 30.,
        "rebuild" => {
            towers.remove(1);
            towers.push((90., 7));
        }
        "paint" => towers
            .iter_mut()
            .filter(|t| t.1 == 7)
            .for_each(|t| t.1 = 200),
        _ => {}
    }
    match case.as_str() {
        "leak" => drop(towers.pop()),
        "undo-residue" => towers[1].0 = 10.5,
        "paint-moved" => towers[2].0 = 51.,
        "wrong-destination" => towers[1].0 = 90.,
        "redo-differs" => towers[1].0 = 30.5,
        _ => {}
    }
    let boxed = |name, x: f32| Region {
        name,
        lo: [x - 1., -1., -1.],
        hi: [x + 2., 2., 1.],
    };
    let regions = [boxed("old", 10.), boxed("near", 30.), boxed("far", 90.)];
    let mut c = Collector::new(edit, 222, &regions).unwrap();
    eprintln!("Duo219 load phase scene_build_start");
    c.claimed("publisher parts", &[4; 7]);
    let (pos, idx, class) = mesh(&towers);
    let faces = (idx.len() / 3) as u64;
    if case != "claimed-only" {
        let stale = mesh(&original);
        let fresh = (pos.clone(), idx.clone(), class.clone());
        c.triangles(Channel::Main, "district/5", &pos, &idx, Some(&class));
        if case != "no-mirror" {
            c.triangles(Channel::Mirror, "district/5", &pos, &idx, None);
        }
        let shadow = if case == "stale-shadow" {
            &stale
        } else {
            &fresh
        };
        c.triangles(Channel::Shadow, "casters/5", &shadow.0, &shadow.1, None);
        let blas = if case == "stale-blas" { &stale } else { &fresh };
        c.soup(
            Channel::Blas,
            "class/0",
            &blas
                .1
                .iter()
                .map(|&i| blas.0[i as usize])
                .collect::<Vec<_>>(),
            None,
        );
        c.table(Channel::Material, "surfaces/0", &class, 1);
        c.table(Channel::Light, "city/lights", &[7; 48], 16);
        c.gpu(Channel::Blas, "city+terrain", "triangles", faces, [0, 0]);
        c.unavailable(
            Channel::Blas,
            "structure/contents",
            "acceleration structure is not read back",
        );
        c.unavailable(
            Channel::Shadow,
            "district depth texels",
            "shadow textures are not read back",
        );
        c.unavailable(
            Channel::Mirror,
            "mirror texels",
            "mirror targets are not read back",
        );
    }
    let lost = if case == "wrong-count" { -3 } else { -2 };
    if matches!(edit, "remove" | "move" | "redo" | "rebuild") {
        c.expect(Channel::Main, "old", lost);
        c.expect(Channel::Blas, "old", lost);
    }
    match edit {
        "move" | "redo" => c.expect(Channel::Main, "near", 2),
        "rebuild" => c.expect(Channel::Main, "far", 2),
        _ => {}
    }
    let planes: [&[[f32; 4]]; 3] = [
        &[[-1., 0., 0., 20.]],
        &[[1., 0., 0., -25.], [-1., 0., 0., 35.]],
        &[[1., 0., 0., -85.]],
    ];
    for (n, view) in VIEWS.iter().enumerate() {
        if case == "claimed-only" || (case == "missing-shot" && n == 5) {
            continue;
        }
        if case == "late-publish" && n == 3 {
            c.table(Channel::Material, "surfaces/late", &[1, 2, 3], 1);
        }
        let view = if case == "swapped-views" {
            &VIEWS[n ^ 1]
        } else {
            view
        };
        let drift = if case == "pose-drift" && n == 2 {
            0.001
        } else {
            0.
        };
        let pose = [n as f32 + drift, 0.5, 43.];
        let cars = if case == "lights-unknown" {
            Obs::Unknown
        } else {
            Obs::No
        };
        // Hardware ray tracing: the sun is tested against the BLAS, and the
        // district depth pass is not drawn.
        let by_rays = if case == "shadow-not-drawn" {
            Obs::No
        } else {
            Obs::Yes(faces)
        };
        let states = [
            ("shadow/district", Obs::No),
            ("shadow/district_drawn", Obs::No),
            ("shadow/rt", by_rays),
            ("mirror/planar", Obs::No),
            ("rt", Obs::Yes(faces)),
            ("light/sun", Obs::Yes(0)),
            ("light/beacons", Obs::Yes(3)),
            ("light/cars", cars),
            ("library", Obs::Yes(2)),
        ];
        // The keys C03's R4dyn glue supplied at 04:42: no shadow/rt, no lights.
        let partial = [
            ("shadow/district", Obs::No),
            ("shadow/district_drawn", Obs::No),
            ("shadow/foliage", Obs::No),
            ("shadow/aircraft", Obs::Unknown),
            ("mirror/planar", Obs::No),
            ("rt", Obs::Yes(faces)),
            ("light/sun", Obs::Yes(0)),
            ("library", Obs::Yes(2)),
        ];
        let states: &[(&str, Obs)] = if case == "c03-states" {
            &partial
        } else {
            &states
        };
        c.shot(&Shot {
            image: n as u32 + 1,
            view: if case == "dyn-names" {
                NUMBERED[n]
            } else {
                view
            },
            serial: 100 + n as u64,
            uniforms: &[n as f32, faces as f32],
            crc32: (case != "no-crc").then_some(0x1000 + n as u32 + faces as u32 * 16),
            pose: &pose,
            planes: planes[n / 2],
            origin: [0.; 3],
            states,
        });
        c.stream(&[(3, 50)], false, (1, 50));
    }
    for (n, line) in c.lines().iter().enumerate() {
        if n == 2 {
            eprintln!("SkyArc A1 • 31 city pages");
        }
        eprintln!("{line}");
    }
    eprintln!("Duo done run=sample status=passed");
}
