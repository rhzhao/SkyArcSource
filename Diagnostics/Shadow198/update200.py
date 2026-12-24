from pathlib import Path
p=Path('graphics/src/apple/scene.rs')
s=p.read_text()
s=s.replace('    // Held only until the first draw. The loader hands off to the display\n    // queue before the first visible frame is encoded.','    // Held only until the first draw. iOS uses its presentation queue.')
s=s.replace('    pub(super) fn display_queue','    #[cfg(target_os = "ios")]\n    pub(super) fn display_queue')
s=s.replace('    // Legacy diagnostic for comparing the partial raster initialization.\n    #[cfg(all(test, target_os = "macos"))]\n','    #[cfg(target_os = "macos")]\n')
s=s.replace('    pub(super) fn prime_first(', '    pub(super) fn prime_first(')
s=s.replace('        // A20 Pro still shows first-use artifacts after a scissored raster\n        // pass. Run the actual selected pipelines once with the same surface,\n        // tile snapshot and camera. No second advance, clock tick or drawable.', '''        // One submitted initialization per scene. No second stream advance,
        // simulation tick, drawable, presentation or pass counter sample.''')
a=s.index('            for depth in [&self.shadow', s.index('if let Some(queue) = self.first_city'))
b=s.index('            before.commit();',a)
s=s[:a]+'''            // A scissored raster draw leaves first-use differences on A20 Pro.
            // Use exactly the upcoming frame's pipelines, including D/N.
            #[cfg(target_os = "ios")]
            {
'''+''.join('    '+line+'\n' for line in s[a:b].splitlines())+'''            }
            // On Mac the two raster layouts need a separate, clipped draw.
            // Priming with the full RT pass alone reproduced the outliers.
            #[cfg(target_os = "macos")]
            {
                let u = frame::make(v.vp, v.eye, &v.pose, session, t.size, view_time(v), 0, v.camera);
                self.prime_first(before, t, v, &u);
            }
'''+s[b:]
a=s.index('        let time = [',s.index('    fn encode_snapshot('))
b=s.index('        let night = time',a)
s=s[:a]+'''        let time = view_time(v);
'''+s[b:]
s=s.replace('fn planes(vp:', '''fn view_time(v: &View) -> TimeOfDay {
    [
        TimeOfDay::Day,
        TimeOfDay::Dusk,
        TimeOfDay::Sunset,
        TimeOfDay::Night,
    ][v.period as usize]
}
fn planes(vp:''')
p.write_text(s)
p=Path('graphics/src/apple/render.rs')
s=p.read_text().replace('                Ok(mut s) => {\n                    s.display_queue(&self.q);\n                    self.scene = Some(s);','''                Ok(s) => {
                    self.scene = Some(s);
                    #[cfg(target_os = "ios")]
                    if let Some(scene) = &mut self.scene {
                        scene.display_queue(&self.q);
                    }''')
p.write_text(s)
p=Path('platform/Apple/build-native.sh')
p.write_text(p.read_text().replace('CFBundleVersion="199"', 'CFBundleVersion="200"'))
