from pathlib import Path
p=Path("graphics/src/mobile.rs")
s=p.read_text().replace('AtomicU64; 4]', 'AtomicU64; 5]').replace('new(0) }; 4]', 'new(0) }; 5]')
s=s.replace('struct Game {','''struct Game {
    first: bool,
    waiting_tiles: bool,''')
s=s.replace('        self.advance(i, false);','''        self.advance(i, false);
        if self.waiting_tiles {
            // Input has been consumed. Poll without replaying one-shot commands.
            return ArcInfo { status: 3, ..Default::default() };
        }''')
a=s.index('    fn advance(')
b=s.index('        if i.preset >',a)
s=s[:a]+'''    fn controls(i: ArcInput, s: &mut Session, o: &mut Settings, immersive: bool, first: bool) -> bool {
        let key = |k: u32| i.flags & k != 0;
        let previous_camera = o.camera;
'''+s[b:].replace('!self.renderer.needs_terrain()', '!first').replace('        let previous_camera = o.camera;\n','')
a=s.index('        if !immersive\n            && (i.preset')
b=s.index('        s.update(',a)
s=s[:a]+'''        if immersive {
            o.camera = 7;
        }
        !immersive && (first || i.preset > 0 || i.seek > 0 ||
            (o.camera != previous_camera && (o.camera >= 8 || previous_camera >= 8)))
    }

    fn fill_tiles(&mut self) {
        self.waiting_tiles = self.renderer.interactive_tiles(
            &self.gpu, self.session.sample(), self.opt, false
        ) != 0;
    }

    fn advance(&mut self, i: ArcInput, immersive: bool) {
        let jump = Self::controls(i, &mut self.session, &mut self.opt, immersive, self.first);
        self.first = false;
        if jump {
            self.fill_tiles();
            return;
        }
        if i.dt <= 0. { return; }
        let key = |k: u32| i.flags & k != 0;
        let s = &mut self.session;
'''+s[b:]
s=s.replace('fn prepare(gpu: &Gpu, size: [u32; 2], time: TimeOfDay)', '''enum Destination {
    Launch(usize, ArcInput),
    Resume(crate::session::Sample, Settings),
}

fn prepare(gpu: &Gpu, size: [u32; 2], time: TimeOfDay, destination: Destination)''')
s=s.replace('            let _ = tx.send(renderer);','''            let _ = tx.send(renderer);''')
s=s.replace('            let renderer = Renderer::for_period(&offline, size, 1, time);','''            let renderer = Renderer::for_period(&offline, size, 1, time);
            // Session owns a thread-local native handle. Reconstruct the launch
            // pose after the height field is ready, never move the live handle.
            let (pose, settings) = match destination {
                Destination::Resume(pose, settings) => (pose, settings),
                Destination::Launch(demo, input) => {
                    let mut preview = start_scene(demo);
                    let mut settings = Settings { camera: 7, time_of_day: time, ..Default::default() };
                    Game::controls(input, &mut preview, &mut settings, false, true);
                    #[cfg(all(target_os = "ios", target_abi = "sim"))]
                    if std::env::args().any(|a| a == "--capture") {
                        renderer.prime_view(&offline, &preview, settings.camera);
                        let _ = tx.send(renderer);
                        return;
                    }
                    (preview.sample(), settings)
                }
            };
            renderer.interactive_tiles(&offline, pose, settings, true);''')
s=s.replace('        let Ok(pending) = prepare(&gpu, size, time) else { return 0; };\n        opt.time_of_day = time;', '''        opt.time_of_day = time;
        let Ok(pending) = prepare(&gpu, size, time, Destination::Resume(session.sample(), opt)) else { return 0; };''')
s=s.replace('        if self.game.is_some() {\n            return 1;', '''        if let Some(game) = self.game.as_mut() {
            if game.waiting_tiles {
                game.fill_tiles();
                if game.waiting_tiles { return 2; }
            }
            return 1;''').replace('self.game = Some(Game {','self.game = Some(Game {\n                    first: true, waiting_tiles: false,')
s=s.replace('    preset: u32,\n    flags: u32,','    mut initial: ArcInput,')
s=s.replace('        let time = period(flags, TimeOfDay::Day);\n        let Ok(pending) = prepare(&gpu, size, time)', '''        initial.width = w;
        initial.height = h;
        let time = period(initial.flags, TimeOfDay::Day);
        let demo = (initial.preset.saturating_sub(1) as usize).min(DEMOS.len()-1);
        let Ok(pending) = prepare(&gpu, size, time, Destination::Launch(demo, initial))''').replace('demo: (preset.saturating_sub(1) as usize).min(DEMOS.len() - 1),','demo,')
