mod replay;
use replay::*;

fn main() {
    assert!(Source::new(1, "45256bd7").is_none());
    assert!(Source::new(
        1,
        "6f4c93ea8faffe303d2089c6789fd7593c2447efbad213bf1d77d807b60626cf"
    )
    .is_none());
    let stamp = Stamp {
        session: 4,
        generation: 19,
        frame: 565,
        publication: [2; 32],
        source: Source::new(
            2,
            "6f4c93ea8faffe303d2089c6789fd7593c2447efbad213bf1d77d807b60626cf",
        )
        .unwrap(),
        inputs: [3; 32],
    };
    let surfaces = [[0., 0., 0., 65536.]; 2];
    let mut points = [[0., 0., 0.]; 6];
    let rays = [Ray {
        origin_bound: [0., 0., 0., 500.],
        direction_bias: [0., 0., 1., 0.11],
        stamp: [19, 565, 0, 0],
    }];
    let c = Capture {
        stamp,
        points: &points,
        surfaces: &surfaces,
        primitives: 2,
    };
    let r = c.prepare(stamp, &rays, 1).unwrap();
    assert_eq!(r.sizes, [2, 32, 19, 1]);
    assert_eq!(r.proof, [48, 565]);
    assert_eq!(r.mask.len(), 12);
    assert_eq!(r.mask[8], 19);
    assert_eq!(std::mem::size_of_val(r.rays), 48);
    assert_eq!(r.surfaces.as_ptr(), surfaces.as_ptr());
    assert!(c
        .prepare(
            Stamp {
                session: 8,
                ..stamp
            },
            &rays,
            1
        )
        .is_none());
    assert!(c
        .prepare(
            Stamp {
                inputs: [4; 32],
                ..stamp
            },
            &rays,
            1
        )
        .is_none());
    assert!(c
        .prepare(
            Stamp {
                publication: [7; 32],
                ..stamp
            },
            &rays,
            1
        )
        .is_none());
    assert!(c.prepare(stamp, &rays, 2).is_none());
    assert!(Capture { primitives: 1, ..c }
        .prepare(stamp, &rays, 1)
        .is_none());
    points[2][0] = 65537.;
    let d = Capture {
        stamp,
        points: &points,
        surfaces: &surfaces,
        primitives: 2,
    };
    let missing = d.prepare(stamp, &rays, 1).unwrap();
    assert_eq!(missing.proof, [0, 565]);
    assert_eq!(missing.sizes, [2, 32, 19, 1]);
    assert!(missing.mask.is_empty());
    println!("PASS separate mask / unchanged material pointer and bytes / session, publishing and input stamps / count / no-table fallback");
}
