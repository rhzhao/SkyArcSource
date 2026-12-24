mod rce;
use rce::*;
type P = [f32; 3];
fn flat(x: f32, y: f32, z: f32) -> [P; 3] {
    [
        [x - 1., y, z - 1.],
        [x + 3., y, z - 1.],
        [x - 1., y, z + 3.],
    ]
}
fn frame(n: usize, trace: u64) -> Frame {
    Frame {
        snapshot: Snapshot {
            session: 99,
            trace,
            publication: [trace as u8; 32],
            triangles: n,
        },
        serial: 565,
        source: Source::new(
            1,
            "a10261f0bc28db1e7a6068cfac25a2e2ac3c981ac38b27cd68a0d736098dd883",
        )
        .unwrap(),
        inputs: [2; 32],
    }
}
fn miss(f: Frame, p: P, r: P, bound: f32) -> Observation {
    Observation {
        frame: f,
        row: 0,
        p,
        r,
        bound,
        result: [bound, -1.],
    }
}
fn one(o: &Observer, a: Observation) -> Counts {
    o.audit(a.frame, 1, &[a]).unwrap()
}
fn main() {
    assert!(Source::new(1, "45256bd7").is_none());
    assert!(Source::new(
        1,
        "6f4c93ea8faffe303d2089c6789fd7593c2447efbad213bf1d77d807b60626cf"
    )
    .is_none());
    let f = frame(1, 1);
    let o = Observer::build(f.snapshot, &flat(0., -1.75, 0.)).unwrap();
    let neg = miss(f, [0., -0.5, 0.], [1., 0., 0.], 7.);
    assert_eq!(one(&o, neg).proposed_misses, 0); // ceil(-1.75)=-1 and strict >
    let higher = Observation {
        p: [0., -0.499, 0.],
        ..neg
    };
    assert_eq!(one(&o, higher).proposed_misses, 1);
    assert!(o.audit(f, 1, &[higher, higher]).is_err());
    let false_hit = Observation {
        result: [6., 0.],
        ..higher
    };
    assert_eq!(o.audit(f, 1, &[false_hit]), Err(("false exclusion", 0)));
    let far = miss(f, [0., 20., 0.], [1., 0., 0.], 2048.);
    assert_eq!(one(&o, far).proposed_misses, 1);
    assert_eq!(one(&o, miss(f, far.p, far.r, 2048.001)).fallback, 1);
    for (x, fallback) in [
        (-24575.5, 0),
        (-24575.502, 1),
        (24575.498, 0),
        (24575.5, 1),
        (24576., 1),
    ] {
        assert_eq!(
            one(&o, miss(f, [x, 20., 0.], [0., 0., 1.], 100.)).fallback,
            fallback
        );
    }
    for x in [24576., -24576., -600000.] {
        let mut outside = flat(0., 12., 0.);
        outside[1][0] = x;
        let ob = Observer::build(f.snapshot, &outside).unwrap();
        assert_eq!(
            one(&ob, miss(f, [-1., 9., -6.], [0., 0., 1.], 7.)).fallback,
            1
        );
        assert_eq!(
            one(&ob, miss(f, [10., 80., 500.], [1., 0., 0.], 7.)).proposed_misses,
            1
        );
    }
    let f2 = frame(1, 2);
    let moved = Observer::build(f2.snapshot, &flat(0., 20., 0.)).unwrap();
    assert!(moved.audit(f, 1, &[higher]).is_err());
    assert!(moved.audit(f2, 1, &[higher]).is_err());
    assert_eq!(
        one(
            &moved,
            Observation {
                frame: f2,
                ..higher
            }
        )
        .proposed_misses,
        0
    );
    assert_eq!(one(&o, higher).proposed_misses, 1);
    for bad in [f32::NAN, f32::INFINITY, -32768., 32768.] {
        assert!(Observer::build(f.snapshot, &flat(0., bad, 0.)).is_none());
    }
    for bad in [
        Observation {
            p: [f32::NAN; 3],
            ..neg
        },
        Observation {
            r: [0., 0.781, 0.],
            ..neg
        },
        Observation { bound: 6., ..neg },
        Observation {
            result: [7., -2.],
            ..neg
        },
        Observation {
            result: [7., 1.],
            ..neg
        },
        Observation {
            result: [6., -1.],
            ..neg
        },
        Observation { row: 1, ..neg },
        Observation {
            frame: Frame {
                inputs: [9; 32],
                ..f
            },
            ..neg
        },
    ] {
        assert!(o.audit(f, 1, &[bad]).is_err());
    }
    assert!(Observer::build(f.snapshot, &[]).is_none());
    assert!(o.audit(f, 2, &[neg]).is_err());
    println!("PASS RCE signed ceil / strict tie / -edge inclusive +edge exclusive / partial outside / stale edit / malformed / injected false exclusion rejected");

    // Known intersections in independently placed triangles. Construct each
    // hit point strictly inside the face, with exact binary coordinates.
    let mut soup = Vec::new();
    let mut rays = Vec::new();
    for i in 0..512 {
        let x = (i % 32 - 16) as f32 * 128.;
        let z = (i / 32 - 8) as f32 * 128.;
        let y = (i % 81 - 40) as f32 * 0.5;
        let r = [
            if i % 2 == 0 { 1. } else { -1. },
            -0.25,
            if i % 3 == 0 { 0.5 } else { -0.5 },
        ];
        let d = [6., 6.001, 63., 127., 128., 256., 512., 1024., 2048.][i as usize % 9];
        let p = [x - r[0] * d, y - r[1] * d, z - r[2] * d];
        soup.extend(flat(x, y, z));
        rays.push(Observation {
            frame: frame(512, 3),
            row: i as usize,
            p,
            r,
            bound: if d <= 6.001 { 6.0001 } else { d },
            result: [d, i as f32],
        });
    }
    let key = frame(512, 3);
    let obs = Observer::build(key.snapshot, &soup).unwrap();
    let c = obs.audit(key, rays.len(), &rays).unwrap();
    assert_eq!((c.hits, c.proposed_misses, c.fallback), (512, 0, 0));
    // A rising narrow ridge between the endpoints must dominate the whole
    // segment even where both endpoints lie over empty cells.
    let ridge = Observer::build(f.snapshot, &flat(0., 20., 0.)).unwrap();
    // Inject returned t directly, without a mock intersector pre-clipping
    // it. These are contract checks, not a claim about hardware traversal.
    // At d=7, py=0, ry=3/128 the exponent sum is -4. The unrounded
    // in-range rise is 21/128, but t=14 crosses the water threshold.
    let ry = 3.0f32 / 128.;
    for bound in [6.0002f32, 7.] {
        let hi = bound.max(6.0f32 + 0.001f32);
        let mut obs = miss(f, [0.; 3], [0., ry, 1.], bound);
        for t in [6., hi] {
            obs.result = [t, 0.];
            assert_eq!(one(&ridge, obs).hits, 1);
            assert!(t * ry < 0.26f32);
        }
        for (t, shore) in [
            (f32::from_bits(hi.to_bits() + 1), false),
            (2. * hi, true),
            (12600., true),
        ] {
            obs.result = [t, 0.];
            assert_eq!(ridge.audit(f, 1, &[obs]), Err(("hit", 0)));
            // py = 0 here. No general FMA equivalence is assumed.
            assert_eq!(t * ry > 0.26f32, shore);
            println!("PASS RCE injected bound={bound} hi={hi} returned={t} rejected shore={shore}");
        }
    }
    let wide = miss(f, [-1000., 20., 0.], [1., 0., 0.], 2048.);
    assert_eq!(one(&ridge, wide).proposed_misses, 0);
    assert_eq!(
        one(
            &ridge,
            Observation {
                p: [-1000., 20.51, 0.],
                ..wide
            }
        )
        .proposed_misses,
        1
    );
    println!("PASS RCE 512 known contacts / negative and positive grid seams / 6..6.001 clamp / middle ridge / zero conflicting proposals in fixtures");
}
