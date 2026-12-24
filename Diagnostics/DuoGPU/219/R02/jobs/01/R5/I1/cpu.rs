#![allow(dead_code)]
#[path = "meter/plan.rs"]
mod plan;
#[path = "meter/verify.rs"]
mod verify;
use plan::*;
use verify::*;
#[test]
fn cli() {
    let req = |s: &str| parse(&s.split_whitespace().map(str::to_owned).collect::<Vec<_>>());
    assert_eq!(req("--duo meter").unwrap().mode, Mode::Quick);
    assert!(!req("--duo meter").unwrap().dvfs_guard);
    assert!(
        req("--duo meter --meter full --meter-dvfs-guard on")
            .unwrap()
            .dvfs_guard
    );
    assert_eq!(req("--duo meter --meter menu").unwrap().mode, Mode::Menu);
    assert!(req("--duo meter --meter menu --meter-recover nora").is_err());
    let auto = req(
        "--duo meter --meter cancel --run C001 --meter-recover nora --quality 2 --only-period 0",
    )
    .unwrap();
    assert!(auto.automatic);
    assert_eq!(auto.mode, Mode::Cancel);
    assert_eq!(auto.run, "C001");
    assert_eq!(
        auto.recovery.unwrap().join(" "),
        "SkyArc --duo nora --run C001-nora --only-period 0 --quality 2 --experiment219 A"
    );
    for arg in [
        "--meter-dvfs-guard true",
        "--meter-dvfs-guard on --meter-recover nora",
        "--meter-dvfs-guard on --meter cancel",
        "--meter-dvfs-guard on --meter menu",
        "--meter-dvfs-guard on --meter fail",
        "--run ../bad",
        "--run --quality 2",
        "--run under_score",
        "--meter fail --meter cancel",
        "--duo nora",
        "--meter",
        "--meter slow",
        "--fly",
        "--map",
        "--experiment219 V",
        "--experiment219 A",
        "--quality 3",
        "--meter-recover nora --only-period 2",
        "--meter-recover nora --rt-off",
    ] {
        assert!(req(&format!("--duo meter {arg}")).is_err(), "{arg}");
    }
}
#[test]
fn matrix_and_stats() {
    let quick = plan(false, true);
    assert_eq!(quick.len(), 12);
    assert_eq!(plan(true, true).len(), 26);
    for j in plan(true, false) {
        assert!(!matches!(j.kind, Kind::Trace(..) | Kind::Layers(_)));
    }
    assert_eq!(stats(&[]), (None, None));
    assert_eq!(stats(&[5., 2., 4., 3.]), (Some(3.5), Some(5.)));
    assert_eq!(
        stats(&(1..=20).map(f64::from).collect::<Vec<_>>()),
        (Some(10.5), Some(19.))
    );
    assert!(!drift(&[0.01], &[0.03]));
    assert!(drift(&[1.], &[1.22]));
}
#[test]
fn negative_control_and_digest() {
    let mut out = (0..N).map(|i| expected(REFERENCE, i)).collect::<Vec<_>>();
    let good = verify(REFERENCE, &out, &[], None, false);
    assert_eq!(good.errors, 0);
    assert_eq!(
        good.sig,
        "0e519917f6f43c50f6f836e54371df7ccd76e55e9b1339ab90fd4db2151df1e7"
    );
    assert_eq!(verify(REFERENCE, &out, &[], None, true).errors, 1);
    poison(REFERENCE, &mut out);
    assert_eq!(verify(REFERENCE, &out, &[], None, false).errors, N as u64);
    for j in plan(true, true).into_iter().filter(|j| j.n == 65536) {
        let out = (0..j.n).map(|i| expected(j, i)).collect::<Vec<_>>();
        let good = verify(j, &out, &[], None, false);
        assert_eq!(good.errors, 0);
        assert_eq!(
            good.sig,
            if matches!(j.kind, Kind::Contiguous | Kind::Texlin) {
                "2e6e1d1e265dc0d03e9e3d237be2fad20aafa50707806bdc0734b9bc08a2e6ab"
            } else {
                "cf7809dd8e055cf86b89f2c6a81d0aeac14679bc84eda05c09523e7d3514d798"
            }
        );
    }
}
#[test]
fn alu_nan_and_error() {
    let j = Job {
        n: 32,
        ..plan(false, true)[4]
    };
    let x: Vec<_> = (0..j.n).map(alu).collect();
    assert_eq!(verify(j, &x, &x, None, false).errors, 0);
    let mut bad = x.clone();
    bad[1][0] = f32::NAN.to_bits();
    bad[3][1] = 0;
    assert_eq!(verify(j, &bad, &x, None, false).errors, 2);
}
#[test]
fn standard_and_tie() {
    assert_eq!(board(false).points.len() / 3, 4096);
    for j in plan(true, true) {
        let Kind::Trace(spread, q) = j.kind else {
            continue;
        };
        let mut out = Vec::with_capacity(N);
        for i in 0..N {
            let x = if spread {
                ((i as u32).wrapping_mul(2654435761).wrapping_add(0x3abc91) & 262143) as usize
            } else {
                i
            };
            let c = x % 4096;
            let (dx, dy) = if spread {
                (
                    ((x / 2 % 16) as f32 - 7.) * 0.089,
                    ((x / 32 % 16) as f32 - 7.) * 0.089,
                )
            } else {
                (0.05, 0.15)
            };
            let t = (dx * dx + dy * dy + 4f32).sqrt();
            let (d, id) = if (c / 64 + c % 64) % 2 == 0 {
                (t, ((c & !1) + usize::from(q != Query::Narrow)) as u32)
            } else {
                (BOUND, u32::MAX)
            };
            out.push([d.to_bits(), id, (-2. / t).to_bits(), i as u32]);
        }
        let ok = verify(j, &out, &[], None, false);
        assert_eq!(
            (ok.hits, ok.misses, ok.errors),
            (131072, 131072, 0),
            "{j:?} {ok:?}"
        );
        if !spread && q == Query::Narrow {
            out[0][1] = 1;
            out[1][0] = 0;
            out[2][2] = f32::NAN.to_bits();
            out[3][3] = 0;
            assert!(verify(j, &out, &[], None, false).errors >= 4);
        }
    }
}
#[test]
fn o01_mixed_geometry() {
    let grid = board(true);
    let mut first = vec![None::<u32>; 4096];
    for (k, p) in grid.points.chunks_exact(3).enumerate() {
        let c = p[0][0].floor() as usize + 64 * p[0][1].floor() as usize;
        first[c].get_or_insert(k as u32);
    }
    for j in plan(true, true) {
        let Kind::Layers(spread) = j.kind else {
            continue;
        };
        let r = rays(spread);
        let mut out = Vec::with_capacity(2 * N);
        for (i, s) in r.chunks_exact(2).enumerate() {
            let (a, b) = (s[0], s[1]);
            let c = a[0].floor() as usize + 64 * a[1].floor() as usize;
            let k = (c % 64 + 7 * (c / 64)) % 10;
            let (d, id) = if b[2] > 0. || k == 0 || k == 9 {
                (BOUND, u32::MAX)
            } else {
                let offset = match k {
                    4 | 5 => 2,
                    8 => 1,
                    _ => 0,
                };
                let z = if k == 8 { 1.88 } else { 0. };
                ((z - a[2]) / b[2], first[c].unwrap() + offset)
            };
            out.push([d.to_bits(), id, d.to_bits(), id]);
            out.push([d.to_bits(), id, b[2].to_bits(), i as u32]);
        }
        let check = verify(j, &out, &[], Some((&r, &grid)), false);
        assert_eq!(check.errors, 0, "{check:?}");
        assert_eq!(
            check.cells.map(|c| c.hits),
            [0, 77490, 77490, 77490, 77490, 77301, 77301, 77490, 77301, 0]
        );
        assert_eq!(check.cells[0].misses, 78720);
        assert_eq!(check.cells[9].misses, 78528);
        out[1][0] = f32::NAN.to_bits();
        assert!(verify(j, &out, &[], Some((&r, &grid)), false).errors > 0)
    }
}

