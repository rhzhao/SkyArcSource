//! B6/r17, in the crate: contracts and validity of the three scenes, and the real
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
            let mut moved = 0usize;
            for (a, b) in data.indices.chunks_exact(3).zip(ids.chunks_exact(3)) {
                assert_eq!(a[1..], b[1..]);
                if a[0] == b[0] {
                    continue;
                }
                let (old, new) = (row(a[0]), row(b[0]));
                assert!(b[0] as usize >= first && new[13] == glow::MARK);
                assert!(old[..12] == new[..12] && old[15..20] == new[15..20]);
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

#[test]
fn b6a_scenes_pass_every_contract() {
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
        let text = glow::shade_common(&text, kind, 10.).unwrap();
        assert!(glow::shade_common(&text, kind, 10.).is_none(), "twice");
        assert!(!text.contains("b6_rooms(") && !text.contains("B6_KEYS"));
        assert!(text.contains("room_light(p,n,fp,glass||terminal,terminal,ordinary)*b6_weight(s.paint.w)"));
        let (mut text, proof) = key14::candidate(text.into(), night, hot).unwrap();
        if !night {
            let page = key14::pages(pages::source(&text), true);
            assert!(key14::mirror_contract(&page, Some(false)));
            validate(&page);
        }
        assert!(d1_trees::prepare(&mut text, 4, true, TwilightPolicy::DevFlight(time)).is_some());
        assert!(key14::mirror_contract(&text, night.then_some(true)));
        assert!(key14::owner_after_d1(&text, &proof));
        assert_eq!(text.contains("fn b6a_vs("), !hot);
        validate(&text);
    }
}

#[test]
fn b6a_real_pages_keep_all_geometry() {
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
            let words=glow::common::membership(loader::TABLE,id,spans.len()).unwrap();
            let page=glow::split_bound(&mut rows,&mut ids,&spans,kind,owned,Some((id,&words))).unwrap();
            if id==5 && kind==glow::Kind::Night {
                let a=946027usize*3;
                let b=889832usize*3;
                assert_eq!(data.indices[a],data.indices[b]);
                assert_eq!(ids[a],ids[b]);
                for corner in 0..3 {
                    let pa=ids[a+corner] as usize*24;
                    let pb=ids[b+corner] as usize*24;
                    assert_eq!(&rows[pa..pa+12],&rows[pb..pb+12]);
                }
                let offset=ids[a] as usize*24;
                if rows[offset+13]==glow::MARK {
                    let at=u16::from_le_bytes([rows[offset+12],rows[offset+14]]) as usize;
                    let pair=page.as_ref().unwrap().table.records[at];
                    assert!(matches!(pair&16383,0|382) && matches!(pair>>14,0|482));
                }
            }
            // At Dusk A3T draws all warm panes of page 05.
            assert_eq!(page.is_some(), !owned);
            assert_eq!(rows[..data.vertices.len()], data.vertices[..]);
            let first = page.as_ref().map_or(rows.len() / glow::STRIDE, |p| p.first);
            let row = |i: u32| &rows[i as usize * glow::STRIDE..][..glow::STRIDE];
            let mut moved = 0usize;
            for (a, b) in data.indices.chunks_exact(3).zip(ids.chunks_exact(3)) {
                assert_eq!(a[1..], b[1..]);
                if a[0] == b[0] {
                    continue;
                }
                let (old, new) = (row(a[0]), row(b[0]));
                assert!(b[0] as usize >= first && new[13] == glow::MARK);
                assert!(old[..12] == new[..12] && old[15..20] == new[15..20]);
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
