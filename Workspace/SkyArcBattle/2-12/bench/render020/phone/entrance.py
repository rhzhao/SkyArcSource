#!/usr/bin/env python3
"""0.10.20 / 020-03 entrance trial injector.

apply(a) mechanically patches only <a>/trial.rs and <a>/render.rs, where
a = .../phone191/graphics/src/apple (a disposable diagnostic clone).
Idempotent: a second call is refused by a marker. Every anchor must match
exactly once, otherwise nothing is written.

Usage on device (one entrance kind per run, shots in any order):
  --duo timing --run NAME --entrance A|B|C --shots 06,20,34,48
  optional: --flight-arm A|D (D only for day/dusk shots)  --park 2.5
            --preroll 2.5  --far-leg 10  --settle-frames 30  --settle-s 0.5
            --prep-max 20
Not allowed together with --isolate. Original modes/CSV stay byte-identical
unless --entrance is given; then columns are appended at the end of
flight.csv and a per-entry entrance.csv is written next to it.
"""
from pathlib import Path
import sys

MARK = "// entrance020-03"

TRIAL_EDITS = [
    # 1. clock shared with presentedTime
    ("    time::{Duration, Instant},\n};\n",
     "    time::{Duration, Instant},\n};\n" + MARK + "\n"
     "#[link(name = \"QuartzCore\", kind = \"framework\")]\n"
     "extern \"C\" {\n    fn CACurrentMediaTime() -> f64;\n}\n"
     "fn media() -> f64 {\n    unsafe { CACurrentMediaTime() }\n}\n"
     "#[derive(Clone, Copy)]\nstruct EntryLog {\n    id: usize,\n    kind: u8,\n"
     "    park_s: f64,\n    jump_s: f64,\n    zero_s: f64,\n    request_s: f64,\n"
     "    ready_s: f64,\n    settle_s: f64,\n    end_s: f64,\n    preroll: f32,\n    timeout: bool,\n}\n"
     "#[derive(Clone, Copy, Default)]\nstruct EntryCol {\n    seq: usize,\n    phase: u8,\n"
     "    t: Option<f32>,\n    phase_s: f32,\n    ready: bool,\n    pending: bool,\n    advance_s: f64,\n}\n"
     "struct Entrance {\n    kind: u8,\n    park: f32,\n    preroll: f32,\n    far: usize,\n"
     "    settle_frames: u32,\n    settle_s: f64,\n    prep_max: f32,\n    phase: u8,\n"
     "    phase_at: Instant,\n    zero: Instant,\n    t: Option<f32>,\n    calm: u32,\n"
     "    calm_at: Option<f64>,\n    ready: bool,\n    advance_s: f64,\n    log: Vec<EntryLog>,\n}\n"),
    # 2. row carries entrance columns
    ("struct Row {\n    prefix: String,\n    stamp: Arc<Mutex<Stamp>>,\n}\n",
     "struct Row {\n    prefix: String,\n    stamp: Arc<Mutex<Stamp>>,\n    entry: Option<EntryCol>,\n    commit_s: f64,\n}\n"),
    # 3. trial field
    ("    checked: Option<Instant>,\n}\nimpl Trial {",
     "    checked: Option<Instant>,\n    entrance: Option<Entrance>,\n}\nimpl Trial {"),
    # 4. argument parsing (after the isolate block, before empty-order check)
    ("        if order.is_empty() {\n            return None;\n        }\n        let label",
     "        let entrance = match arg(\"--entrance\") {\n"
     "            None => None,\n"
     "            Some(k) => {\n"
     "                if mode != \"timing\" || arg(\"--isolate\").is_some() || !matches!(k, \"A\" | \"B\" | \"C\") {\n"
     "                    return None;\n                }\n"
     "                let ids = arg(\"--shots\")?\n                    .split(',')\n"
     "                    .map(|x| x.trim().parse::<usize>().ok())\n"
     "                    .collect::<Option<Vec<_>>>()?;\n"
     "                let arm = arg(\"--flight-arm\").unwrap_or(\"A\");\n"
     "                if ids.is_empty() || !matches!(arm, \"A\" | \"D\") {\n                    return None;\n                }\n"
     "                order.clear();\n"
     "                for id in ids {\n"
     "                    if !(1..=LEGS.len() * 4).contains(&id) || (arm == \"D\" && (id - 1) / LEGS.len() > 1) {\n"
     "                        return None;\n                    }\n"
     "                    order.push(id - 1);\n                }\n"
     "                let num = |f: &str, d: f32, lo: f32, hi: f32| {\n"
     "                    arg(f).and_then(|s| s.parse::<f32>().ok()).unwrap_or(d).clamp(lo, hi)\n                };\n"
     "                let far = num(\"--far-leg\", 10., 0., (LEGS.len() - 1) as f32) as usize;\n"
     "                let now = Instant::now();\n"
     "                eprintln!(\"Duo entrance kind={k} arm={arm} far={far} shots={}\", order.len());\n"
     "                Some(Entrance {\n"
     "                    kind: k.as_bytes()[0],\n"
     "                    park: num(\"--park\", 2.5, 2.5, 30.),\n"
     "                    preroll: num(\"--preroll\", 2.5, 0.5, 10.),\n"
     "                    far,\n"
     "                    settle_frames: num(\"--settle-frames\", 30., 1., 600.) as u32,\n"
     "                    settle_s: num(\"--settle-s\", 0.5, 0., 10.) as f64,\n"
     "                    prep_max: num(\"--prep-max\", 20., 1., 120.),\n"
     "                    phase: b'P',\n                    phase_at: now,\n                    zero: now,\n"
     "                    t: None,\n                    calm: 0,\n                    calm_at: None,\n"
     "                    ready: false,\n                    advance_s: -1.,\n                    log: Vec::new(),\n"
     "                })\n            }\n        };\n"
     "        if order.is_empty() {\n            return None;\n        }\n        let label"),
    # 5. struct init
    ("            checked: None,\n        })\n    }\n",
     "            checked: None,\n            entrance,\n        })\n    }\n"),
    # 6. dispatch
    ("        self.cpu = now;\n        self.hud = 0.;\n        while self.cursor",
     "        self.cpu = now;\n        self.hud = 0.;\n"
     "        if self.entrance.is_some() {\n            return self.advance_entrance(s, now);\n        }\n"
     "        while self.cursor"),
    # 7. row push
    ("        self.frames.push(Row { prefix, stamp });\n",
     "        let entry = self.entrance.as_mut().map(|e| {\n"
     "            let clock = media();\n"
     "            if stream {\n                e.calm = 0;\n                e.calm_at = None;\n            } else {\n"
     "                e.calm += 1;\n                let since = *e.calm_at.get_or_insert(clock);\n"
     "                if !e.ready && e.calm >= e.settle_frames && clock - since >= e.settle_s {\n"
     "                    e.ready = true;\n"
     "                    if let Some(g) = e.log.get_mut(self.cursor) {\n"
     "                        if e.phase == b'W' && g.ready_s < 0. {\n                            g.ready_s = since;\n"
     "                        } else if e.phase == b'F' && g.settle_s < 0. {\n                            g.settle_s = since;\n                        }\n"
     "                    }\n                }\n            }\n"
     "            EntryCol {\n                seq: self.cursor,\n                phase: e.phase,\n                t: e.t,\n"
     "                phase_s: self.segment,\n                ready: e.ready,\n                pending: stream,\n"
     "                advance_s: e.advance_s,\n            }\n        });\n"
     "        self.frames.push(Row { prefix, stamp, entry, commit_s: -1. });\n"),
    # 8. extra CSV columns, only in entrance mode
    ("        writeln!(out,\"id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,step,variant,block,slot,rep,pose,segment_s,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror\")?;\n",
     "        let extra = if self.entrance.is_some() {\n"
     "            \",entry,enter_phase,enter_t,request_s,ready,pending,advance_s,commit_s,entry_seq,phase_s,zero_s\"\n"
     "        } else {\n            \"\"\n        };\n"
     "        writeln!(out,\"id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,step,variant,block,slot,rep,pose,segment_s,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror{extra}\")?;\n"),
    ("            writeln!(\n                out,\n                \"{},{:.8},{a:.8},{b:.8},{code},{},{},{}\",\n",
     "            let tail = match (&self.entrance, r.entry) {\n"
     "                (Some(e), Some(c)) => {\n"
     "                    let g = e.log.get(c.seq);\n"
     "                    format!(\n"
     "                        \",{},{},{},{:.8},{},{},{:.8},{:.8},{},{:.6},{:.8}\",\n"
     "                        e.kind as char,\n                        c.phase as char,\n"
     "                        c.t.map_or(String::new(), |t| format!(\"{t:.5}\")),\n"
     "                        g.map_or(-1., |g| g.request_s),\n"
     "                        c.ready as u8,\n                        c.pending as u8,\n"
     "                        c.advance_s,\n                        r.commit_s,\n                        c.seq,\n"
     "                        c.phase_s,\n                        g.map_or(-1., |g| g.zero_s)\n                    )\n"
     "                }\n                _ => String::new(),\n            };\n"
     "            writeln!(\n                out,\n                \"{},{:.8},{a:.8},{b:.8},{code},{},{},{}{tail}\",\n"),
]

