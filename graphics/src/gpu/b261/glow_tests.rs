//! B6/r18, in the crate: contracts and validity of the three scenes, and the real
//! pages. No GPU, no picture.
use super::super::{a3t, d1_trees, d7_wake, pages, scene_source, TwilightPolicy};
use super::{glow, key14, loader};
use crate::period::TimeOfDay as T;
use crate::world;
use wgpu::naga;

fn validate(text: &str) {
    let module = naga::front::wgsl::parse_str(text).unwrap();
    naga::valid::Validator::new(
        naga::valid::ValidationFlags::all(),
        naga::valid::Capabilities::empty(),
    )
    .validate(&module)
    .unwrap();
}

#[test]
fn b6_scenes_pass_every_contract() {
    for (time, kind) in [
        (T::Dusk, glow::Kind::Dusk),
        (T::Sunset, glow::Kind::Dusk),
        (T::Night, glow::Kind::Night),
    ] {
        let night = time.bake() == world::lighting::Bake::Night;
        let hot = time != T::Night;
        let plain = d7_wake::derived(scene_source());
        let text = if hot {
            a3t::Plan::glow_scene(&plain).unwrap()
        } else {
            plain.into_owned()
        };
        let text = glow::shade(&text, kind, 10.).unwrap();
        assert!(glow::shade(&text, kind, 10.).is_none(), "twice");
        let (mut text, proof) = key14::candidate(text.into(), night, hot).unwrap();
        if !night {
            let page = key14::pages(pages::source(&text), true);
            assert!(key14::mirror_contract(&page, Some(false)));
            validate(&page);
        }
        assert!(d1_trees::prepare(&mut text, 4, true, TwilightPolicy::DevFlight(time)).is_some());
        assert!(key14::mirror_contract(&text, night.then_some(true)));
        assert!(key14::owner_after_d1(&text, &proof));
        assert_eq!(text.contains("fn b6_vs("), !hot);
        validate(&text);
    }
}

/// OT16 r16 on the real page: wherever a face is on both sides of a group with
/// the same corners and look, neither side may be dimmed or turned for that group.
fn shared_faces_are_free(data: &super::Data, spans: &[glow::Span], rows: &[u8], ids: &[u32]) -> usize {
    use std::collections::HashMap;
    let at = |i: u32| &data.vertices[i as usize * glow::STRIDE..][..glow::STRIDE];
    let bits = |s: [f32; 4], e: f32| [s[0], s[1], s[2], s[3], e].map(f32::to_bits);
    let mut both = HashMap::<_, [Vec<usize>; 2]>::new();
    for &(first, count, own, error, up, parent) in spans {
        for t in first as usize..(first + count) as usize {
            let f = &data.indices[3 * t..3 * t + 3];
            let mut q: Vec<&[u8]> = f.iter().map(|&i| &at(i)[..12]).collect();
            q.sort_unstable();
            for (k, s, e, live) in [(0, up, parent, parent < 1e29), (1, own, error, error > 0.)] {
                if live {
                    let key = (bits(s, e), q.concat(), at(f[0])[12..].to_vec());
                    both.entry(key).or_default()[k].push(t);
                }
            }
        }
    }
    let mut seen = 0;
    for [goes, comes] in both.into_values() {
        if goes.len() != comes.len() {
            continue;
        }
        for (k, t) in goes.iter().map(|t| (0, t)).chain(comes.iter().map(|t| (1, t))) {
            let r = &rows[ids[3 * t] as usize * glow::STRIDE..][..glow::STRIDE];
            if r[13] == glow::MARK {
                let word = u16::from_le_bytes([r[20 + 2 * k], r[21 + 2 * k]]);
                assert_eq!(word >> 10, 63, "face {t}");
                // Turn 0 is what tint() leaves above red: the exponent at 64, no sign.
                let v = u32::from_le_bytes([r[16], r[17], r[18], r[19]]);
                let old = at(data.indices[3 * t]);
                assert!(k == 1 || v >> 10 == 64 << 13 || v.to_le_bytes() == old[16..20]);
            }
            seen += 1;
        }
    }
    seen
}
#[test]
fn b6_real_pages_keep_all_geometry() {
    let mut city = world::map_settlements(true, T::Dusk.bake(), Some(127));
    let archive = loader::Archive::open().and_then(|a| a.with_facade(10.)).unwrap();
    let mut id = 0;
    world::kovik::districts(&mut city, |mesh| {
        id += 1;
        if ![2, 5, 14].contains(&id) {
            return;
        }
        let (mut data, mut remap) = archive.load(id, &mesh, true, u64::MAX).unwrap();
        let shared = data.vertices.len() / glow::STRIDE;
        key14::transform(key14::Mode::Pack, id, &mut data, remap.as_deref_mut(), shared).unwrap();
        let spans: Vec<glow::Span> = data
            .clusters
            .iter()
            .map(|q| (q.first, q.count, q.own, q.error, q.parent, q.parent_error))
            .collect();
        for (kind, owned) in [(glow::Kind::Dusk, id == 5), (glow::Kind::Night, false)] {
            let (mut rows, mut ids) = (data.vertices.clone(), data.indices.clone());
            let page = glow::split(&mut rows, &mut ids, &spans, kind, owned).unwrap();
            // At Dusk A3T draws all warm panes of page 05.
            assert_eq!(page.is_some(), !owned);
            assert_eq!(rows[..data.vertices.len()], data.vertices[..]);
            let first = page.as_ref().map_or(rows.len() / glow::STRIDE, |p| p.first);
            let row = |i: u32| &rows[i as usize * glow::STRIDE..][..glow::STRIDE];
            let shared = shared_faces_are_free(&data, &spans, &rows, &ids);
            eprintln!("[B6] page {id:02} {kind:?}: {shared} faces with a twin, none changed");
            let mut moved = 0usize;
            for (a, b) in data.indices.chunks_exact(3).zip(ids.chunks_exact(3)) {
                assert_eq!(a[1..], b[1..]);
                if a[0] == b[0] {
                    continue;
                }
                let (old, new) = (row(a[0]), row(b[0]));
                assert!(b[0] as usize >= first && new[13] == glow::MARK);
                assert!(old[..12] == new[..12] && old[15] == new[15]);
                // At Night the word of red holds the turn as well.
                let red = |r: &[u8]| f32::from_le_bytes([r[16], r[17], r[18], r[19]]);
                if kind == glow::Kind::Dusk {
                    assert_eq!(red(old), red(new));
                } else {
                    let kept = (red(new).to_bits() & 1023) as f32 / 1024.;
                    assert!((red(old) - kept).abs() <= 0.5 / 1024. + 1e-6);
                }
                for at in [20, 22] {
                    let word = |r: &[u8]| u16::from_le_bytes([r[at], r[at + 1]]);
                    assert_eq!(word(old), word(new) & 1023);
                }
                moved += 1;
            }
            let table = page.map(|p| (p.table.records.len(), p.table.groups.len() - 1));
            eprintln!(
                "[B6] page {id:02} {kind:?}: {moved} corners, {} rows, records and groups {table:?}",
                rows.len() / glow::STRIDE - first
            );
            assert_eq!(moved > 0, table.is_some());
        }
    });
    assert_eq!(id, 22);
}
