//! Reproduction source for the integrator, outside the package. No GPU.
//! Build from a standalone R2 directory with C02/light07.rs and P1/layout.rs.
#![allow(dead_code)]
mod dirty;
#[path = "../P1/layout.rs"]
mod layout;
#[path = "../C02/light07.rs"]
mod light07;
use dirty::*;
use layout::{View, PAGE_WORDS};

fn keys(n: u32) -> (View, Key, Frame) {
    let view = View::new([0., 0.6, 0.8], [16., 5., 0.], [32, 8], 1., 1.).unwrap();
    let inputs = Inputs {
        projection: Projection::of(&view).unwrap(),
        light: Resource { id: 7, version: 1 },
        resource: Resource { id: 4, version: 1 },
        quality: 1,
        selection: 1,
        algorithm: 1,
    };
    let key = Key {
        inputs,
        world: u64::from(n),
        city: u64::from(n),
        snapshot: n,
        epoch: 0,
    };
    let frame = Frame {
        key,
        main: n,
        shadow: n,
        mirror: n,
        geometry: n,
        instances: n,
        materials: n,
        hits: n,
        acceleration: n,
        blocks: n,
    };
    (view, key, frame)
}

fn object(id: u64, x: f32) -> Object {
    Object {
        id,
        revision: 1,
        region: 1,
        transform: 1,
        mesh: Resource { id, version: 1 },
        material: Resource { id: 42, version: 1 },
        visibility: 1,
        caster: true,
        receiver: true,
        bounds: Bounds {
            lo: [x, 4., 0.],
            hi: [x + 1., 5., 1.],
        },
    }
}

fn inventory(objects: &[Object]) -> Inventory {
    Inventory {
        objects: objects.to_vec(),
        complete: true,
    }
}

