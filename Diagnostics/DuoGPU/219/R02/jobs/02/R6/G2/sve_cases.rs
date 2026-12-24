#[path = "sve219.rs"]
mod sve;
use sve::{Observation::*, Table};

fn main() {
    let mut rows = vec![[0., 0., 0., 0.5f32]; 131073];
    let n = rows.len();
    let clean = Table::build(&rows, n, 17).unwrap();
    assert!((0..n).all(|id| clean.audit(17, id, 6., 7.) == Ok(VerifiedClean)));
    assert!(clean.audit(18, 2, 6., 7.).is_err());
    for (i, v) in [
        (2, -1.),
        (1023, 0.),
        (32768, f32::NAN),
        (65535, f32::INFINITY),
        (99301, f32::NEG_INFINITY),
        (131072, f32::from_bits(0.5f32.to_bits() - 1)),
    ] {
        rows[i][3] = v;
    }
    let t = Table::build(&rows, n, 18).unwrap();
    for id in [0, 2, n, usize::MAX] {
        for distance in [7., f32::from_bits(7f32.to_bits() + 1)] {
            assert_eq!(t.audit(18, id, distance, 7.), Ok(OutsideLimit));
        }
    }
    assert!(t
        .audit(18, n, f32::from_bits(7f32.to_bits() - 1), 7.)
        .is_err());
    assert!(t.audit(18, 0, f32::NAN, 7.).is_err());
    assert!(t.audit(18, 0, 6., f32::INFINITY).is_err());
    assert!(t.audit(17, 0, 6., 7.).is_err());
    assert_eq!(t.audit(18, 0, 6., 7.), Ok(VerifiedClean));
    assert_eq!(
        t.audit(18, 3, 6., 7.),
        Ok(Fallback {
            original_valid: true
        })
    );
    assert_eq!(t.audit(18, 1024, 6., 7.), Ok(VerifiedClean));
    for (id, row) in rows.iter().enumerate() {
        let w = row[3];
        match t.audit(18, id, 6., 7.).unwrap() {
            VerifiedClean => assert!(w.is_finite() && w >= 0.5),
            Fallback { original_valid } => assert_eq!(original_valid, !(w < 0.5)),
            OutsideLimit => panic!("wrong limit"),
        }
    }
    assert!(Table::build(&rows, n - 1, 18).is_none());
    assert!(Table::build(&rows[1..], n, 18).is_none());
    assert!(Table::build(&rows, n, 0).is_none());
    assert!(Table::build(&[], 0, 21).is_none());
    let dirty = vec![[0., 0., 0., -1.]; 2049];
    let all = Table::build(&dirty, dirty.len(), 19).unwrap();
    assert!((0..dirty.len()).all(|i| all.audit(19, i, 6., 7.)
        == Ok(Fallback {
            original_valid: false
        })));
    rows.reverse();
    let reordered = Table::build(&rows, n, 20).unwrap();
    assert_eq!(
        reordered.audit(20, 0, 6., 7.),
        Ok(Fallback {
            original_valid: false
        })
    );
    println!("PASS CPU SVE 131073 IDs / dirty blocks / nonfinite tags / stale / reordered / truncated / empty / limit equality and adjacent ULP before table access");
}
