use audit::{Parent, Proof, Run, Snapshot};
use mirror_parent::{visit, Covered, Epoch, Key, Page, Upload, View};
#[derive(Clone, Copy)]
struct Uniforms {
    vp: [f32; 16],
    inv: [f32; 16],
    eye: [f32; 4],
    origin: [f32; 4],
}
impl Uniforms {
    // ASSEMBLED_MIRROR
}
struct District {
    upload: Upload,
    page: Page,
    tiles: Vec<Tile>,
    flags: Box<[bool]>,
}
fn build(mut m: Mesh, page: usize) -> District {
    m.cluster(0);
    let flags = world::survey::MirrorFlags::new(&m, true).scenery;
    let width = if m.vertices.len() <= 65536 { 2 } else { 4 };
    // CPU object identities only. No Metal resources.
    let upload = Upload {
        page,
        generation: page as u64,
        vertices: 2 * page,
        indices: 2 * page + 1,
        vertex_bytes: m.vertices.len() as u64 * 24,
        index_bytes: m.indices.len() as u64 * width as u64,
        width,
    };
    let table = Page::build(upload, &m.vertices, &m.indices, &m.scenery, &flags).unwrap();
    assert!(Page::build(
        Upload {
            generation: 0,
            ..upload
        },
        &m.vertices,
        &m.indices,
        &m.scenery,
        &flags
    )
    .is_none());
    District {
        upload,
        tiles: m.scenery,
        flags,
        page: table,
    }
}
fn replay(city: &[District]) {
    mirror_parent::adversarial();
    assert_eq!(city.len(), 22);
    let n = city.iter().map(|p| p.tiles.len()).sum::<usize>();
    let dry = city
        .iter()
        .flat_map(|p| p.flags.iter())
        .filter(|&&f| f)
        .count();
    assert_eq!((n, dry), (455, 432));
    let cover = mirror_crop::Cover::new(sky_world::relief::grid());
    let size = mirror_size([1536, 1081]);
    let mut rects = Vec::new();
    let mut report = std::fs::File::create_new("mirror.csv").unwrap();
    writeln!(report,"serial,window,rects,selected_parents,original_runs,triangles,kept_runs,proposed_parents,proposed_draws,proposed_tris,covered_parents,side_parents").unwrap();
    let mut active = 0;
    for (window, first) in [("port", 247), ("dome", 319)] {
        let mut sums = [0usize; 8];
        for serial in first..first + 30 {
            let s = at((serial as f32 - 61.) / 30.);
            let (eye, vp) = camera(s, 2853. / 2007.);
            let absolute = s.p + eye;
            let rev = Uniforms {
                vp: vp.to_cols_array(),
                inv: [0.; 16],
                origin: s.p.extend(0.).to_array(),
                eye: eye.extend(0.).to_array(),
            }
            .mirror();
            let sides = planes(Mat4::from_cols_array(&rev.vp));
            let cutoff = f32::INFINITY;
            // SELECTION
            let _rows = cover.mask(vp, eye, absolute, false, false, size, cutoff, &mut rects);
            let epoch = Epoch {
                serial,
                scene: 1,
                terrain: 1,
                water: 1,
                light: 1,
                material: 1,
            };
            let context = || Covered {
                epoch,
                cover_inputs: [1, 1],
                rev: rev.vp,
                origin: rev.origin,
                local_eye: eye,
                size,
                cutoff,
                encoded: &rects,
                all_groups: true,
                mask_enabled: true,
            };
            let (original_stamp, view) = v3::v1::snapshot(context()).unwrap();
            let mut ledger = v3::v1::Ledger::default();
            assert!(View::new(Covered {
                origin: s.p.extend(0.).to_array(),
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                all_groups: false,
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                cover_inputs: [1, 2],
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                mask_enabled: false,
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                encoded: &[],
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                rev: [f32::NAN; 16],
                ..context()
            })
            .is_none());
            let (mut parents, mut original, mut skips, mut kept) =
                (Vec::new(), Vec::new(), Vec::new(), Vec::new());
            let mut covered = 0;
            for d in city {
                let key = d.upload;
                let run = |dry, ix| Run {
                    page: key.page,
                    upload: key.generation,
                    dry,
                    ix,
                };
                let selected = |t: &Tile| visible(&sides, t) && range(t, 0.18);
                let parent = |tile: usize| Parent {
                    tile,
                    draw: run(d.flags[tile], d.tiles[tile].far.clone()),
                };
                parents.extend(
                    d.tiles
                        .iter()
                        .enumerate()
                        .filter(|(_, t)| selected(t))
                        .map(|(i, _)| parent(i)),
                );
                let mut a = Vec::new();
                world::survey::mirror_runs(&d.tiles, &d.flags, selected, |dry, ix| {
                    a.push(run(dry, ix))
                });
                for k in [Key::default(), Key::Observe, Key::WholeRuns] {
                    let mut calls = Vec::new();
                    visit(&d.page, key, &d.tiles, &d.flags, &view, epoch, k, |draw| {
                        if k != Key::WholeRuns {
                            assert!(draw.submit);
                        }
                        if k == Key::Full {
                            assert!(!draw.proposal);
                        }
                        if key.page == 3 {
                            assert!(!draw.proposal);
                        }
                        calls.push(run(draw.dry, draw.ix.clone()));
                        if k == Key::Observe {
                            ledger
                                .observe(key, &d.tiles, &d.flags, draw.clone())
                                .unwrap();
                        }
                        if k == Key::Observe && draw.proposal {
                            covered += draw.covered;
                            skips.extend(draw.parents.map(parent));
                        }
                        if k == Key::WholeRuns && draw.submit {
                            kept.push(run(draw.dry, draw.ix));
                        }
                    })
                    .unwrap();
                    assert_eq!(a, calls, "range, order or mode drift");
                }
                original.extend(a);
                let bad = |u, epoch, flags: &[bool]| {
                    assert!(visit(
                        &d.page,
                        u,
                        &d.tiles,
                        flags,
                        &view,
                        epoch,
                        Key::WholeRuns,
                        |_| panic!("emitted stale draw")
                    )
                    .is_err());
                };
                bad(Upload { vertices: 0, ..key }, epoch, &d.flags);
                bad(
                    Upload {
                        generation: 0,
                        ..key
                    },
                    epoch,
                    &d.flags,
                );
                bad(
                    key,
                    Epoch {
                        serial: serial + 1,
                        ..epoch
                    },
                    &d.flags,
                );
                bad(
                    key,
                    Epoch {
                        material: 2,
                        ..epoch
                    },
                    &d.flags,
                );
                let mut flags = d.flags.clone();
                flags[0] = !flags[0];
                bad(key, epoch, &flags);
            }
            let triangles = |runs: &[Run]| runs.iter().map(|r| r.ix.len() / 3).sum::<usize>();
            let total = triangles(&original);
            let cut = total - triangles(&kept);
            let groups = original.len() - kept.len();
            assert_eq!(
                cut,
                skips.iter().map(|p| p.draw.ix.len() / 3).sum::<usize>()
            );
            writeln!(
                report,
                "{serial},{window},{},{},{},{total},{},{},{groups},{cut},{covered},{}",
                rects.len(),
                parents.len(),
                original.len(),
                kept.len(),
                skips.len(),
                skips.len() - covered
            )
            .unwrap();
            for (x, count) in sums.iter_mut().zip([
                original.len(),
                total,
                kept.len(),
                groups,
                skips.len(),
                cut,
                covered,
                skips.len() - covered,
            ]) {
                *x += count;
            }
            if !skips.is_empty() {
                active += 1;
                let stamp = Snapshot {
                    serial,
                    content: 1,
                    material: 1,
                    lighting: 1,
                    cover_generation: 1,
                    water: 1,
                    eye: eye.to_array().map(f32::to_bits),
                    cutoff: cutoff.to_bits(),
                    size,
                    reflected_vp: rev.vp.map(f32::to_bits),
                    origin: rev.origin.map(f32::to_bits),
                    rects: rects.iter().map(|r| r.map(f32::to_bits)).collect(),
                    mask_active: true,
                };
                // V3 order/coverage preflight only. No synthetic sample or image proof.
                assert_eq!(stamp, original_stamp);
                ledger
                    .join(&original, &kept, stamp.clone(), &original_stamp)
                    .unwrap();
                Proof::new(stamp, parents, &original, &skips, &kept).unwrap();
            } else {
                assert_eq!(kept, original);
            }
        }
        println!("{window} 30 poses A_draws={} A_tris={} kept_draws={} proposed_draws={} proposed_parents={} proposed_tris={} covered={} sides={}",
        sums[0],sums[1],sums[2],sums[3],sums[4],sums[5],sums[6],sums[7]);
    }
    println!("mirror static compact 455 parents / 432 dry, same order, stale input rejection on 60 poses, {active} frames with proposed whole runs accepted by V3 CPU plan checker");
}
