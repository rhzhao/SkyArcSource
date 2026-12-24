def sub(path, pairs):
    s=open(path).read()
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:80])
        s=s.replace(a,b)
    open(path,'w').write(s)
E='engine/graphics/src/apple/'
sub(E+'lod01.metal',[
('''static float relaxed(uint k, float gain) {
''','''static float relaxed(uint k, float gain) {
    // Tolerance zero, the source itself, has no next step. Begin far below
    // a pixel of any view: one pixel is a gain of 500 to 3000.
    gain = min(gain, 2e4);
'''),
])
sub(E+'lod01_gpu.rs',[
('''    /// Every draw must end on a cluster boundary inside the limit.
''','''    /// The indices of the last frame. After it has retired.
    pub fn chosen(&self, mirror: bool, count: u32) -> Vec<u32> {
        assert!(count <= CAPACITY);
        // SAFETY: in bounds, no command buffer is running.
        unsafe { std::slice::from_raw_parts(self.indices(mirror), count as usize) }.to_vec()
    }
    /// Every draw must begin where its page does, end on a cluster boundary
    /// inside the limit, and show it once.
'''),
('''        let (draws, offset) = unsafe {
            (std::slice::from_raw_parts(t.draw.contents().cast::<[u32; 5]>(), n),
             std::slice::from_raw_parts(t.offset.contents().cast::<u32>(), self.n.get() as usize + 1))
        };
        let good = draws.iter().all(|d| d[0] == 0 || (d[2] + d[0] <= self.limit.get() && offset.binary_search(&(d[2] + d[0])).is_ok()));
''','''        let (draws, offset, bucket) = unsafe {
            (std::slice::from_raw_parts(t.draw.contents().cast::<[u32; 5]>(), n),
             std::slice::from_raw_parts(t.offset.contents().cast::<u32>(), self.n.get() as usize + 1),
             std::slice::from_raw_parts(self.bucket.contents().cast::<u32>(), n + 1))
        };
        let good = draws.iter().zip(bucket.windows(2)).all(|(d, b)| {
            let own = &offset[b[0] as usize..=b[1] as usize];
            let end = d[2] + d[0];
            d[1] == 1 && d[3..] == [0, 0] && (d[0] == 0 || (d[2] == own[0] && end <= self.limit.get() && own.binary_search(&end).is_ok()))
        });
'''),
('''        let (gain, wanted) = unsafe { t.fit.contents().cast::<(f32, u32)>().read() };
        (self.gain[usize::from(mirror)].get() / gain, wanted)
''','''        let [used, wanted] = unsafe { t.fit.contents().cast::<[u32; 2]>().read() };
        let (asked, used) = (self.gain[usize::from(mirror)].get(), f32::from_bits(used));
        (if asked == used { 1. } else { asked / used }, wanted)
'''),
])
sub(E+'lod01_runs.rs',[
('''            assert_eq!(relaxed > 1., wanted > limit);
            if limit < 1_000_000 { continue }
            // Nothing is missing and no step was skipped.
            assert_eq!(count, drawn[k]);
            assert!(wanted <= limit || count as f32 > limit as f32 * 0.9);
            // The same as asking for that tolerance in the first place.
            gpu.limit.set(15_000_000);
            set(Mode::Gpu(relaxed, relaxed, false));
            lab.frame(&mut s, &v, false);
            let direct = gpu.fit(mirror).1;
            assert!(direct.abs_diff(count) <= count / 1000, "{direct} {count}");
            gpu.limit.set(limit);
            set(Mode::Gpu(1., 1., false));
            lab.frame(&mut s, &v, false);
        }
    }
}''','''            assert_eq!(relaxed > 1., wanted > limit);
            if limit < 1_000_000 {
                // Clusters hold at most 384 indices, so little room is wasted.
                assert!(limit < 1000 || count + 384 > limit);
                continue;
            }
            assert_eq!(count, drawn[k], "nothing is missing");
            let mine = gpu.chosen(mirror, count);
            // The same as asking for that tolerance in the first place, but
            // for clusters right on the edge, and one step less was too much.
            gpu.limit.set(15_000_000);
            let mut ask = |t: f32| { set(Mode::Gpu(t, t, false)); lab.frame(&mut s, &v, false); gpu.fit(mirror).1 };
            assert!(relaxed == 1. || ask(relaxed / 1.0499) > limit);
            let n = ask(relaxed);
            assert!(n.abs_diff(count) <= count / 1000, "{n} {count}");
            if n == count { assert!(gpu.chosen(mirror, count) == mine); }
            gpu.limit.set(limit);
            set(Mode::Gpu(1., 1., false));
            lab.frame(&mut s, &v, false);
        }
    }
    // Shapes follow the tolerance that was used, not the one asked for.
    let mut picture = |limit: u32, t: f32| {
        gpu.limit.set(limit);
        set(Mode::Gpu(t, t, true));
        let shot = lab.frame(&mut s, &v, true).2;
        (shot, gpu.fit(false).0)
    };
    let (small, relaxed) = picture(6_000_001, 1.);
    assert!(relaxed > 1.);
    let (direct, _) = picture(15_000_000, relaxed);
    let (plain, _) = picture(15_000_000, 1.);
    // The mirror had room and kept its own tolerance, so compare with both.
    let far = |a: &[u8], b: &[u8]| a.iter().zip(b).filter(|(a, b)| a.abs_diff(**b) > 2).count();
    let (near, other) = (far(&small, &direct), far(&small, &plain));
    eprintln!("OVERFLOW shapes: {near} bytes from the same tolerance, {other} from the one asked for");
    assert!(near * 4 < other);
    // The source itself does not fit either, and still nothing is missing.
    set(Mode::Gpu(0., 0., false));
    lab.frame(&mut s, &v, false);
    let (whole, count) = gpu.draws_are_whole(false);
    let (_, wanted) = gpu.fit(false);
    eprintln!("OVERFLOW source: drawn {count} of {wanted}");
    assert!(whole && wanted > 15_000_000 && count == tally(true)[0].triangles as u32 * 3);
}'''),
('''    fn learn(&mut self, triangles: u64) {
        if let Some((g, _)) = &mut self.auto { g.update(triangles); }
    }''','''    /// What was asked for, not what fitted into the buffer: otherwise it
    /// would ask for more and more.
    fn learn(&mut self) {
        if let Some((g, _)) = &mut self.auto {
            g.update(STATE.with(|s| s.borrow().gpu.as_ref().unwrap().fit(false).1) as u64 / 3);
        }
    }'''),
('''arms[a].learn(m.triangles);''','''arms[a].learn();'''),
])
