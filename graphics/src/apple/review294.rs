//! Fixed, native RT render on the recorded route. Test-only. No image metrics.
use super::{
    render::View,
    review::SampledFrame,
    route::tour258 as tour,
    scene::{Scene, Targets},
};
use crate::session::Session;
use metal::*;
use std::{io::Write, path::PathBuf};
#[test]
#[ignore = "A1 recorded chase camera, Mac Metal only"]
fn recorded_flight() {
    let dir = PathBuf::from(std::env::var_os("SKYARC_REVIEW").unwrap());
    std::fs::create_dir_all(&dir).unwrap();
    let full = std::env::var_os("SKYARC_FULL_TOUR").is_some();
    let reference = std::env::var_os("SKYARC_REFERENCE_CITY").is_some();
    let mut log = std::fs::File::create(dir.join("draws.csv")).unwrap();
    writeln!(
        log,
        "id,tick,period,owner1_indices,owner12_indices,allocated_bytes"
    )
    .unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert_eq!(scene.flight294.is_none(), reference);
        assert!(scene.supports_rt());
        let dim = [1536, 1081];
        let targets = Targets::new(&d, dim).unwrap();
        let cases = if full {
            vec![(5, 2, 0, (tour::DURATION * 30.) as i32)]
        } else {
            vec![
                (1, 0, 1155, 120),
                (2, 1, 1395, 120),
                (3, 2, 1575, 120),
                (4, 3, 2655, 120),
            ]
        };
        for (id, period, center, n) in cases {
            let mut flight = Session::new(10, true);
            let mut nonempty = 0;
            let first = if full { 0 } else { center - n / 2 };
            for j in -(tour::LEAD * 30.) as i32..n {
                let tick = first + j;
                let sec = tick as f32 / 30.;
                tour::fly(&mut flight, sec);
                if j < 0 && j % 15 != 0 {
                    continue;
                }
                let pose = flight.sample();
                let (eye, vp) = tour::camera(&pose, 2853. / 2007.);
                let v = View {
                    pose,
                    camera: 0,
                    eye,
                    vp,
                    period,
                    quality: 1,
                    preview: false,
                    map: false,
                    rays: true,
                };
                objc::rc::autoreleasepool(|| {
                    let cmd = q.new_command_buffer();
                    scene.encode(&d, cmd, &targets, &v, Some(&flight), true);
                    let shot = if full {
                        tour::PHOTOS
                            .iter()
                            .position(|&frame| frame as i32 == j)
                            .map(|k| SampledFrame::take(&d, cmd, &targets, &dir, id, k as u32))
                    } else {
                        (j >= 0).then(|| SampledFrame::take(&d, cmd, &targets, &dir, id, j as u32))
                    };
                    cmd.commit();
                    cmd.wait_until_completed();
                    assert_eq!(
                        cmd.status(),
                        MTLCommandBufferStatus::Completed,
                        "{id}/{tick}"
                    );
                    if let Some(c) = &scene.flight294 {
                        let [a, b] = c
                            .counts(cmd)
                            .unwrap_or_else(|err| panic!("tick {tick}: {err}"));
                        if a + b > 0 {
                            nonempty += 1
                        }
                        writeln!(
                            log,
                            "{id},{tick},{period},{a},{b},{}",
                            d.current_allocated_size()
                        )
                        .unwrap();
                    }
                    if let Some(shot) = shot {
                        shot.save()
                    }
                });
            }
            if !reference {
                assert!(nonempty > 0 || full, "empty flight {id}")
            }
            eprintln!("Arc07 route {id:02} completed {n} frames, period {period}, RT=true");
        }
    });
}

/// Camera records for independent CPU checks of the Metal cut, without any image readback.
#[test]
#[ignore = "export the Arc07 replay for selector regression tests"]
fn export_camera() {
    let dir = PathBuf::from(std::env::var_os("SKYARC_REVIEW").unwrap());
    std::fs::create_dir_all(&dir).unwrap();
    let mut out = std::io::BufWriter::new(std::fs::File::create(dir.join("pose.csv")).unwrap());
    write!(out, "tick,period,px,py,pz,ex,ey,ez,cutoff").unwrap();
    for i in 0..16 {
        write!(out, ",m{i}").unwrap();
    }
    writeln!(out).unwrap();
    let mut s = Session::new(10, true);
    for tick in -(tour::LEAD * 30.) as i32..(tour::DURATION * 30.) as i32 {
        tour::fly(&mut s, tick as f32 / 30.);
        if tick < 0 && tick % 15 != 0 { continue; }
        let f = s.sample();
        assert!(!f.arc49);
        let (e, vp) = tour::camera(&f, 2853. / 2007.);
        let cut = if s.visibility_m() > 0. { 1.35 * s.visibility_m() } else { f32::INFINITY };
        write!(out, "{tick},2").unwrap();
        for v in f.p.to_array().into_iter().chain(e.to_array()).chain([cut]).chain(vp.to_cols_array()) {
            write!(out, ",{v}").unwrap();
        }
        writeln!(out).unwrap();
    }
    out.flush().unwrap();
}
