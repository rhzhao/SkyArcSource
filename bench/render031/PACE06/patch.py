"""PACE06 · real-display pacing / long-run probe for the native Mac client.

apply(root) patches an independent copy of D/frozen (== D/lab == D/template for
the touched files) in place:

  graphics/src/apple/pace.rs   new, copied from this folder (hash pinned)
  graphics/src/apple/host.rs   cadence hook, no-focus window, input stamps, flush on close
  graphics/src/apple/mod.rs    module, lifecycle hook, refuse a rejected pacing trial
  graphics/src/apple/trial.rs  pacing state, streamed rows, laps for the long run

Nothing else is touched: no scene, render, shader, asset or build-script change.
Every hook is inert unless SKYARC_PACE_FPS is set and --duo is given.

Guards: each original file must match its pinned SHA-256 (drift or a second
apply raises), every anchor must occur exactly once, pace.rs must not exist
and must match its pinned hash. Nothing is written until all checks pass.
"""
from pathlib import Path
import hashlib

HERE = Path(__file__).resolve().parent
APPLE = Path('graphics/src/apple')
ORIGINAL = {
    'host.rs': 'b0853304bf305470fe9a6f8d1e3e09a7453607e6c03ae4dcd6511616e25cd6f4',
    'mod.rs': '886bf48b18b3aed32b3ee099c16ba5be30277281b50268b0829c4523208904ab',
    'trial.rs': 'aaec82da5371c5d9b09941274ea78be499c3e76a4d47fe8a7a5de57f565b0c25',
}
PACE_RS_SHA = '3d53a8e047c79be9e02b7fcda6d580e5a73803131377d7ae31aa63ac0c6505c2'