s=s.replace('        if let Some(g) = opening.game.as_mut() {\n            g.draw(i)','        if let (1, Some(g)) = (status, opening.game.as_mut()) {\n            g.draw(i)')
s=s.replace('        let cmd = encoder.finish();','''        let cmd = encoder.finish();
        #[cfg(all(target_os = "ios", target_abi = "sim"))]
        PROBE[4].store(self.renderer.critical_missing.get() as u64, std::sync::atomic::Ordering::Relaxed);''')
p.write_text(s)
p=Path('graphics/src/mobile/immersive.rs')
p.write_text(p.read_text().replace('game: Game {','game: Game {\n                first: false,\n                waiting_tiles: false,'))
p=Path('graphics/src/gpu.rs')
s=p.read_text().replace('    pub(crate) world_triangles:', '''    pub(crate) critical_missing: std::cell::Cell<usize>,
    #[cfg(all(target_os = "ios", target_abi = "sim"))]
    pub(crate) world_triangles:''').replace('            world_triangles: std::cell', '''            critical_missing: std::cell::Cell::new(0),
            #[cfg(all(target_os = "ios", target_abi = "sim"))]
            world_triangles: std::cell''').replace('            self.terrain\n                .borrow_mut()\n                .advance', '            let _missing = self.terrain\n                .borrow_mut()\n                .advance').replace('                }, stream::Mode::Fly);','''                }, stream::Mode::Fly);
            #[cfg(all(target_os = "ios", target_abi = "sim"))]
            self.critical_missing.set(_missing);''')
p.write_text(s)
p=Path('platform/Apple/FlightLab/Game.h')
p.write_text(p.read_text().replace('uint32_t preset, uint32_t flags','ArcInput initial').replace('ArcInfo arcgame_draw', '// Draw status 3 means command applied, poll readiness before new input.\nArcInfo arcgame_draw'))
p=Path('platform/Apple/FlightLab/Display.swift')
s=p.read_text().replace('deck.input.preset, deck.input.flags)', 'deck.input)').replace('\\(arcgame_metric(3))"', '\\(arcgame_metric(3)),\\(arcgame_metric(4))"').replace('flags,world_triangles\\n','flags,world_triangles,critical_missing\\n')
s=s.replace('  var frame = 0','  var frame = 0\n  private var scriptedFrame = -1')
s=s.replace('    if verify {\n      // Exercise', '''    let newFrame = scriptedFrame != frame
    scriptedFrame = frame
    #if targetEnvironment(simulator)
      if newFrame && profile != nil && args.contains("--stream-transitions") {
        switch frame {
        case 20: choose(14)
        case 40: choose(3)
        case 60: choose(1)
        case 80: setTime(1)
        case 100: setTime(2)
        default: break
        }
      }
    #endif
    if verify && newFrame {
      // Exercise''').replace('      if frame == 0 && args.contains("--capture") {','      if newFrame && frame == 0 && args.contains("--capture") {')
s=s.replace('if deck.profile != nil { req.dt = deck.frame == 0 ? 0 : 1.0 / Float(rate) }','''if deck.profile != nil && !deck.args.contains("--stream-real-clock") {
        req.dt = deck.frame == 0 || waiting ? 0 : 1.0 / Float(rate)
      }''')
s=s.replace('    if out.status == 2 {','''    if out.status == 3 {
      prepared = false
      waiting = true
      refresh = true
      timestamp = 0
      return
    }
    if out.status == 2 {''')
s=s.replace('      deck.received(out, timestamp, req)','''      let discontinuity = dt == 0 || req.seek > 0 || req.preset > 0 || waiting
      deck.received(out, timestamp, req)
      // Exclude drawable acquisition and the first submit after loading. Keep
      // the display link clock for ordinary frames.
      if discontinuity { timestamp = max(timestamp, CACurrentMediaTime()) }''').replace('Float(link.timestamp - timestamp)', 'Float(max(0, link.timestamp - timestamp))')
p.write_text(s)
for name in ['platform/Apple/build-flight.sh','platform/Apple/SkyArc.xcodeproj/project.pbxproj']:
 p=Path(name)
 p.write_text(p.read_text().replace("CFBundleVersion='127'", "CFBundleVersion='128'").replace('iphone*]" = 127;', 'iphone*]" = 128;'))
