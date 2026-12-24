from pathlib import Path
p=Path('graphics/src/apple/route/nora.rs')
s=p.read_text().replace('429, 492','429, 504').replace('15.5,','15.8,').replace('31.,\n        14.,','31.,\n        13.6,').replace('        9.2,','        10.65,').replace('16.4,\n        [2675., 152.6, -3221.],\n        [241.5, 12., -44.],\n        [3., 24., 1.],\n        0.,\n        6.,','16.8,\n        [2769., 152.6, -3238.],\n        [241., 15., -44.],\n        [2., 33., 1.],\n        0.,\n        7.8,').replace('[3123., 211., -3300.]','[3123., 207., -3300.]').replace('[231., 43., -40.]','[231., 48., -40.]').replace('[-3., 1., 2.]','[-3., 0., 2.]').replace('let heading =','''// Smooth chase heading offset for the harbour and dome, independent
    // of the aircraft velocity vector. No camera cuts at the markers.
    let pan = [0., -3.2, 2.15, 1., 1.5, 2.25, 0., 0.];
    let offset = (pan[i] + ease * (pan[i + 1] - pan[i])) as f32;
    let heading =''').replace('yaw: heading.to_degrees(),','yaw: heading.to_degrees() + offset,').replace('!s.finished() && f.p.distance','!s.is_arc49() && !s.is_quad() && !s.finished() && f.p.distance')
p.write_text(s)
p=Path('graphics/src/apple/trial.rs')
s=p.read_text().replace('''        if self.epoch.is_none() {
            *s = Session::new(10, true);''','''        if self.interrupted { return false; }
        if self.epoch.is_none() {
            *s = Session::new(10, true);''').replace('''        let seconds = if self.photos || self.diagnostic {''','''        let seconds = if self.frames.is_empty() || self.photos || self.diagnostic {''').replace('''            let (tiles, bytes, planar) = self.nora_stats;''','''            if self.frames.is_empty() {
                // Anchor real time at the first successful submission. Exclude
                // pipeline creation, first-city initialization and retry waits.
                let now = Instant::now();
                let start = self.epoch.replace(now).unwrap();
                eprintln!("Nora startup_ms={:.3}", now.duration_since(start).as_secs_f64() * 1000.);
            }
            let (tiles, bytes, planar) = std::mem::take(&mut self.nora_stats);''').replace('eprintln!("Duo counters: {e}");','self.interrupted = true;\n                eprintln!("Duo counters: {e}");')
p.write_text(s)
p=Path('graphics/src/apple/render.rs')
s=p.read_text().replace('t.nora_stats = (n, bytes, scene.planar_encoded);','''t.nora_stats.0 += n;
                t.nora_stats.1 += bytes;
                t.nora_stats.2 = scene.planar_encoded;''').replace('eprintln!("Duo photo error {e}");','t.interrupt();\n                eprintln!("Duo photo error {e}");')
p.write_text(s)
p=Path('platform/Apple/duo-nora.py')
s=p.read_text().replace('429, 492','429, 504').replace('14.3 <= float(r[\'t\']) <= 16.4','SHOTS[2]/30 <= float(r[\'t\']) <= SHOTS[3]/30').replace('        sizes.add(','''        if t['aircraft'] != 'Arc07' or (clock >= 0 and abs(float(t['throttle']) - 0.57) >= .005):
            raise ValueError('Wrong aircraft or throttle')
        sizes.add(''')
p.write_text(s)