EDITS = {
'mod.rs': [
("mod notes;\nmod pipeline;\n",
 "mod notes;\nmod pace;\nmod pipeline;\n"),
("        let trial = trial::Trial::new(&args);\n",
 "        let trial = trial::Trial::new(&args);\n"
 "        if trial.is_none() && pace::enabled() {\n"
 "            // PACE06: never fall back to the normal game on a pacing request.\n"
 "            eprintln!(\"PACE06 trial rejected; check --duo and its options\");\n"
 "            std::process::exit(2);\n"
 "        }\n"),
("    fn active(&mut self, on: bool) {\n        self.active = on;\n",
 "    fn active(&mut self, on: bool) {\n"
 "        if let Some(t) = self.trial.as_mut() {\n"
 "            t.pace_active(on);\n"
 "        }\n"
 "        self.active = on;\n"),
],
'host.rs': [
("    let events = EventLoop::new().expect(\"event loop\");\n",
 "    #[cfg(target_os = \"macos\")]\n"
 "    let events = if super::pace::enabled() {\n"
 "        use winit::platform::macos::EventLoopBuilderExtMacOS;\n"
 "        // PACE06: never activate over the app the operator is using.\n"
 "        EventLoop::builder().with_activate_ignoring_other_apps(false).build()\n"
 "    } else {\n"
 "        EventLoop::new()\n"
 "    }\n"
 "    .expect(\"event loop\");\n"
 "    #[cfg(not(target_os = \"macos\"))]\n"
 "    let events = EventLoop::new().expect(\"event loop\");\n"),
("        let window = el.create_window(attributes()).expect(\"window\");\n",
 "        let window = el.create_window(super::pace::window(attributes())).expect(\"window\");\n"),
("        stage.fit();\n        stage\n    }\n",
 "        stage.fit();\n        super::pace::order_front(stage.view);\n        stage\n    }\n"),
("    mods: ModifiersState,\n    typing: bool,\n}\n",
 "    mods: ModifiersState,\n    typing: bool,\n"
 "    /// PACE06: due time and actual time of the last scheduled frame.\n"
 "    fired: (Instant, Instant),\n}\n"),
("            mods: Default::default(),\n            typing: false,\n        }\n",
 "            mods: Default::default(),\n            typing: false,\n"
 "            fired: (Instant::now(), Instant::now()),\n        }\n"),
("    fn drawing(&self) -> bool {\n        self.client.is_some() && self.running && !self.hidden\n    }\n",
 "    fn drawing(&self) -> bool {\n        self.client.is_some() && self.running && !self.hidden\n    }\n"
 "\n"
 "    /// PACE06: the trial's cadence, None outside a pacing run.\n"
 "    fn pace(&self) -> Option<Duration> {\n"
 "        self.client.as_ref().and_then(|c| c.trial.as_ref()).and_then(|t| t.pace_interval(FRAME))\n"
 "    }\n"
 "\n"
 "    /// PACE06: log a window lifecycle change into the run.\n"
 "    fn pace_note(&mut self, what: &str, on: bool) {\n"
 "        if let Some(t) = self.client.as_mut().and_then(|c| c.trial.as_mut()) {\n"
 "            t.pace_note(what, if on { \"1\" } else { \"0\" });\n"
 "        }\n"
 "    }\n"
 "\n"
 "    /// PACE06: stamp a discrete input for the event → present latency.\n"
 "    fn input_mark(&mut self) {\n"
 "        if self.pace().is_none() {\n"
 "            return;\n"
 "        }\n"
 "        #[cfg(target_os = \"macos\")]\n"
 "        // SAFETY: main thread, inside AppKit event dispatch. No ownership taken.\n"
 "        let at: f64 = unsafe {\n"
 "            let app: Id = msg_send![class!(NSApplication), sharedApplication];\n"
 "            let e: Id = msg_send![app, currentEvent];\n"
 "            if e.is_null() {\n"
 "                -1.\n"
 "            } else {\n"
 "                msg_send![e, timestamp]\n"
 "            }\n"
 "        };\n"
 "        #[cfg(not(target_os = \"macos\"))]\n"
 "        let at = -1.;\n"
 "        if let Some(t) = self.client.as_mut().and_then(|c| c.trial.as_mut()) {\n"
 "            t.pace_input(at);\n"
 "        }\n"
 "    }\n"),
("        let active = drawing && self.focused;\n",
 "        // PACE06: an unfocused but visible window keeps flying while pacing.\n"
 "        let active = drawing && (self.focused || self.pace().is_some());\n"),
("            WindowEvent::Occluded(hidden) => {\n                self.hidden = hidden;\n",
 "            WindowEvent::Occluded(hidden) => {\n                self.pace_note(\"occluded\", hidden);\n                self.hidden = hidden;\n"),
("            WindowEvent::Focused(on) if cfg!(target_os = \"macos\") => {\n                self.focused = on;\n",
 "            WindowEvent::Focused(on) if cfg!(target_os = \"macos\") => {\n                self.pace_note(\"focus\", on);\n                self.focused = on;\n"),
("            WindowEvent::MouseInput { state, button, .. } => {\n",
 "            WindowEvent::MouseInput { state, button, .. } => {\n"
 "                if state == ElementState::Pressed {\n"
 "                    self.input_mark();\n"
 "                }\n"),
("            WindowEvent::KeyboardInput { event, .. } => self.key(event),\n",
 "            WindowEvent::KeyboardInput { event, .. } => {\n"
 "                if event.state == ElementState::Pressed && !event.repeat {\n"
 "                    self.input_mark();\n"
 "                }\n"
 "                self.key(event)\n"
 "            }\n"),
("            self.sync_text_input();\n            if !self.drawing() {\n",
 "            self.sync_text_input();\n"
 "            if super::pace::quit_requested() {\n"
 "                el.exit();\n"
 "                return;\n"
 "            }\n"
 "            if !self.drawing() {\n"),
("            let now = Instant::now();\n"
 "            if now >= self.next {\n"
 "                // Hold the cadence, but do not chase frames already missed.\n"
 "                self.next = (self.next + FRAME).max(now);\n",
 "            let now = Instant::now();\n"
 "            // PACE06: None keeps the original scheduler exactly.\n"
 "            let pace = self.pace();\n"
 "            if let Some(interval) = pace {\n"
 "                // A shorter interval (city entry) releases the cap at once.\n"
 "                self.next = self.next.min((self.fired.0 + interval).max(self.fired.1));\n"
 "            }\n"
 "            if now >= self.next {\n"
 "                self.fired = (self.next, now);\n"
 "                // Hold the cadence, but do not chase frames already missed.\n"
 "                self.next = (self.next + pace.unwrap_or(FRAME)).max(now);\n"),
("            if let Some(c) = &mut self.client {\n                c.gpu.drain();\n            }\n",
 "            if let Some(c) = &mut self.client {\n                c.gpu.drain();\n"
 "                // PACE06: save a run cut short by a closed window or quit.\n"
 "                if let Some(t) = c.trial.as_mut() {\n"
 "                    t.pace_exit();\n"
 "                }\n"
 "            }\n"),
],
'trial.rs': [
("struct Row {\n    prefix: String,\n    stamp: Arc<Mutex<Stamp>>,\n}\n",
 "struct Row {\n    prefix: String,\n    stamp: Arc<Mutex<Stamp>>,\n    pace: super::pace::Cols,\n}\n"),
("    thermal: (isize, i8),\n    checked: Option<Instant>,\n}\n",
 "    thermal: (isize, i8),\n    checked: Option<Instant>,\n"
 "    pace: Option<super::pace::Pace>,\n"
 "    /// Rows already streamed to disk by a pacing run (always 0 otherwise).\n"
 "    drained: usize,\n}\n"),
("        let mode = arg(\"--duo\")?;\n",
 "        let mode = arg(\"--duo\")?;\n"
 "        let pace = super::pace::config(mode).unwrap_or_else(|e| {\n"
 "            eprintln!(\"PACE06 {e}\");\n"
 "            std::process::exit(2)\n"
 "        });\n"),
("        let path = PathBuf::from(std::env::var_os(\"HOME\")?)\n"
 "            .join(\"Documents/SkyTrials\")\n"
 "            .join(label);\n"
 "        if let Err(e) = fs::create_dir_all(&path) {\n"
 "            eprintln!(\"Duo directory: {e}\");\n"
 "            return None;\n"
 "        }\n",
 "        let path = match pace.as_ref() {\n"
 "            Some(p) => p.out.clone(),\n"
 "            None => PathBuf::from(std::env::var_os(\"HOME\")?)\n"
 "                .join(\"Documents/SkyTrials\")\n"
 "                .join(label),\n"
 "        };\n"
 "        if let Err(e) = fs::create_dir_all(&path) {\n"
 "            eprintln!(\"Duo directory: {e}\");\n"
 "            if pace.is_some() {\n"
 "                std::process::exit(2);\n"
 "            }\n"
 "            return None;\n"
 "        }\n"
 "        let pace = pace\n"
 "            .map(|c| super::pace::Pace::open(c, &path, nora.is_some(), mode))\n"
 "            .transpose()\n"
 "            .unwrap_or_else(|e| {\n"
 "                eprintln!(\"PACE06 output: {e}\");\n"
 "                std::process::exit(2)\n"
 "            });\n"),
("        Some(Self {\n            photos,\n            airframe,\n",
 "        Some(Self {\n            pace,\n            drained: 0,\n            photos,\n            airframe,\n"),
("    pub fn interrupt(&mut self) {\n        if self.epoch.is_some() {\n",
 "    pub fn interrupt(&mut self) {\n"
 "        // PACE06: lifecycle pauses are logged by pace_active, not ended.\n"
 "        if self.pace.is_some() {\n"
 "            return;\n"
 "        }\n"
 "        if self.epoch.is_some() {\n"),
("            nora::PHOTOS.contains(&self.frames.len().wrapping_sub((nora::LEAD * 30.) as usize)))\n",
 "            nora::PHOTOS.contains(&self.count().wrapping_sub((nora::LEAD * 30.) as usize)))\n"),
("        self.local = if self.frames.is_empty() || self.photos || self.diagnostic {\n"
 "            // Keep exact frame boundaries shared with the offline 30 Hz replay.\n"
 "            nora::frame_time(self.frames.len())\n",
 "        self.local = if self.count() == 0 || self.photos || self.diagnostic {\n"
 "            // Keep exact frame boundaries shared with the offline 30 Hz replay.\n"
 "            nora::frame_time(self.count())\n"),
("        } else {\n            self.advance_survey(s, now)\n        };\n",
 "        } else {\n            self.advance_survey(s, now)\n        };\n"
 "        let ready = self.pace_step(s, now, ready);\n"),
("        if self.frames.is_empty() {\n            eprintln!(\"Duo aircraft={aircraft}\");\n",
 "        if self.count() == 0 {\n            eprintln!(\"Duo aircraft={aircraft}\");\n"),
("            if self.frames.is_empty() {\n"
 "                // Anchor real time at the first successful submission. Exclude\n",
 "            if self.count() == 0 {\n"
 "                // Anchor real time at the first successful submission. Exclude\n"),
("            let (serial, shot) = (self.frames.len()+1, self.capture());\n",
 "            let (serial, shot) = (self.count()+1, self.capture());\n"),
("        self.frames.push(Row { prefix, stamp });\n",
 "        let pace = match self.pace.as_mut() {\n"
 "            Some(p) => p.cols(),\n"
 "            None => Default::default(),\n"
 "        };\n"
 "        self.frames.push(Row { prefix, stamp, pace });\n"
 "        self.pace_drain(false);\n"),
("        super::stages::reset();\n        match self.flush() {\n",
 "        super::stages::reset();\n"
 "        let saved = if self.pace.is_some() { self.pace_close() } else { self.flush() };\n"
 "        match saved {\n"),
("                \"Duo done rows={} interrupted={}\",\n                self.frames.len(),\n",
 "                \"Duo done rows={} interrupted={}\",\n                self.count(),\n"),
],
}