TRIAL_METHODS = r'''
    fn flush_entrance(&self) -> io::Result<()> {
        let Some(e) = &self.entrance else {
            return Ok(());
        };
        let mut out = io::BufWriter::new(fs::File::create(self.path.join("entrance.csv"))?);
        writeln!(out, "entry_seq,id,entry,park_s,jump_s,zero_s,request_s,first_present_s,first_wait_s,ready_s,settle_s,end_s,preroll_s,prep_timeout,frames,unpresented,max_gap_s")?;
        for (k, g) in e.log.iter().enumerate() {
            let mut first = -1f64;
            let (mut frames, mut lost, mut last, mut gap) = (0usize, 0usize, -1f64, 0f64);
            for r in &self.frames {
                let Some(_) = r.entry.filter(|c| c.seq == k && c.phase == b'F') else {
                    continue;
                };
                frames += 1;
                match r.stamp.lock().unwrap().present {
                    Some(p) if p > 0. => {
                        if first < 0. && p >= g.request_s {
                            first = p;
                        }
                        if last > 0. {
                            gap = gap.max(p - last);
                        }
                        last = p;
                    }
                    _ => lost += 1,
                }
            }
            writeln!(
                out,
                "{k},{:02},{},{:.8},{:.8},{:.8},{:.8},{:.8},{:.6},{:.8},{:.8},{:.8},{:.4},{},{frames},{lost},{gap:.6}",
                g.id,
                g.kind as char,
                g.park_s,
                g.jump_s,
                g.zero_s,
                g.request_s,
                first,
                if first > 0. { first - g.request_s } else { -1. },
                g.ready_s,
                g.settle_s,
                g.end_s,
                g.preroll,
                g.timeout as u8
            )?;
        }
        out.flush()
    }
    /// B prewarm only: let the stream settle like a still photo pose.
    pub fn entrance_settle(&self) -> bool {
        self.entrance.as_ref().is_some_and(|e| e.phase == b'W')
    }
    pub fn committed(&mut self) {
        if self.entrance.is_some() {
            if let Some(r) = self.frames.last_mut() {
                r.commit_s = media();
            }
        }
    }
    fn advance_entrance(&mut self, s: &mut Session, now: Instant) -> bool {
        let mut e = self.entrance.take().unwrap();
        let alive = loop {
            let Some(&n) = self.order.get(self.cursor) else {
                break false;
            };
            let i = n % LEGS.len();
            let l = &LEGS[i];
            self.period = (n / LEGS.len()) as u8;
            let id = route::number(self.period as usize, i);
            let clock = media();
            let phase = |e: &mut Entrance, p: u8| {
                e.phase = p;
                e.phase_at = now;
                e.ready = false;
                e.calm = 0;
                e.calm_at = None;
            };
            if e.log.len() <= self.cursor {
                e.log.push(EntryLog {
                    id,
                    kind: e.kind,
                    park_s: clock,
                    jump_s: -1.,
                    zero_s: -1.,
                    request_s: -1.,
                    ready_s: -1.,
                    settle_s: -1.,
                    end_s: -1.,
                    preroll: 0.,
                    timeout: false,
                });
                phase(&mut e, b'P');
                *s = Session::new(10, true);
                self.id = id;
                eprintln!("Duo entrance {id:02} {} kind={} period={}", l.name, e.kind as char, self.period);
            }
            let since = now.duration_since(e.phase_at).as_secs_f32();
            let k = self.cursor;
            let (leg, t, on) = match e.phase {
                b'P' => {
                    if since >= e.park {
                        // leave the far pose: a real jump for every kind
                        *s = Session::new(10, true);
                        e.log[k].jump_s = clock;
                        match e.kind {
                            b'A' => {
                                e.zero = now;
                                e.log[k].zero_s = clock;
                                e.log[k].request_s = clock;
                                phase(&mut e, b'F');
                            }
                            b'B' => phase(&mut e, b'W'),
                            _ => {
                                // route::fly cannot go below t = -2 - start(i)
                                let p = e.preroll.min(2. + route::start(i) - 1. / 120.);
                                e.log[k].preroll = p;
                                e.log[k].zero_s = clock + p as f64;
                                e.zero = now + Duration::from_secs_f32(p);
                                phase(&mut e, b'R');
                            }
                        }
                        continue;
                    }
                    (e.far, LEGS[e.far].photo, false)
                }
                b'W' => {
                    if e.ready || since >= e.prep_max {
                        e.log[k].timeout = !e.ready;
                        e.zero = now;
                        e.log[k].zero_s = clock;
                        e.log[k].request_s = clock;
                        phase(&mut e, b'F');
                        continue;
                    }
                    (i, 0., true)
                }
                b'R' => {
                    if now >= e.zero {
                        e.log[k].request_s = clock;
                        phase(&mut e, b'F');
                        continue;
                    }
                    (i, -(e.zero - now).as_secs_f32(), true)
                }
                _ => {
                    let t = now.saturating_duration_since(e.zero).as_secs_f32();
                    if t >= l.seconds {
                        e.log[k].end_s = clock;
                        self.cursor += 1;
                        continue;
                    }
                    (i, t, true)
                }
            };
            route::fly(s, leg, t);
            self.pose = route::at(leg, t);
            self.local = t;
            self.segment = since;
            e.t = on.then_some(t);
            e.advance_s = clock;
            if self.checked.is_none_or(|prev| now.duration_since(prev).as_secs_f32() >= 0.5) {
                unsafe {
                    let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                    self.thermal = (
                        msg_send![info, thermalState],
                        msg_send![info, isLowPowerModeEnabled],
                    );
                }
                self.checked = Some(now);
            }
            break true;
        };
        self.entrance = Some(e);
        alive
    }
'''

