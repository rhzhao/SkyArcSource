// Subset of archived 220 full-length V-A samples. Independent of V-B and
// of the synthetic view. These rows never feed a renderer or a later frame.
use super::{blocks219::*, world::Tile};
use glam::{Mat4, Quat, Vec3, Vec4};

#[derive(Clone, Copy)]
pub struct Pose {
    p: Vec3,
    v: Vec3,
    q: Quat,
    bank: f32,
    yaw: f32,
    pitch: f32,
}
include!("flight.rs");

pub fn audit(table: &Table, key: Key, tiles: &[Tile], runs: &[Run], len: u32) {
    let page = key.page;
    for period in 0..2 {
        for serial in [1, 261, 325, 565, 652] {
            let p = at((serial as f32 - 61.) / 30.);
            let (eye, vp) = camera(p, 2853. / 2007.);
            let clip = planes(vp);
            let selected: Vec<_> = tiles
                .iter()
                .map(|t| {
                    let c = t.center - p.p;
                    clip.iter().all(|s| s.dot(c.extend(1.)) >= -t.radius)
                        && t.center.distance_squared(p.p + eye) <= (t.reach + t.radius).powi(2)
                })
                .collect();
            let text = std::fs::read_to_string(format!("{period}-{serial}-{page}.rows")).unwrap();
            let mut lines = text.lines().map(|l| {
                l.split_whitespace()
                    .map(|v| v.parse::<u64>().unwrap())
                    .collect::<Vec<_>>()
            });
            let span = lines.next().unwrap();
            assert_eq!(span.len(), 3);
            let header = lines.next().unwrap();
            assert_eq!(
                header,
                [
                    key.generation,
                    tiles.len() as u64,
                    len as u64,
                    key.widths[1] as u64,
                    key.widths[0] as u64,
                    selected.iter().filter(|&&s| s).count() as u64
                ]
            );
            // Synthetic offline identifier over a checked receipt and page.
            let stamp = [220, period + 1, serial, page];
            let controls = std::fs::read_to_string(format!("{period}-{serial}.groups")).unwrap();
            let batches: Vec<_> = controls
                .lines()
                .map(|l| {
                    let a: Vec<usize> = l.split_whitespace().map(|n| n.parse().unwrap()).collect();
                    assert_eq!(a.len(), 7);
                    assert_eq!(a[..2], [period as usize, serial as usize]);
                    Batch {
                        stamp,
                        group: a[2],
                        first: a[3],
                        len: a[4],
                        indexed: None,
                        ends: [a[5] as u64, a[6] as u64],
                    }
                })
                .collect();
            let mut samples = Vec::new();
            let mut winning = 0;
            let mut next = None;
            for (slot, r) in runs.iter().enumerate().filter(|(_, r)| selected[r.parent]) {
                let v = lines.next().unwrap();
                let parent = &tiles[r.parent].far;
                assert_eq!(v.len(), 11);
                assert_eq!(v[0], u64::from(serial));
                assert_eq!(v[10], key.generation);
                assert_eq!(
                    v[2..8],
                    [
                        page as u64,
                        r.parent as u64,
                        parent.start as u64,
                        parent.end as u64,
                        r.ix.start as u64,
                        (r.ix.end - r.ix.start) as u64
                    ]
                );
                if let Some(n) = next {
                    assert_eq!(v[1], n);
                }
                next = Some(v[1] + 1);
                winning += usize::from(v[9] > 0);
                samples.push(Sample {
                    key,
                    stamp,
                    slot,
                    global: v[1] as usize,
                    ix: r.ix.clone(),
                    count: v[9],
                });
            }
            assert!(lines.next().is_none());
            let frame = Frame {
                key,
                stamp,
                vp: vp.to_cols_array(),
                origin: p.p.extend(0.).to_array(),
                selected: &selected,
                protocol: Protocol::Archive220,
                batches,
                total: span[0] as usize,
                page_span: span[1] as usize..span[2] as usize,
                samples: &samples,
            };
            let control = table.monitor(&frame, true).unwrap();
            assert_eq!((control.marked_triangles, control.marked_blocks), (0, 0));
            let result = table.monitor(&frame, false).unwrap();
            if page == 3 || samples.is_empty() {
                assert_eq!((result.marked_triangles, result.marked_blocks), (0, 0));
            }
            println!("controls period={period} serial={serial} page={page} batches={} global={:?} eligible={} lost={}",frame.batches.len(),frame.page_span,result.eligible_triangles,result.eligible_triangles-result.marked_triangles);
            println!("archive period={period} serial={serial} page={page} slots={} winners={winning} triangles={} marked_blocks={} marked_triangles={}",result.tested,result.selected_triangles,result.marked_blocks,result.marked_triangles);
        }
    }
}