TRIAL_TAIL = '''
// PACE06 · opt-in pacing probe. Every method is inert without SKYARC_PACE_FPS
// (pace is None and drained stays 0, so count() == frames.len()).
impl Trial {
    fn count(&self) -> usize {
        self.drained + self.frames.len()
    }
    pub fn pace_interval(&self, frame: Duration) -> Option<Duration> {
        self.pace.as_ref().map(|p| p.interval(frame))
    }
    pub fn pace_input(&mut self, event: f64) {
        if let Some(p) = self.pace.as_mut() {
            p.input(event)
        }
    }
    pub fn pace_note(&mut self, what: &str, detail: &str) {
        let serial = self.drained + self.frames.len() + 1;
        if let Some(p) = self.pace.as_mut() {
            p.event(serial, what, detail)
        }
    }
    pub fn pace_active(&mut self, on: bool) {
        let serial = self.drained + self.frames.len() + 1;
        if let Some(p) = self.pace.as_mut() {
            p.active(on, serial, &mut self.epoch)
        }
    }
    /// Stop at the requested run time, or start the next lap of the same
    /// route (fixed 01–56 / Nora numbering) until it is reached. Light legs
    /// are paced, city legs (the route's own city flag; all of Nora) are not.
    fn pace_step(&mut self, s: &mut Session, now: Instant, ready: bool) -> bool {
        let Some(p) = self.pace.as_mut() else {
            return ready;
        };
        if p.done {
            return false;
        }
        if p.expired(now) {
            p.done = true;
            p.reason = "seconds";
            return false;
        }
        let mut ready = ready;
        if !ready && !self.interrupted && p.more(now) {
            p.lap += 1;
            let serial = self.drained + self.frames.len() + 1;
            p.event(serial, "lap", "");
            if self.nora.is_some() {
                self.epoch = None;
            } else {
                self.cursor = 0;
            }
            ready = match self.nora {
                Some(period) => self.advance_nora(s, now, period),
                None => self.advance_survey(s, now),
            };
        }
        let city = self.nora.is_some() || (self.id > 0 && LEGS[(self.id - 1) % LEGS.len()].city);
        let (thermal, serial, interrupted) =
            (self.thermal.0, self.drained + self.frames.len() + 1, self.interrupted);
        let Some(p) = self.pace.as_mut() else {
            return ready;
        };
        if !ready {
            p.done = true;
            p.reason = if interrupted { "interrupted" } else { "route" };
            return false;
        }
        p.begin(city, now, thermal, serial);
        true
    }
    /// Stream settled rows (presented and completed, or older than 4 s) in
    /// batches of about a second. `all` writes everything that is left.
    fn pace_drain(&mut self, all: bool) {
        let Some(p) = self.pace.as_mut() else {
            return;
        };
        let now = super::pace::media();
        let settled = |r: &Row| {
            let s = *r.stamp.lock().unwrap();
            (s.present.is_some() && s.gpu.is_some()) || r.pace.age(now) > 4.
        };
        let n = if all {
            self.frames.len()
        } else {
            self.frames.iter().take_while(|&r| settled(r)).count()
        };
        if n == 0 || (!all && n < 60) {
            return;
        }
        let (interrupted, mist, full, weather) = (
            self.interrupted as u8,
            self.mist_test as u8,
            self.full_mirror as u8,
            self.photo_weather,
        );
        let mut result = Ok(());
        for (k, r) in self.frames.drain(..n).enumerate() {
            let s = *r.stamp.lock().unwrap();
            let (a, b, code) = s.gpu.unwrap_or_default();
            // Same columns and format as write_rows.
            let line = format!(
                "{},{:.8},{a:.8},{b:.8},{code},{interrupted},{mist},{full},{weather}",
                r.prefix,
                s.present.unwrap_or(-1.)
            );
            if result.is_ok() {
                result = p.write(self.drained + k + 1, &line, s.present, s.gpu, &r.pace);
            }
        }
        if self.nora.is_some() {
            let k = n.min(self.telemetry.len());
            for line in self.telemetry.drain(..k) {
                if result.is_ok() {
                    result = p.write_nora(&line);
                }
            }
        }
        self.drained += n;
        if let Err(e) = result.and_then(|_| p.flush_files()) {
            eprintln!("PACE06 write error {e}");
            self.interrupted = true;
        }
    }
    fn pace_close(&mut self) -> io::Result<()> {
        self.pace_drain(true);
        let (interrupted, rows) = (self.interrupted, self.drained);
        match self.pace.as_mut() {
            Some(p) => p.close(interrupted, rows),
            None => Ok(()),
        }
    }
    /// The window closed or the app quit before the route finished.
    pub fn pace_exit(&mut self) {
        let open = self.pace.as_mut().is_some_and(|p| {
            if !p.closed() && !p.done {
                p.reason = "closed";
            }
            !p.closed()
        });
        if open {
            if let Err(e) = self.pace_close() {
                eprintln!("PACE06 save error {e}");
            }
        }
    }
}
'''


