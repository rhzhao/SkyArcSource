use super::*;
fn view(height: f32, pitch: f32, roll: f32, size: [u32; 2]) -> View {
    let (s, c) = pitch.to_radians().sin_cos();
    let (sr, cr) = roll.to_radians().sin_cos();
    let forward = Vec3::new(0., -s, -c);
    let up = Vec3::new(sr, c * cr, -s * cr);
    let local = -forward * 30.5;
    let origin = Vec3::new(-24., height, 100.) - local;
    let vp = Mat4::perspective_infinite_reverse_rh(
        39f32.to_radians(),
        size[0] as f32 / size[1] as f32,
        0.55,
    ) * Mat4::look_at_rh(local, Vec3::ZERO, up);
    let reflection = vp
        * (Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.)));
    View {
        origin,
        local,
        vp,
        reflection,
        size,
        strong: false,
        night: false,
    }
}
fn coast(wet: impl Fn(f32, f32) -> bool) -> Banks {
    let mut unknown = vec![0; P * P];
    for j in 0..S {
        let mut n = 0;
        for i in 0..S {
            n += u32::from(wet(
                i as f32 * CELL - HALF + 16.,
                j as f32 * CELL - HALF + 16.,
            ));
            unknown[(j + 1) * P + i + 1] = unknown[j * P + i + 1] + n;
        }
    }
    Banks {
        unknown,
        peak: vec![10.; S * S],
    }
}
#[test]
fn switches_sources_and_camera_fallback() {
    assert_eq!(parse("0"), None);
    assert_eq!(parse("unknown"), None);
    assert_eq!(parse("1"), Some(Mode::Both));
    assert_eq!(parse("geo"), Some(Mode::Geometry));
    let scene = super::super::scene_source();
    assert!(supports(&scene));
    assert!(!supports(&scene.replace("chop*.065", "chop*.565")));
    assert!(!supports(
        &(scene.to_string() + " textureSampleLevel(reflected,repeat_samp,uv,0.)")
    ));
    let good = view(240., 15., 40., [1536, 1081]);
    assert!(rays(&good).is_some());
    for damage in [0, 1, 2, 3, 4, 5] {
        let mut v = good;
        match damage {
            0 => v.origin.y = f32::NAN,
            1 => v.local.x += 1.,
            2 => v.reflection = v.vp,
            3 => v.size = [0, 1],
            4 => v.vp.w_axis.w += 1.,
            _ => v.origin.y = 0.,
        }
        assert!(rays(&v).is_none());
    }
    assert!(rays(&view(9., 0., 0., [1536, 1081])).is_none());
}
#[test]
fn repeat_wrap_and_deliberately_broken_clamp() {
    let mut c = Coverage::default();
    c.mark(Vec2::splat(0.99), Vec2::splat(1.1), Vec2::splat(0.005));
    let top_left = Vec2::splat(0.0005);
    assert!(c.visible(top_left, top_left));
    let mut broken = c.clone();
    broken.0[0] = 0;
    assert!(!broken.visible(top_left, top_left));
    assert!(c.visible(Vec2::new(0.999, 0.001), Vec2::new(0.999, 0.001)));
    assert!(!c.visible(Vec2::splat(0.5), Vec2::splat(0.5)));
}
#[test]
fn dry_shore_narrow_channel_and_far_tower() {
    let v = view(400., 15., 0., [1536, 1081]);
    let b = Box3 {
        center: Vec3::new(-24., 53., -1400.),
        half: Vec3::new(5., 47., 5.),
    };
    let all = coast(|_, _| false);
    let dry = Pass::make(Mode::Both, &v, Some(&all)).unwrap();
    let channel = coast(|_, z| (z + 1264.).abs() < 1.);
    let wet = Pass::make(Mode::Both, &v, Some(&channel)).unwrap();
    let ocean = Pass::make(Mode::OpenWater, &v, None).unwrap();
    assert!(!dry.visible(b));
    assert!(wet.visible(b) && ocean.visible(b));
    // Main-view off-screen geometry can be important in the reflected view.
    let tall = Box3 {
        center: Vec3::new(-24., 2000., -12300.),
        half: Vec3::splat(10.),
    };
    let q = v.vp * (tall.center - v.origin).extend(1.);
    assert!(q.y > q.w);
    assert!(ocean.visible(tall));
    let crossing = Box3 {
        center: v.origin + v.local,
        half: Vec3::splat(900.),
    };
    assert!(dry.visible(crossing));
    let mut unsafe_cover = all;
    unsafe_cover.peak.fill(f32::INFINITY);
    assert!(Pass::make(Mode::Both, &v, Some(&unsafe_cover))
        .unwrap()
        .visible(b));
    assert!(wet.city(&Bounds::default()));
    let audit = Pass::make(Mode::Audit, &v, Some(&unsafe_cover)).unwrap();
    assert!(audit.keep(Some(tall), 0));
}
#[test]
fn scissors_and_skip_branches_trigger() {
    let mut closed = 0;
    let mut clipped = 0;
    let mut full = 0;
    for pitch in [-72., -10., 0., 12., 45., 84.] {
        let v = view(200., pitch, 0., [1536, 1081]);
        let p = Pass::make(Mode::Both, &v, None).unwrap();
        let mut area = 0;
        assert!(p.sky(|[x, y, w, h]| {
            assert!(w > 0 && h > 0 && x + w <= 768 && y + h <= 541);
            area += w * h;
        }));
        match area {
            0 => closed += 1,
            n if n == 768 * 541 => full += 1,
            _ => clipped += 1,
        }
        let a = Pass::make(Mode::Geometry, &v, None).unwrap();
        assert!(!a.sky(|_| panic!()));
    }
    assert!(closed > 0 && clipped > 0 && full > 0);
    eprintln!("E2 geometric cases: sky closed={closed} clipped={clipped} full={full}");
}
// Forward construction independent of interval inversion: take a point on
// the sea, project with VP, traverse the four signed extremes of wave slopes,
// then the clamp, blur and the corners of the repeated filter footprint.
// These are continuous geometry witnesses, no image is rendered or read.
#[test]
fn moving_camera_keeps_forward_sea_and_reflected_rays() {
    let mut state = 71u32;
    let mut random = || {
        state = state.wrapping_mul(1664525).wrapping_add(1013904223);
        (state >> 8) as f32 / 16777216.
    };
    let mut tests = 0usize;
    let mut wrap = 0;
    let mut witnesses = 0;
    let mut skipped = 0;
    let is_water = |x: f32, z: f32| x + z * 0.15 < 0. || (z + 2000.).abs() < 35.;
    let banks = coast(is_water);
    for n in 0..120 {
        let height = [11., 21., 160., 440., 900.][n % 5];
        let pitch = -21. + random() * 80.;
        let roll = 180. - n as f32 * 3.;
        let size = [[1536, 1081], [2880, 2017], [768, 512]][(n / 5) % 3];
        let mut v = view(height, pitch, roll, size);
        v.strong = n % 4 == 2;
        v.night = n % 4 == 3;
        let p = Pass::make(Mode::Both, &v, Some(&banks)).unwrap();
        let mut rects = vec![];
        p.region.scissors(p.dim, |r| rects.push(r));
        let dim = Vec2::from_array(p.dim.map(|q| q as f32));
        for _ in 0..360 {
            let range = 40. + random().powi(2) * 30000.;
            let angle = (random() - 0.5) * 1.8;
            let h = if range < 1008. {
                (random() * 2. - 1.) * if v.strong { 3.34 } else { 2.42 }
            } else {
                0.
            };
            let eye = v.origin + v.local;
            let point = Vec3::new(eye.x + range * angle.sin(), h, eye.z - range * angle.cos());
            let cell = |x: f32| (x / 32.).floor() * 32. + 16.;
            if point.x.abs().max(point.z.abs()) < HALF && !is_water(cell(point.x), cell(point.z)) {
                continue;
            }
            let clip = v.vp * (point - v.origin).extend(1.);
            if clip.w < 0.55 || clip.x.abs().max(clip.y.abs()) > clip.w {
                continue;
            }
            let uv = Vec2::new(clip.x, -clip.y) * (0.5 / clip.w) + 0.5;
            let d = point.distance(eye);
            let shift = ripple(d, v.strong);
            for sx in [-1., 1.] {
                for sy in [-1., 1.] {
                    let b = shift * Vec2::new(sx, sy);
                    let w = Vec3::new(b.x, 0., b.y);
                    let a = if v.night {
                        b * 0.065
                    } else {
                        Vec2::new(
                            w.dot(v.vp.row(0).truncate()) * 0.079,
                            w.dot(v.vp.row(1).truncate()) * 0.134 + h * 0.009,
                        )
                    };
                    let q = (uv + a).clamp(Vec2::splat(0.002), Vec2::splat(0.998));
                    for t in [-1., 0., 1.] {
                        let smear = if v.night {
                            Vec2::ZERO
                        } else {
                            Vec2::new(0.0005, 0.00355) * t
                        };
                        for edge in [
                            Vec2::ONE,
                            Vec2::NEG_ONE,
                            Vec2::new(-1., 1.),
                            Vec2::new(1., -1.),
                        ] {
                            let raw = q + smear + edge / dim;
                            let r = raw - raw.floor();
                            wrap += usize::from(raw != r);
                            let mark = r * dim;
                            assert!(rects.iter().any(|&[x, y, w, h]| mark.x >= x as f32
                                && mark.x < (x + w) as f32
                                && mark.y >= y as f32
                                && mark.y < (y + h) as f32));
                            tests += 1;
                            let ray = (r * 2. - 1.) * Vec2::new(1., -1.);
                            let local = v.reflection.inverse()
                                * glam::Vec4::new(ray.x, ray.y, 0.55 / d, 1.);
                            let b = Box3 {
                                center: v.origin + local.truncate() / local.w,
                                half: Vec3::splat(1.),
                            };
                            assert!(p.visible(b));
                            witnesses += 1;
                        }
                    }
                }
            }
        }
        let other = Box3 {
            center: Vec3::new(750., 10., -350.),
            half: Vec3::splat(2.),
        };
        skipped += usize::from(!p.visible(other));
    }
    eprintln!(
        "E2 forward checks {tests}, repeat {wrap}, retained objects {witnesses}, outside {skipped}"
    );
    assert!(tests > 10000 && wrap > 0 && skipped > 0);
}

