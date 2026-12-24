from pathlib import Path
f=Path('vendor/wgpu-hal-24.0.4/src/metal/flight_time.rs')
s=f.read_text().replace('    static NEXT:', '''    static TRACKED: RefCell<Option<Vec<metal::CommandBuffer>>> = const { RefCell::new(None) };
    static NEXT:''')
s=s.replace('struct Interval {','''/// Retain the Metal commands for a single synchronous queue submission.
/// Unlike a wgpu fence, each status distinguishes success from retirement
/// after an error. The caller releases these as soon as each frame retires.
pub fn track_submission(submit: impl FnOnce()) -> Vec<metal::CommandBuffer> {
    struct Scope;
    impl Drop for Scope {
        fn drop(&mut self) {
            TRACKED.with(|slot| slot.take());
        }
    }
    TRACKED.with(|slot| {
        assert!(slot.borrow().is_none());
        *slot.borrow_mut() = Some(Vec::new());
    });
    let _scope = Scope;
    submit();
    TRACKED.with(|slot| slot.take().unwrap_or_default())
}

struct Interval {''')
s=s.replace('    let Some(target) = NEXT', '''    TRACKED.with(|slot| {
        if let Some(buffers) = slot.borrow_mut().as_mut() {
            buffers.extend(commands.iter().map(|c| c.raw.to_owned()));
        }
    });
    let Some(target) = NEXT''')
f.write_text(s)
f=Path('graphics/src/atlas.rs')
s=f.read_text().replace('0 settled, 1 pending, 255 failed.', 'bit 0 terrain, bit 1 GPU still busy, 255 failed.')
s=s.replace('    dead: Arc<AtomicBool>,','''    dead: Arc<AtomicBool>,
    // Serial map queue only. A failed initial upload poisons the whole scene.
    submitted: std::cell::RefCell<Vec<metal::CommandBuffer>>,''')
s=s.replace('// Runs `f` and converts', '''impl Atlas {
    fn gpu_pending(&self) -> bool {
        use metal::MTLCommandBufferStatus::{Completed, Error};
        let mut commands = self.submitted.borrow_mut();
        commands.retain(|cmd| match cmd.status() {
            Completed => false,
            Error => {
                self.dead.store(true, Ordering::Release);
                false
            }
            _ => true,
        });
        !commands.is_empty()
    }
}

// Runs `f` and converts''').replace('            dead: dead.clone(),','            dead: dead.clone(),\n            submitted: Default::default(),')
s=s.replace('        u8::from(pending)','        u8::from(pending) | (u8::from(a.gpu_pending()) << 1)')
s=s.replace('    // Before any heavy work.', '''    a.gpu_pending();
    if a.dead.load(Ordering::Acquire) { return FATAL; }
    // Before any heavy work.''').replace('    a.timer.start(true);\n    a.gpu.queue.submit(Some(cmd));\n    a.timer.finish();','''    if !gate.open() { return CANCELLED; }
    a.timer.start(true);
    let submitted = w::hal::metal::flight_time::track_submission(|| {
        a.gpu.queue.submit(Some(cmd));
    });
    a.timer.finish();
    if submitted.is_empty() {
        a.dead.store(true, Ordering::Release);
        return FATAL;
    }
    a.submitted.get_mut().extend(submitted);
    if !gate.open() { return CANCELLED; }''')
s=s.replace('        if !p.resolve(&a.gpu, samples) {','''        // Wait for the copy, then check real Metal status before accepting a hit.
        let resolved = p.resolve(&a.gpu, samples);
        if a.gpu_pending() || !resolved {''')
s=s.replace('    } else {\n        TimeOfDay::Day\n    };\n    let scene', '''    } else if std::env::var_os("ATLAS_DUSK").is_some() {
        TimeOfDay::Dusk
    } else {
        TimeOfDay::Day
    };
    let scene''')
s=s.replace('        let mut enc = gpu.device.create_command_encoder(&Default::default());\n        let view = target', '''        if std::env::var_os("ATLAS_SETTLE").is_some() {
            let eye = Vec3::new(v[1],v[2],v[3]);
            let start=std::time::Instant::now();
            while scene.pump_map(&gpu, eye) {
                assert!(start.elapsed().as_secs()<30, "map did not settle");
                std::thread::sleep(std::time::Duration::from_millis(3));
            }
        }
        let mut enc = gpu.device.create_command_encoder(&Default::default());
        let view = target''')
f.write_text(s)
f=Path('platform/Apple/FlightLab/FlightFX.swift')
s=f.read_text().replace('    var failed: Bool { lastSubmission?.status == .error }','''    var failed: Bool { lastSubmission?.status == .error }
    var inFlight: Bool {
      guard let status = lastSubmission?.status else { return false }
      return status != .completed && status != .error
    }''').replace('    var failed: Bool { true }','    var failed: Bool { true }\n    var inFlight: Bool { false }')
f.write_text(s)
f=Path('platform/Apple/FlightLab/Atlas.swift')
s=f.read_text().replace('      return mapPending(ptr, pump ? 1 : 0, Float(eye.x), Float(eye.y), Float(eye.z))','''      let status = mapPending(ptr, pump ? 1 : 0, Float(eye.x), Float(eye.y), Float(eye.z))
      if status == 255 { return status }
      // Signal a final direct frame if the last upscale failed asynchronously.
      if fx?.failed == true { deferFX(); return 4 }
      return fx?.inFlight == true ? status | 2 : status''')
s=s.replace('remaining = false','remaining = 0').replace('private var remaining = 0','private var remaining: UInt8 = 0')
s=s.replace('        if remaining {','        if remaining != 0 {\n          let pump = remaining & 1 != 0').replace('engine.pendingTerrain(eye, pump: true)','engine.pendingTerrain(eye, pump: pump)').replace('''              self.remaining = status != 0
              if status == 0 { self.presented = nil }''','''              self.remaining = status
              if pump && status & 1 == 0 || status == 4 { self.presented = nil }''').replace('self.remaining = terrain != 0','self.remaining = terrain\n            if terrain == 4 { self.presented = nil }')
f.write_text(s)
