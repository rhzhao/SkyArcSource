//! Use a separate process: Studio overlays live for one complete game session.
#![cfg(target_os = "macos")]
use sky_arc::studio;
use sky_world::{plan, relief};

#[test]
fn flight_uses_editor_grid_and_clears_lot() {
    let x = -1200_f32;
    let z = 3104_f32;
    let key = (1536 + 194) * relief::NODES + (1536 - 75);
    let old = relief::surface(x.into(), z.into()) as f32;
    let h = old + 3.25;
    let layer = [49002., x, z, 1., 1., 0., key as f32, h, x, z, 0., 1.];
    let f = std::env::temp_dir().join(format!("skyarc-layer-{}.bin", std::process::id()));
    std::fs::write(&f, bytemuck::cast_slice(&layer)).unwrap();
    let path = f.to_str().unwrap();
    studio::load(path).unwrap();
    assert!(studio::load(path).is_err());
    std::fs::remove_file(f).unwrap();
    assert_eq!(relief::post(x, z), h);
    assert_eq!(relief::surface(x.into(), z.into()) as f32, h);
    assert!(plan::studio_cleared(x, z));
    assert!(!plan::studio_cleared(x + 300., z));
    let start: Vec<_> = studio::launch()
        .unwrap()
        .lines()
        .next()
        .unwrap()
        .split(',')
        .collect();
    let dx = start[3].parse::<f32>().unwrap() - x;
    let dz = start[5].parse::<f32>().unwrap() - z;
    assert!((dx.hypot(dz) - 880.).abs() < 0.01);
    assert!(start[4].parse::<f32>().unwrap() > h + 160.);
}
