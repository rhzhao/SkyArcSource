//! DRAFT, not part of the product. PNG sheet of the flight controls and the
//! debug panel in the layouts `capture_legacy_hud` does not cover: folds,
//! left hand, large stick, edge grips. CoreGraphics only, no GPU or device.
//!
//! To try it, add this temporarily at the end of graphics/src/apple/ui.rs:
//!
//!     #[cfg(test)]
//!     #[path = "../../../../jobs/ui/panels.rs"]
//!     mod panels;
//!
//! then run the ignored test `apple::ui::panels::capture_flight_panels` with
//! `apple-native` enabled and SKYARC_PANEL_OUT set to an empty directory.
//! Each case writes NAME.png (over bright cloud), NAME-dusk.png and NAME.txt
//! (hit regions). The backdrops are flat colours, not the Kovik scene.

use super::super::FlightRegions;
use super::{layout, paint, stick_input, stick_zone, Ui};
use glam::Vec2;
use std::io::Write;

const SCALE: f32 = 2.0;
const BACKDROPS: [(&str, [u8; 3]); 2] = [("", [226, 234, 242]), ("-dusk", [58, 44, 52])];

fn zones(left: f32, right: f32, divider: Option<[f32; 4]>) -> Option<FlightRegions> {
    let camera = if left > 0. { vec![[0., 0., 85., 48.]] } else { vec![] };
    Some(FlightRegions { left, right, bottom: 34., occlusions: camera, divider, ..Default::default() })
}

fn write(path: std::path::PathBuf, px: &[u8], (w, h): (usize, usize), under: [u8; 3]) {
    let mut rgb = Vec::with_capacity(w * h * 3);
    for p in px.chunks_exact(4) {
        // Premultiplied BGRA over an opaque backdrop.
        for (i, u) in [2, 1, 0].into_iter().zip(under) {
            rgb.push((u32::from(p[i]) + u32::from(u) * (255 - u32::from(p[3])) / 255).min(255) as u8);
        }
    }
    let mut enc = png::Encoder::new(std::fs::File::create(path).unwrap(), w as u32, h as u32);
    enc.set_color(png::ColorType::Rgb);
    enc.set_depth(png::BitDepth::Eight);
    enc.write_header().unwrap().write_image_data(&rgb).unwrap();
}

#[test]
#[ignore = "set SKYARC_PANEL_OUT to an empty capture directory"]
fn capture_flight_panels() {
    let out = std::path::PathBuf::from(std::env::var_os("SKYARC_PANEL_OUT").unwrap());
    std::fs::create_dir_all(&out).unwrap();
    let base = Ui {
        mode: 2,
        live: true,
        quality: 1,
        rt: true,
        fps: 60,
        mps: 208.,
        mach: 0.62,
        agl: 395.,
        throttle: 91,
        debug: true,
        ..Ui::default()
    };
    // Stopped on the runway: closed throttle, gear down.
    let parked = Ui { throttle: 0, mps: 0., mach: 0., agl: 0., gear: true, gear_pos: 1., ..base.clone() };
    let inner = (951., 669.);
    let table = zones(0., 0., Some([0., 330., 951., 9.]));
    let book = zones(84., 0., Some([335., 0., 8., 466.]));
    let hand = |left, large, u: &Ui| Ui { left, large, ..u.clone() };
    let at = |regions: &Option<FlightRegions>, u: Ui| Ui { regions: regions.clone(), ..u };
    let cases: Vec<(&str, (f32, f32), Ui)> = vec![
        ("P01-inner", inner, base.clone()),
        ("P02-inner-large", inner, hand(false, true, &base)),
        ("P03-inner-left", inner, hand(true, false, &base)),
        ("P04-tabletop-parked", inner, at(&table, parked.clone())),
        ("P05-tabletop-large-parked", inner, at(&table, hand(false, true, &parked))),
        ("P06-book", (678., 466.), at(&book, base.clone())),
        ("P07-book-left-large", (678., 466.), at(&book, hand(true, true, &base))),
        ("P08-cover-camera-right", (678., 466.), at(&zones(0., 84., None), base.clone())),
        ("P09-compact", (667., 375.), base.clone()),
        (
            "P10-720x375-left-large-finished",
            (720., 375.),
            Ui { finished: true, ..hand(true, true, &parked) },
        ),
        (
            "P11-inner-held",
            inner,
            Ui { lever: Some(1.2), throttle: 120, yaw: -0.7, rudder: true, braking: true, ..base.clone() },
        ),
        ("P12-inner-edge-grip", inner, base.clone()),
    ];
    for (case_id,(name, (w, h), mut s)) in cases.into_iter().enumerate() {
        if name.starts_with("P12") {
            // Thumb down at the outer edge, pushed to the glass edge.
            let lay = layout(&s, w, h);
            let z = stick_zone(&lay, w, h, s.left);
            let a = Vec2::new(z.right() - 4., z.cy());
            let (_, tip) =
                stick_input(a, Vec2::new(w - 1., a.y), lay.stick, [z.x, z.y, z.w, z.h], Vec2::new(w, h));
            s.stick = Some([a.x, a.y, tip.x, tip.y]);
        }
        let (pw, ph) = ((w * SCALE) as usize, (h * SCALE) as usize);
        let (px, hits) = paint(&s, pw, ph, SCALE);
        assert!(px.chunks_exact(4).any(|p| p[3] > 0), "{name}: empty");
        for (kind,(_, under)) in BACKDROPS.into_iter().enumerate() {
            write(out.join(format!("{}-panel.png",360+case_id*2+kind)), &px, (pw, ph), under);
        }
        let mut file = std::fs::File::create(out.join(format!("{}-{name}.txt",360+case_id*2))).unwrap();
        for q in hits {
            writeln!(file, "{:?} {} {} {} {}", q.action, q.x, q.y, q.w, q.h).unwrap();
        }
    }
}