#[test]
fn incomplete_and_background() {
    assert!(!drift(&[1.; 3], &[]));
    assert!(background_abort(true, 7));
    assert!(!background_abort(false, 7));
    assert!(!background_abort(true, 1));
    assert!(!background_abort(false, 7));
}

#[test]
fn guard_and_drift_signatures() {
    assert_eq!(MAX_SETTLE, 4);
    assert!(settled(1., 1.09));
    assert!(!settled(1., 1.11));
    assert!(!settled(0., 0.));
    assert_eq!(
        drift_class(true, false, true, Some(0.1), Some(0.3), Some(10.), &[]),
        "thermal_tier"
    );
    assert_eq!(
        drift_class(false, false, true, Some(0.1), Some(0.3), Some(10.), &[]),
        "dvfs_idle_step"
    );
    assert_eq!(
        drift_class(false, false, true, Some(0.1), Some(0.3), Some(5.), &[]),
        "unclassified"
    );
    assert_eq!(
        drift_class(
            false,
            false,
            true,
            Some(1.),
            Some(1.4),
            None,
            &[1., 2., 3., 4.]
        ),
        "subtier_power_ramp"
    );
    assert_eq!(
        drift_class(
            false,
            false,
            true,
            Some(1.),
            Some(1.4),
            None,
            &[4., 3., 2., 1.]
        ),
        "unclassified"
    );
    assert_eq!(
        drift_class(false, true, false, None, None, None, &[]),
        "incomplete"
    );
}

#[test]
fn receipt_timeout_is_not_a_gpu_timeout() {
    use std::sync::mpsc::RecvTimeoutError::{Disconnected, Timeout};
    for (suspended, first, second, retry) in [
        (false, Err(Timeout), Ok((4, 0)), false),
        (true, Ok((4, 0)), Err(Timeout), false),
        (true, Err(Disconnected), Ok((4, 0)), false),
        (true, Err(Timeout), Err(Timeout), true),
        (true, Err(Timeout), Ok((4, 0)), true),
        (true, Err(Timeout), Ok((5, 7)), true),
        (true, Err(Timeout), Ok((5, 2)), true),
    ] {
        let mut attempts = vec![];
        let (receipt, used) = receive_completion(
            |window| {
                attempts.push(window.as_millis());
                if attempts.len() == 1 {
                    first
                } else {
                    second
                }
            },
            || suspended,
        );
        assert_eq!(used, retry);
        assert_eq!(receipt, if retry { second } else { first });
        assert_eq!(attempts, if retry { vec![250, 750] } else { vec![250] });
        if let Ok((5, code)) = receipt {
            assert_eq!(background_abort(suspended, code), code == 7);
        }
    }
}