#[test]
fn r2_dynamic_bands_never_shrink_a_marked_rectangle() {
    let mut seed = 0x27186335u64;
    let mut joins = 0;
    let mut narrow = 0;
    for n in 0..144 {
        let mut c = Coverage::default();
        for row in &mut c.0 {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
            *row = match n % 4 {
                0 => 1u64 << (seed >> 58),
                1 if seed & 4 != 0 => 0,
                1 => seed,
                2 => bits((seed as usize) % 17, 47 + (seed as usize) % 17),
                _ => {
                    if seed & 16 == 0 {
                        0
                    } else {
                        1u64 << 63
                    }
                }
            };
        }
        let [w, h] = [[768, 541], [951, 669], [384, 256]][n % 3];
        let mut rects = vec![];
        c.bands([w, h], |r| rects.push(r));
        assert!(rects.len() <= 8);
        joins += usize::from(rects.len() == 8);
        for (j, row) in c.0.iter().copied().enumerate() {
            if row == 0 {
                continue;
            }
            let l = row.trailing_zeros() * w / COLS as u32;
            let r = ((COLS as u32 - row.leading_zeros()) * w).div_ceil(COLS as u32);
            let t = j as u32 * h / ROWS as u32;
            let b = ((j as u32 + 1) * h).div_ceil(ROWS as u32);
            assert!(rects
                .iter()
                .any(|&[x, y, a, z]| x <= l && x + a >= r && y <= t && y + z >= b));
            narrow += usize::from(r - l <= w / 32);
        }
    }
    assert!(joins > 50 && narrow > 1000);
    eprintln!("E2 r2 bands: eight-band limit hit {joins}, narrow intervals {narrow}");
}

#[test]
fn r2_facade_sector_and_stale_range_fallback() {
    let v = view(400., 15., 0., [1536, 1081]);
    let ground = coast(|_, _| false);
    let p = Pass::make(Mode::Tight, &v, Some(&ground)).unwrap();
    let first = Box3 {
        center: Vec3::new(-24., 53., -1400.),
        half: Vec3::splat(2.),
    };
    let page = Box3 {
        center: v.origin + v.local,
        half: Vec3::splat(800.),
    };
    let mut bounds = Bounds {
        facade: Some(page),
        ranges: vec![Some((3, 6, first))],
    };
    assert!(p.city(&bounds));
    assert!(!test_sector(&p, &bounds, 0, 3..6));
    assert!(test_sector(&p, &bounds, 1, 3..6));
    assert!(test_sector(&p, &bounds, 0, 6..9));
    bounds.facade = None;
    assert!(test_sector(&p, &bounds, 0, 3..6));
}

fn test_sector(p: &Pass, b: &Bounds, id: usize, far: std::ops::Range<u32>) -> bool {
    let t = Tile {
        id,
        far,
        center: Vec3::ZERO,
        radius: 1.,
        reach: f32::INFINITY,
    };
    p.sector(b, &t)
}