def sha(b):
    return hashlib.sha256(b).hexdigest()


def plan(root):
    """Validate everything and return {path: new_text} without writing."""
    root = Path(root)
    apple = root / APPLE
    if not apple.is_dir():
        raise SystemExit(f'PACE06: {apple} missing')
    pace_src = (HERE / 'pace.rs').read_bytes()
    if sha(pace_src) != PACE_RS_SHA:
        raise SystemExit('PACE06: pace.rs does not match the pinned hash (edited without re-pinning)')
    if (apple / 'pace.rs').exists():
        raise SystemExit('PACE06: graphics/src/apple/pace.rs exists (already applied?)')
    out = {}
    for name, want in ORIGINAL.items():
        p = apple / name
        data = p.read_bytes()
        if sha(data) != want:
            raise SystemExit(f'PACE06: {name} drifted or already patched (sha {sha(data)[:12]})')
        text = data.decode()
        for old, new in EDITS[name]:
            n = text.count(old)
            if n != 1:
                raise SystemExit(f'PACE06: anchor in {name} occurs {n}x: {old[:60]!r}')
            text = text.replace(old, new)
        if name == 'trial.rs':
            if not text.endswith('        out.flush()\n    }\n}\n'):
                raise SystemExit('PACE06: trial.rs tail drifted')
            text += TRIAL_TAIL
        out[p] = text
    out[apple / 'pace.rs'] = pace_src.decode()
    return out


def apply(root):
    edits = plan(root)
    for p, text in edits.items():
        if p.name == 'pace.rs':
            with open(p, 'x') as f:
                f.write(text)
        else:
            p.write_text(text)
    return sorted(str(p) for p in edits)


if __name__ == '__main__':
    import sys
    if len(sys.argv) != 2:
        raise SystemExit('usage: python3 patch.py ROOT   (an independent copy of D/frozen)')
    for p in apply(sys.argv[1]):
        print('patched', p)
