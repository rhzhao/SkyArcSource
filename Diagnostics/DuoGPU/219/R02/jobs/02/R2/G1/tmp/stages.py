from pathlib import Path
p=Path('patch.py')
s=p.read_text()
extra="""        ('scene.rs','        if !map && direct {','''        let gp219_pass = t.gp219.as_ref().filter(|gp| measured && gp.requested.get());
        if !map && direct {'''),
        ('scene.rs','            if let Some(solar) = &pipes.solar {','''            if let (Some(gp), Some((_, trace))) = (gp219_pass, hardware) {
                gp.observe_pass(cmd, trace, &u, false);
            }
            if let Some(solar) = &pipes.solar {'''),
        ('scene.rs','            self.bind(e, &rev, t);','''            self.bind(e, &rev, t);
            if let (Some(gp), Some((_, trace))) = (gp219_pass, hardware) {
                gp.observe_pass(cmd, trace, &rev, true);
            }'''),
        ('scene.rs','                self.leaves = Some(key);','''                if t.gp219.is_some() {
                    self.gp219_leaf = self.gp219_leaf_inputs(&key);
                }
                self.leaves = Some(key);'''),
"""
s=s.replace("        ('scene.rs','    night_town: Option<RenderPipelineState>,',",extra+"        ('scene.rs','    night_town: Option<RenderPipelineState>,',")
s=s.replace("    gp219_world: [u32; 5],", "    gp219_leaf: Option<Box<serde_json::Value>>,\n    gp219_world: [u32; 5],")
s=s.replace("            gp219_world,\n            inputs,", "            gp219_world,\n            gp219_leaf: None,\n            inputs,")
s=s.replace("'''    fn gp219_snapshot(", """'''    fn gp219_leaf_inputs(&self, key: &LeafKey) -> Option<Box<serde_json::Value>> {
        let mut casters = Vec::new();
        for tile in &self.land.tiles {
            if key.contains(tile.id) {
                casters.push((tile.id, self.stream.active.get(&tile.id)?.gp219_input));
            }
        }
        Some(Box::new(serde_json::json!({
            "center": key.center.map(f32::to_bits), "clear": key.clear,
            "specialized": key.specialized, "trees": self.gp219_world[1], "casters": casters
        })))
    }

    fn gp219_snapshot(""")
s=s.replace("""        if lib != selected { return None; }
        Some(serde_json::json!({""","""        if lib != selected { return None; }
        let leaves = if time.direct_sun() {
            let key = self.leaves.as_ref()?;
            let current = self.gp219_leaf_inputs(key)?;
            if key.time != time || key.center != u.leaf_center || key.specialized != daylight ||
                key.clear != clear || self.gp219_leaf.as_ref()? != &current { return None; }
            Some(current)
        } else { None };
        Some(serde_json::json!({
            "foliage": leaves,""")
s=s.replace('gp.confirm(cmd, self.gp219_snapshot(&u, v, mixed), &self.poses, n);',
          'gp.confirm(cmd, self.gp219_snapshot(&u, v, mixed), &self.poses, n, &u, direct);')
p.write_text(s)
p=Path('gp219.rs')
s=p.read_text()
s=s.replace('    command: Cell<usize>,','''    command: Cell<usize>,
    shadow: Cell<Option<Value>>,
    mirror: Cell<Option<Value>>,''')
s=s.replace('            command: Cell::new(0),','''            command: Cell::new(0),
            shadow: Cell::new(None),
            mirror: Cell::new(None),''')
s=s.replace('        self.requested.set(capture);','''        self.requested.set(capture);
        self.shadow.set(None);
        self.mirror.set(None);''')
s=s.replace('    pub(super) fn confirm(','''    pub(super) fn observe_pass(&self, cmd: &CommandBufferRef, trace: &super::trace::Trace,
                               globals: &super::frame::Uniforms, mirror: bool) {
        let slot = if mirror { &self.mirror } else { &self.shadow };
        if self.command.get() != cmd as *const CommandBufferRef as usize || slot.take().is_some() {
            self.command.set(0);
            return;
        }
        if let Some(trace) = trace.gp219_stamp.as_deref() {
            let words: &[u32] = bytemuck::cast_slice(std::slice::from_ref(globals));
            slot.set(Some(json!({"generation":trace["generation"], "globals": words})));
        }
    }

    pub(super) fn confirm(''')
s=s.replace('''        n: u64,
    ) {''','''        n: u64,
        u: &super::frame::Uniforms,
        direct: bool,
    ) {''')
s=s.replace('        stamp["traffic"] = json!', '''        let shadow = self.shadow.take();
        let mirror = self.mirror.take();
        if direct != shadow.is_some() || stamp["planar"] != mirror.is_some() { return; }
        if let Some(tap) = &shadow {
            if tap["generation"] != stamp["trace"]["generation"] || tap["globals"] != stamp["globals"] {
                return;
            }
        }
        if let Some(tap) = &mirror {
            let reflected = u.mirror();
            let bits: &[u32] = bytemuck::cast_slice(std::slice::from_ref(&reflected));
            if tap["generation"] != stamp["trace"]["generation"] || tap["globals"] != json!(bits) {
                return;
            }
        }
        stamp["shadow"] = json!(shadow);
        stamp["mirror"] = json!(mirror);
        stamp["traffic"] = json!''')
p.write_text(s)