RENDER_EDITS = [
    (".is_some_and(|t| t.photos || (t.diagnostic && !t.sweep) || (t.fixed && !t.moving)),",
     ".is_some_and(|t| t.photos || (t.diagnostic && !t.sweep) || (t.fixed && !t.moving) || t.entrance_settle()),"),
    ("        cmd.present_drawable(drawable);\n        cmd.commit();\n",
     "        cmd.present_drawable(drawable);\n"
     "        if let Some(t) = trial.as_mut() {\n            t.committed(); " + MARK + "\n        }\n"
     "        cmd.commit();\n"),
]


def _patch(text, edits, name):
    for old, new in edits:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"{name}: anchor matched {n}x: {old[:70]!r}")
        text = text.replace(old, new)
    return text


def apply(a: Path) -> None:
    a = Path(a)
    tr, rr = a / "trial.rs", a / "render.rs"
    t, r = tr.read_text(), rr.read_text()
    if MARK in t or MARK in r:
        raise SystemExit("already patched")
    edits = list(TRIAL_EDITS)
    edits.append(("        }\n        out.flush()\n    }\n}\n",
                  "        }\n        out.flush()?;\n        self.flush_entrance()\n    }\n"
                  + TRIAL_METHODS + "}\n"))
    t2 = _patch(t, edits, "trial.rs")
    r2 = _patch(r, RENDER_EDITS, "render.rs")
    tr.write_text(t2)
    rr.write_text(r2)
    print(f"patched {tr} (+{len(t2) - len(t)} B), {rr} (+{len(r2) - len(r)} B)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: entrance.py <.../graphics/src/apple>")
    apply(Path(sys.argv[1]))