fn main() {
    let (a, b, c) = (object(1, 2.), object(2, 3.), object(3, 26.));
    let mut tracker = Tracker::default();
    let (v1, k1, f1) = keys(1);
    let first = tracker.begin(k1, v1, inventory(&[a, b, c]), &[]).unwrap();
    let k1 = first.key();
    let f1 = Frame { key: k1, ..f1 };
    assert!(first.all());
    // Give page zero a deliberately loose upper bound for the lifetime
    // example. Its fine cells remain invalid. No shadow is inferred.
    let (mut d1, _) = first.directory(None, 1, 3).unwrap();
    let mut pool = layout::PoolBuf::new(1).unwrap();
    let slot = pool.alloc().unwrap();
    let code = pool.write(slot, 0, 0, &[60000.; 64], &[-100000.; 64]);
    let e = layout::Coarse {
        hi: 60000.,
        lo: f32::NEG_INFINITY,
        page: slot + 1,
        seal: (code << 2) | layout::State::Upper as u32,
    };
    d1.set(0, e);
    d1.seal_header();
    tracker.publish(&first, &f1, &d1, PAGE_WORDS).unwrap();
    assert_eq!(tracker.route(&f1), Route::UseTable);
    assert!(first.ticket().authorized());
    assert!(tracker
        .checked_binding(&f1, k1, &d1, d1.words.len() + 4, PAGE_WORDS)
        .is_some());
    assert!(tracker
        .checked_binding(&f1, k1, &d1, d1.words.len() - 1, PAGE_WORDS)
        .is_none());
    let mut light = light07::FrameGen {
        sun: k1.inputs.projection.sun.map(f32::from_bits),
        sun_w: 1.,
        optics_x: 1.,
        publisher: 1,
        accel: 1,
        blocks: 1,
        dir_snapshot: 1,
        dir_epoch: k1.epoch,
        ticket_snapshot: 1,
        ticket_epoch: k1.epoch,
        binding_ok: true,
    };
    assert_eq!(tracker.route_light(&f1, &light), Route::UseTable);
    light.dir_epoch = 0;
    assert_eq!(tracker.route_light(&f1, &light), Route::Original);
    light.blocks = 2;
    assert_eq!(tracker.route_light(&f1, &light), Route::HoldPreviousScene);
    let (bad_view, bad_key, _) = keys(999);
    assert!(tracker
        .begin(bad_key, bad_view, inventory(&[b, a]), &[])
        .is_err());
    assert_eq!(tracker.route(&f1), Route::UseTable);
    let (v2, k2, f2) = keys(2);
    let deleted = tracker.begin(k2, v2, inventory(&[b, c]), &[]).unwrap();
    let k2 = deleted.key();
    let f2 = Frame { key: k2, ..f2 };
    assert!(deleted.rebuild_blocks());
    let (stale_view, stale_key, _) = keys(1);
    assert!(tracker
        .begin(stale_key, stale_view, inventory(&[a, b, c]), &[])
        .is_err());
    assert!(tracker.current(deleted.ticket()));
    assert_eq!(deleted.dirty().collect::<Vec<_>>(), vec![0]);
    assert_eq!(deleted.receivers(), &[1, 2]);
    assert!(deleted.changes()[0].new.is_none());
    assert_eq!(tracker.route(&f2), Route::Original);
    let (d2, delta) = deleted.directory(Some((&d1, k1)), 1, 3).unwrap();
    assert_eq!(d1.get(0), e);
    assert_eq!(delta.retired, vec![slot]);
    assert_eq!(d2.get(0), layout::Coarse::UNKNOWN);
    assert_eq!(deleted.upload(None).unwrap().coarse(), None);
    assert_eq!(deleted.upload(Some(k1)).unwrap().coarse(), Some(&[0][..]));
    tracker.publish(&deleted, &f2, &d2, PAGE_WORDS).unwrap();
    let mut moved = object(2, 18.);
    moved.transform = 2;
    moved.region = 2;
    let (v3, k3, f3) = keys(3);
    let path = Motion {
        id: 2,
        swept: Bounds {
            lo: [3., 4., 0.],
            hi: [27., 5., 1.],
        },
    };
    let travel = tracker
        .begin(k3, v3, inventory(&[moved, c]), &[path])
        .unwrap();
    assert_eq!(travel.dirty().collect::<Vec<_>>(), vec![0, 1, 2, 3]);
    assert!(!travel.all());
    let (d3, _) = travel.directory(Some((&d2, k2)), 1, 3).unwrap();
    let f3 = Frame {
        key: travel.key(),
        ..f3
    };
    let pending = travel.upload(Some(k2)).unwrap();
    let (v4, k4, f4) = keys(4);
    let undo = tracker.begin(k4, v4, inventory(&[b, c]), &[]).unwrap();
    let f4 = Frame {
        key: undo.key(),
        ..f4
    };
    assert_eq!(undo.reason(), Some(Reason::Interrupted));
    assert!(travel.ticket().cancelled());
    assert!(!pending.live());
    assert_eq!(
        tracker.publish(&travel, &f3, &d3, PAGE_WORDS),
        Err(Error::Stale)
    );
    assert!(tracker.current(undo.ticket()));
    assert_eq!(
        tracker.route(&Frame { mirror: 3, ..f4 }),
        Route::HoldPreviousScene
    );
    assert_eq!(
        tracker.route(&Frame { blocks: 3, ..f4 }),
        Route::HoldPreviousScene
    );
    assert_eq!(tracker.abort(travel.ticket()), Err(Error::Stale));
    let (d4, _) = undo.directory(None, 1, 3).unwrap();
    tracker.publish(&undo, &f4, &d4, PAGE_WORDS).unwrap();
    let (v5, k5, _) = keys(5);
    let mut changed = b;
    changed.material.version += 1;
    assert!(matches!(
        tracker.begin(k5, v5, inventory(&[changed, c]), &[]),
        Err(Error::Mismatch)
    ));
    assert_eq!(tracker.route(&f4), Route::UseTable);
    let mut other = c;
    other.material.version += 1;
    let corrected = tracker
        .begin(k5, v5, inventory(&[changed, other]), &[])
        .unwrap();
    assert_eq!(corrected.dirty().collect::<Vec<_>>(), vec![0, 3]);
    let first_attempt = corrected.layout_ticket();
    tracker.abort(corrected.ticket()).unwrap();
    let retry = tracker
        .begin(k5, v5, inventory(&[changed, other]), &[])
        .unwrap();
    assert_ne!(retry.layout_ticket(), first_attempt);
    assert!(retry.all());
    let (dir, _) = retry.directory(None, 0, 3).unwrap();
    let (_, _, f5) = keys(5);
    let failed = Frame {
        key: retry.key(),
        blocks: 4,
        ..f5
    };
    assert_eq!(
        tracker.publish_with(&retry, &failed, &dir, 0, || panic!("old blocks")),
        Err(Error::Mismatch)
    );
    assert!(!retry.ticket().authorized());
    // Seven-part CORE mirror. Inherited parts use the exact older lease.
    let mirror = (5, [5, 1, 1], [5, 5, 5, 5, 5, 5, 5, 0]);
    let mut use_set = CoreUse {
        bound: mirror,
        required: 0x7f,
        main: 5,
        shadow: 5,
        mirror: 5,
        instances: 5,
        hits: 5,
        blocks: 5,
    };
    let valid = Frame::from_core(retry.key(), mirror, CoreUse { ..use_set }).unwrap();
    assert!(valid.coherent());
    use_set.bound.2[6] = 3;
    assert!(Frame::from_core(retry.key(), mirror, use_set).is_err());
}
