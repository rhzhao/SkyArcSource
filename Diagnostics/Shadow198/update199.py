from pathlib import Path
p=Path('graphics/src/apple/scene.rs')
s=p.read_text()
s=s[:s.index("fn pass<'a>")]+s[s.index("fn begin_pass<'a>"):]
s=s.replace('    // Held until the first image only. This queue built the immutable scene.', '''    // Held only until the first draw. The loader hands off to the display
    // queue before the first visible frame is encoded.''')
s=s.replace('    // Submit both city layouts with the real projection and viewport. Clearing','''    pub(super) fn display_queue(&mut self, queue: &CommandQueueRef) {
        self.first_city = Some(queue.to_owned());
    }

    // Legacy diagnostic for comparing the partial raster initialization.
    #[cfg(all(test, target_os = "macos"))]
    // Submit both city layouts with the real projection and viewport. Clearing''')
i=s.index('        let time = [', s.index('    pub fn encode('))
j=s.index('        let quad = session.is_some_and',i)
k=s.index('        if let Some(queue) = self.first_city.take()',j)
z=s.index('        let hardware = self',k)
s=s[:i]+'''        let (focus, drift) = v.pose.streaming_focus(v.camera, v.eye);
        self.stream.advance(d, &self.land.tiles, focus, drift, settle);
        self.settle_at = self.stream.pending().then_some((focus, drift));
        // A20 Pro still shows first-use artifacts after a scissored raster
        // pass. Run the actual selected pipelines once with the same surface,
        // tile snapshot and camera. No second advance, clock tick or drawable.
        if let Some(queue) = self.first_city.take() {
            let started = Instant::now();
            let before = queue.new_command_buffer();
            before.set_label("Initialize scene");
            for depth in [&self.shadow, &self.district, &self.foliage] {
                begin_pass(before, "Initialize depth", None, Some(depth), false).end_encoding();
            }
            begin_pass(before, "Initialize reflection", Some(&t.mirror), None, false).end_encoding();
            if let Some(layer) = &t.shock {
                begin_pass(before, "Condensation", Some(layer), None, false).end_encoding();
            }
            self.encode_snapshot(d, before, t, v, session, false);
            before.commit();
            before.wait_until_completed();
            let status = before.status();
            eprintln!("Scene initialization {status:?} {:?}", started.elapsed());
            if status != MTLCommandBufferStatus::Completed {
                self.invalidate_shadows();
                eprintln!("Scene initialization failed, rebuilding shadows");
            }
        }
        self.encode_snapshot(d, cmd, t, v, session, true);
    }

    fn encode_snapshot(
        &mut self,
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        t: &Targets,
        v: &View,
        session: Option<&Session>,
        measured: bool,
    ) {
        let pass = |name: &str, color: Option<&TextureRef>, depth: Option<&TextureRef>| {
            begin_pass(cmd, name, color, depth, measured)
        };
'''+s[i:s.index('        let (focus, drift)',i)]+'''        let (focus, _) = s.streaming_focus(v.camera, eye);
'''+s[j:k]+s[z:]
s=s.replace('pass(cmd, "', 'pass("').replace('pass(\n                cmd,\n','pass(\n')
s=s.replace('begin_pass("Discarded', 'begin_pass(cmd, "Discarded').replace('begin_pass("Condensation", Some(layer), None, false)','begin_pass(cmd, "Condensation", Some(layer), None, false)')
p.write_text(s)
p=Path('graphics/src/apple/render.rs')
s=p.read_text().replace('                Ok(s) => {\n                    self.scene = Some(s);','                Ok(mut s) => {\n                    s.display_queue(&self.q);\n                    self.scene = Some(s);')
p.write_text(s)
p=Path('platform/Apple/build-native.sh')
p.write_text(p.read_text().replace('CFBundleVersion="198"', 'CFBundleVersion="199"'))
