// Standalone CPU fixture. No renderer, device, command buffer or timer.
mod vpi;
use vpi::*;

fn frame(n: usize, generation: u64) -> Snapshot {
    Snapshot {
        session: 8,
        generation,
        publication: [generation as u8; 32],
        primitives: n,
    }
}

fn check(rows: &[[f32; 4]], generation: u64, expected: Result<(usize, usize, u16, u16), Fallback>) {
    let s = frame(rows.len(), generation);
    let original = Table::build(Mode::default(), s, rows).unwrap();
    assert_eq!(original.layout(), Err(Fallback::Disabled));
    let candidate = Table::build(Mode::Palette, s, rows).unwrap();
    assert_eq!(candidate.layout(), expected);
    for (id, row) in rows.iter().enumerate() {
        let value = candidate.lookup(s, id).unwrap();
        assert_eq!(value, original.lookup(s, id).unwrap());
        assert_eq!(value.bits, row.map(f32::to_bits));
        assert_eq!(value.primitive, id);
        assert_eq!(value.city, !(row[3] < 0.5));
        assert_eq!(value.coral, row[3] < 0.);
    }
    for table in [&original, &candidate] {
        for stale in [
            Snapshot { session: 9, ..s },
            Snapshot {
                generation: generation + 1,
                ..s
            },
            Snapshot {
                publication: [0xff; 32],
                ..s
            },
            Snapshot {
                primitives: rows.len() + 1,
                ..s
            },
        ] {
            assert_eq!(table.lookup(stale, 0), Err(Reject::Stale));
        }
        for invalid in [rows.len(), usize::MAX] {
            assert_eq!(table.lookup(s, invalid), Err(Reject::InvalidId));
        }
    }
    println!("PASS VPI generation={generation} N={} layout={expected:?} all IDs, 128 bits, city, coral, stale, bounds",rows.len());
}

fn tags() {
    let mut rows = Vec::new();
    // 5 coral, 5 neither, 8 city (including unordered w). Check both zero
    // signs, subnormal edges, the immediate neighbours of 0.5 and NaN payloads.
    let tags = [
        0xbf800000, 0x80000001, 0xff800000, 0x80800000, 0xbf000000, 0, 0x80000000, 1, 0x3effffff,
        0x3e800000, 0x3f000000, 0x3f000001, 0x47800000, 0x4b7fffff, 0x7f800000, 0x7fc00001,
        0xffc00002, 0x7f800001,
    ];
    for w in tags {
        rows.push([0., 1., 0.25, f32::from_bits(w)]);
    }
    for lane in 0..3 {
        for word in [0x7fc00001, 0x7fc00002, 0xff800001] {
            let mut r = rows[5];
            r[lane] = f32::from_bits(word);
            rows.push(r);
        }
    }
    rows.push([-0., 1., 0.25, 0.]);
    rows.rotate_left(7);
    rows.extend_from_within(..);
    check(&rows, 1, Ok((28, 560, 5, 20)));
    let nan = f32::from_bits(0x7fc00001);
    assert!(!(nan < 0.5) && !(nan >= 0.5));
    println!("PASS negative control: unordered w fails proposed >=0.5 city gate but survives original <0.5 rejection");
}

fn edits() {
    let a = [0., 1., 0.5, 65536.];
    let b = [0., 1., 0.5, -1.];
    let c = [0., 1., 0.5, 0.];
    let shared = [a, b, a, c];
    let old = Table::build(Mode::Palette, frame(4, 2), &shared).unwrap();
    check(&shared, 2, Ok((3, 56, 1, 2)));
    check(&[c, b, c, c], 3, Ok((2, 40, 1, 2))); // change both users, unchanged length
    check(&[b, a, c], 4, Ok((3, 54, 1, 2))); // remove first face and shift IDs
    check(&[b, a, c, a], 5, Ok((3, 56, 1, 2))); // reinsert/move
    check(&shared, 6, Ok((3, 56, 1, 2))); // undo with new publication
    assert_eq!(old.lookup(frame(4, 6), 0), Err(Reject::Stale));
    assert_eq!(
        old.lookup(frame(4, 2), 0).unwrap().bits,
        a.map(f32::to_bits)
    );
    check(&[a; 64], 7, Ok((1, 144, 0, 0)));
    let s = frame(4, 8);
    for bad in [
        frame(4, 0),
        frame(3, 8),
        frame((1 << 24) + 1, 8),
        Snapshot { session: 0, ..s },
        Snapshot {
            publication: [0; 32],
            ..s
        },
    ] {
        assert!(matches!(
            Table::build(Mode::Palette, bad, &shared),
            Err(Reject::InvalidSnapshot)
        ));
    }
    assert!(matches!(
        Table::build(Mode::Palette, frame(0, 1), &[]),
        Err(Reject::InvalidSnapshot)
    ));
}

fn capacity() {
    // Unique RGB words with the same rock tag cannot be merged.
    let mut rows: Vec<_> = (0..MAX_UNIQUE).map(|i| [i as f32, 0., 0., 0.]).collect();
    rows.push(rows[0]);
    check(&rows, 8, Ok((65534, 1179614, 0, 65534)));
    rows.push([65534., 0., 0., 0.]);
    rows.push([1., 0., 0., -1.]);
    rows.push([0., 0., 0., 65536.]);
    check(&rows, 9, Err(Fallback::TooManyDistinct));
}

fn main() {
    tags();
    edits();
    capacity();
}
