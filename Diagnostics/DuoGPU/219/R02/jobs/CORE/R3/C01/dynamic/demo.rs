//! C01 R3 · tiny stand-in for a wired build: feeds the collector with a toy
//! city and prints what a `--dynamic219` launch would print, mixed with
//! unrelated console output. Used only by `compare219.py --self-test`.
#[path = "dyn219_evidence.rs"]
mod evidence;
use evidence::{Channel, Collector, Region};

type Tower = (f32, u8);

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
        "claimed-only" | "stale-blas" | "stale-shadow" | "leak" | "wrong-count" | "no-mirror" => {
            "remove"
        }
        "undo-residue" => "undo",
        "paint-moved" => "paint",
        other => other,
    };
    let original: Vec<Tower> = vec![(5., 9), (10., 7), (50., 7), (70., 3)];
    let mut towers = original.clone();
    match edit {
        "remove" => drop(towers.remove(1)),
        "move" => towers[1].0 = 30.,
        "rebuild" => {
            towers.remove(1);
            towers.push((30., 7));
        }
        "paint" => towers
            .iter_mut()
            .filter(|t| t.1 == 7)
            .for_each(|t| t.1 = 200),
        _ => {}
    }
    if case == "leak" {
        towers.pop();
    }
    if case == "undo-residue" {
        towers[1].0 = 10.5;
    }
    if case == "paint-moved" {
        towers[2].0 = 51.;
    }
    let regions = [
        Region {
            name: "old",
            lo: [9., -1., -1.],
            hi: [12., 2., 1.],
        },
        Region {
            name: "new",
            lo: [29., -1., -1.],
            hi: [32., 2., 1.],
        },
    ];
    let mut c = Collector::new(edit, 220, &regions).unwrap();
    eprintln!("Duo219 load phase scene_build_start");
    c.claimed("publisher parts", &[4; 7]);
    if case != "claimed-only" {
        let (pos, idx, class) = mesh(&towers);
        let stale = mesh(&original);
        c.triangles(Channel::Main, "district/5", &pos, &idx, Some(&class));
        if case != "no-mirror" {
            c.triangles(Channel::Mirror, "district/5", &pos, &idx, None);
        }
        let fresh = (pos.clone(), idx.clone(), class.clone());
        let shadow = if case == "stale-shadow" {
            &stale
        } else {
            &fresh
        };
        c.triangles(Channel::Shadow, "casters/5", &shadow.0, &shadow.1, None);
        let blas = if case == "stale-blas" { &stale } else { &fresh };
        c.triangles(Channel::Blas, "city", &blas.0, &blas.1, None);
        c.table(Channel::Material, "surfaces", &class, 1);
        c.gpu(
            Channel::Blas,
            "city",
            "acceleration_structure",
            4096 * towers.len() as u64,
            [0, 0],
        );
        c.unavailable(
            Channel::Shadow,
            "district texels",
            "no GPU read-back in the diagnostic",
        );
        c.view("old site front", &[1., 2., 3.]);
        c.stream(&[(3, 50)], false, (1, 50));
    }
    let lost = if case == "wrong-count" { -3 } else { -2 };
    if matches!(edit, "remove" | "move" | "rebuild") {
        for ch in [Channel::Main, Channel::Blas] {
            c.expect(ch, "old", lost);
        }
    }
    if matches!(edit, "move" | "rebuild") {
        c.expect(Channel::Main, "new", 2);
    }
    for (n, line) in c.lines().iter().enumerate() {
        if n == 2 {
            eprintln!("SkyArc A1 • 31 city pages");
        }
        eprintln!("{line}");
    }
}
