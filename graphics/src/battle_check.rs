//! `sky-arc --battle-check DIR`. One scripted fight through the same Game,
//! key handling, simulation step and renderer as the window. Writes
//! 01-bay.png, 02-contact.png, events.csv and battle-check.txt.
//! Every input is a key press. Nothing here writes to the battle snapshot.
use super::{advance, Game};
use sky_arc::{capture::Capture, gpu, hud};
use sky_battle::{Battle, Kind, Role, Snapshot, Status, Team, PLAYER};
use std::{collections::HashSet, fmt::Write, fs, io::BufWriter, path::Path, time::Duration};
use wgpu as w;
use winit::keyboard::KeyCode as Key;

const DIM: [u32; 2] = [1600, 900];
const ASPECT: f32 = DIM[0] as f32 / DIM[1] as f32;
const FRAME: Duration = Duration::from_nanos(16_666_667);
/// Close enough for a good contact picture before any missile has left.
const CONTACT: f32 = 2600.;
const DEADLINE: f32 = 60.;

struct Check {
    game: Game,
    rows: String,
    /// Newest logged event time.
    logged: f32,
    results: Vec<(&'static str, bool, String)>,
    /// Recorded for the reader. These never decide the result.
    notes: Vec<String>,
    launched: HashSet<u32>,
    closest: Option<(f32, f32)>,
    sane: bool,
}
impl Check {
    fn battle(&self) -> &Battle {
        self.game.s.battle.as_ref().expect("battle running")
    }
    fn snap(&self) -> &Snapshot {
        &self.battle().snap
    }
    fn time(&self) -> f32 {
        self.snap().time
    }
    fn alive(&self) -> bool {
        self.snap().player().status == Status::Flying && !self.game.s.finished()
    }
    fn report(&mut self, name: &'static str, ok: bool, detail: String) {
        println!("{}  {name}   {detail}", if ok { "PASS" } else { "FAIL" });
        self.results.push((name, ok, detail));
    }
    fn note(&mut self, text: String) {
        println!("NOTE  {text}");
        self.notes.push(text);
    }
    fn tap(&mut self, chord: &[Key]) {
        for &k in chord {
            self.game.press(k);
        }
        for &k in chord.iter().rev() {
            self.game.release(k);
        }
    }
    /// One 60 Hz display frame, exactly as draw_frame advances it.
    fn frame(&mut self) {
        let (input, gun) = (self.game.input(), self.game.gun());
        advance(&mut self.game.s, FRAME, input, gun);
        let Some(b) = &self.game.s.battle else { return };
        let s = &b.snap;
        self.sane &= s.planes.len() == 10
            && s.planes.iter().all(|p| {
                p.pose.p.is_finite()
                    && p.pose.v.is_finite()
                    && p.pose.q.is_normalized()
                    && (0. ..=1.).contains(&p.hp)
            })
            && s.shots.iter().all(|p| p.p.is_finite() && p.v.is_finite());
        for shot in s.shots.iter().filter(|p| p.owner == PLAYER) {
            if matches!(shot.kind, Kind::Radar | Kind::Infrared) {
                self.launched.insert(shot.id);
            }
        }
        // The queue holds five seconds. Everything in one tick shares a time.
        let mut newest = self.logged;
        for e in s.events.iter().filter(|e| e.time > self.logged) {
            newest = newest.max(e.time);
            writeln!(
                self.rows,
                "{:.3},{:?},{},{},{:?},{:?},{},{:.1},{:.1},{:.1}",
                e.time,
                e.kind,
                e.source,
                e.target,
                e.weapon,
                e.part,
                e.building,
                e.p.x,
                e.p.y,
                e.p.z
            )
            .unwrap();
        }
        self.logged = newest;
        let (time, session) = (s.time, &self.game.s);
        if let Some(d) = hud::tactical::nearest_in_view(session, self.game.opt, ASPECT) {
            if self.closest.map_or(true, |v| d < v.0) {
                self.closest = Some((d, time));
            }
        }
    }
    fn run_for(&mut self, seconds: f32) {
        for _ in 0..(seconds * 60.).round() as u32 {
            self.frame();
        }
    }
}

pub(super) struct Camera {
    cap: Capture,
    hud: hud::Hud,
    target: w::Texture,
    buffer: w::Buffer,
    stride: u32,
}
impl Camera {
    pub(super) fn new(period: gpu::TimeOfDay) -> Self {
        let cap = Capture::for_period(DIM, 4, period);
        let stride = (DIM[0] * 4).div_ceil(256) * 256;
        let buffer = cap.gpu.device.create_buffer(&w::BufferDescriptor {
            label: Some("battle check"),
            size: (stride * DIM[1]) as u64,
            usage: w::BufferUsages::COPY_DST | w::BufferUsages::MAP_READ,
            mapped_at_creation: false,
        });
        let target = gpu::attachment(
            &cap.gpu.device,
            DIM,
            cap.gpu.format,
            1,
            w::TextureUsages::COPY_SRC,
        );
        Self {
            hud: hud::Hud::new(&cap.gpu),
            cap,
            target,
            buffer,
            stride,
        }
    }
    /// The complete frame with the tactical display. Returns its brightness spread.
    pub(super) fn shot(&self, game: &Game, path: &Path) -> u8 {
        let g = &self.cap.gpu;
        let camera = super::priming(&game.s, game.opt.camera);
        self.cap.renderer.prime_view(g, &game.s, camera);
        self.hud.notice.set(game.message());
        self.hud.order.set(game.order);
        let view = self.target.create_view(&Default::default());
        // Settle tiles and cached shadow maps before the picture is read back.
        for last in [false, false, true] {
            let mut e = g.device.create_command_encoder(&Default::default());
            let overlay = game
                .hud
                .then(|| self.hud.prepare(g, &game.s, game.opt, (DIM, 0)));
            self.cap
                .renderer
                .draw(g, &mut e, &view, &game.s, game.opt, overlay);
            if last {
                e.copy_texture_to_buffer(
                    self.target.as_image_copy(),
                    w::TexelCopyBufferInfo {
                        buffer: &self.buffer,
                        layout: w::TexelCopyBufferLayout {
                            offset: 0,
                            bytes_per_row: Some(self.stride),
                            rows_per_image: None,
                        },
                    },
                    self.target.size(),
                );
            }
            g.queue.submit(Some(e.finish()));
        }
        let slice = self.buffer.slice(..);
        let (tx, rx) = std::sync::mpsc::channel();
        slice.map_async(w::MapMode::Read, move |r| {
            let _ = tx.send(r);
        });
        let _ = g.device.poll(w::Maintain::Wait);
        rx.recv().unwrap().unwrap();
        let mut bytes = Vec::with_capacity((DIM[0] * DIM[1] * 4) as usize);
        for row in slice.get_mapped_range().chunks_exact(self.stride as usize) {
            bytes.extend_from_slice(&row[..DIM[0] as usize * 4]);
        }
        self.buffer.unmap();
        let mut png = png::Encoder::new(
            BufWriter::new(fs::File::create(path).unwrap()),
            DIM[0],
            DIM[1],
        );
        png.set_color(png::ColorType::Rgba);
        png.set_depth(png::BitDepth::Eight);
        png.write_header()
            .unwrap()
            .write_image_data(&bytes)
            .unwrap();
        println!(
            "{}  battle time {:.2} s",
            path.display(),
            game.battle_time()
        );
        // Centre of the frame, away from the panels: a blank scene has no spread.
        let middle = bytes
            .chunks_exact(4)
            .enumerate()
            .filter(|(i, _)| {
                let y = *i as u32 / DIM[0];
                (DIM[1] / 3..DIM[1] * 3 / 4).contains(&y)
            })
            .map(|(_, p)| p[1]);
        let (lo, hi) = middle.fold((255u8, 0u8), |(a, b), v| (a.min(v), b.max(v)));
        hi.saturating_sub(lo)
    }
}

/// The check always flies a battle. Light, camera and preset choices are kept.
fn battle_args(args: &[String]) -> Vec<String> {
    let mut out = vec!["--battle".to_owned()];
    let mut rest = args.iter();
    while let Some(a) = rest.next() {
        match a.as_str() {
            "--battle-check" | "--soak" => {
                rest.next();
            }
            "--battle" => {}
            _ => out.push(a.clone()),
        }
    }
    out
}

pub fn run(dir: &Path, args: &[String]) -> bool {
    fs::create_dir_all(dir).expect("battle check output");
    let game = Game::new(&battle_args(args));
    let camera = Camera::new(game.opt.time_of_day);
    let mut c = Check {
        game,
        rows: "time,event,source,target,weapon,part,building,x,y,z\n".into(),
        logged: -1.,
        results: Vec::new(),
        notes: Vec::new(),
        launched: HashSet::new(),
        closest: None,
        sane: true,
    };

    // 1. Everyone is in the air over the bay.
    c.run_for(2.);
    let count = |s: &Snapshot, team: Team, role: Role| {
        s.planes
            .iter()
            .filter(|p| p.team == team && p.role == role && p.status == Status::Flying)
            .count()
    };
    let n = [
        count(c.snap(), Team::Blue, Role::Fighter),
        count(c.snap(), Team::Red, Role::Fighter),
        count(c.snap(), Team::Blue, Role::Awacs),
        count(c.snap(), Team::Red, Role::Awacs),
    ];
    c.report(
        "formation",
        n == [4, 4, 1, 1],
        format!("blue, red, AWACS {n:?}"),
    );
    let running = c.time();
    c.report(
        "simulation",
        (running - 2.).abs() < 0.1,
        format!("battle clock {running:.2} s after 2 s"),
    );
    let spread = camera.shot(&c.game, &dir.join("01-bay.png"));
    c.report("01-bay.png", spread > 24, format!("spread {spread}"));

    // 2. One press, one edge: the radar must be off after a two-tick frame.
    let before = c.snap().player().radar;
    c.tap(&[Key::AltLeft, Key::KeyT]);
    c.run_for(0.5);
    let off = c.snap().player().radar;
    let linked = c.battle().scope.tracks.iter().filter(|t| t.relay).count();
    c.report(
        "radar key",
        before && !off,
        format!("on {before} then {off}"),
    );
    c.report(
        "AWACS link",
        !off && linked > 0,
        format!("{linked} relayed tracks with own radar off"),
    );
    c.tap(&[Key::AltLeft, Key::KeyT]);
    c.run_for(0.5);
    let on = c.snap().player().radar;
    c.report("radar key again", on, format!("on {on}"));

    // 3. Pause holds the whole battle.
    c.tap(&[Key::Space]);
    let held = c.time();
    c.run_for(0.5);
    let same = c.time() == held;
    c.tap(&[Key::Space]);
    c.run_for(0.1);
    let moved = c.time() > held;
    c.report(
        "pause",
        same && moved,
        format!("held {same}, resumed {moved}"),
    );

    // 4. Gun is a hold, flares are one press.
    let gun = c.snap().player().gun;
    c.game.press(Key::Enter);
    c.run_for(0.5);
    c.game.keys.remove(&Key::Enter);
    c.run_for(0.1);
    let fired = c.snap().player().gun;
    c.run_for(0.5);
    let after = c.snap().player().gun;
    c.report(
        "gun",
        fired < gun && after == fired,
        format!("{gun} to {fired}, then {after}"),
    );
    let flares = c.snap().player().flares;
    c.tap(&[Key::Backspace]);
    c.run_for(0.3);
    let left = c.snap().player().flares;
    c.report("flare", left < flares, format!("{flares} to {left}"));

    // 5. Select and launch through the keys. The gate is our own missile
    //    leaving the rail. Who wins, or how close anyone comes, is only noted.
    let mut locked = false;
    let mut shot: Option<(i32, usize, f32)> = None;
    let mut picture: Option<String> = None;
    let mut next = c.time();
    while c.time() < DEADLINE && c.alive() && !(shot.is_some() && picture.is_some()) {
        let now = c.time();
        let target = hud::tactical::target(c.battle()).map(|t| t.id);
        locked |= target.is_some();
        if now >= next {
            next = now + 0.5;
            let key = match hud::tactical::best_missile(c.battle()) {
                Some(Kind::Radar) => Some(Key::Digit1),
                Some(Kind::Infrared) => Some(Key::Digit2),
                _ => None,
            };
            if target.is_none() {
                c.tap(&[Key::Tab]);
            } else if let (Some(key), None) = (key, shot) {
                let rounds = |c: &Check| {
                    let p = c.snap().player();
                    i32::from(p.fox) + i32::from(p.ir)
                };
                let (had, seen) = (rounds(&c), c.launched.len());
                c.tap(&[Key::AltLeft, key]);
                c.frame();
                c.frame();
                let used = had - rounds(&c);
                // A contact at the edge of the envelope can be refused. Retry.
                if used > 0 {
                    shot = Some((used, c.launched.len() - seen, now));
                }
            }
        }
        // The earliest moment of the engagement with an enemy in the frame.
        if picture.is_none() {
            let near = hud::tactical::nearest_in_view(&c.game.s, c.game.opt, ASPECT);
            let away = shot.is_some_and(|v| c.time() > v.2 + 0.5);
            picture = match near {
                Some(d) if away => Some(format!("own missile away, enemy in view at {d:.0} m")),
                Some(d) if d < CONTACT => Some(format!("enemy in view at {d:.0} m")),
                _ => None,
            };
            if let Some(why) = &picture {
                let (text, spread) = (
                    format!("02-contact.png at {:.2} s: {why}", c.time()),
                    camera.shot(&c.game, &dir.join("02-contact.png")),
                );
                c.report("02-contact.png", spread > 24, format!("spread {spread}"));
                c.note(text);
            }
        }
        let time = c.time();
        c.frame();
        if c.time() <= time {
            c.note(format!("battle clock stopped at {time:.2} s"));
            break;
        }
    }
    if picture.is_none() {
        let spread = camera.shot(&c.game, &dir.join("02-contact.png"));
        c.report("02-contact.png", spread > 24, format!("spread {spread}"));
        let text = format!(
            "02-contact.png at {:.2} s: no enemy came into view, last frame of the pass",
            c.time()
        );
        c.note(text);
    }
    c.report("target key", locked, format!("locked {locked}"));
    c.report(
        "missile",
        shot.is_some_and(|v| v.0 == 1 && v.1 == 1),
        shot.map_or("never launched".into(), |v| {
            format!("{} used, {} in flight, at {:.1} s", v.0, v.1, v.2)
        }),
    );
    // Follow the shots for the event log.
    c.run_for(12.);
    let launches = c
        .rows
        .lines()
        .filter(|r| r.contains(",Launch,1,"))
        .filter(|r| r.contains(",Radar,") || r.contains(",Infrared,"))
        .count();
    let events = c.rows.lines().count() - 1;
    c.report(
        "event log",
        launches > 0,
        format!("{events} events, {launches} missiles launched by the player"),
    );
    let sane = c.sane;
    c.report("snapshot health", sane, format!("{:.1} s flown", c.time()));
    let text = c.closest.map_or(
        "no enemy fighter in view during the pass".into(),
        |(d, t)| format!("closest enemy in view {d:.0} m at {t:.2} s"),
    );
    c.note(text);
    let me = c.snap().player();
    let text = format!("player at the end: {:?}, hull {:.2}", me.status, me.hp);
    c.note(text);

    // 6. Restart.
    if c.game.s.paused {
        c.game.s.paused = false;
    }
    c.tap(&[Key::KeyR]);
    let p = *c.snap().player();
    let fresh = c.time() < 0.1 && p.status == Status::Flying && p.hp == 1.;
    c.report("restart", fresh, format!("battle clock {:.2} s", c.time()));

    // 7. Ground weapons leave the racks. The shots themselves are the evidence.
    let away = |c: &Check, kind: Kind| {
        let s = c.snap();
        s.shots.iter().any(|p| p.owner == PLAYER && p.kind == kind)
    };
    let had = *c.snap().player();
    c.tap(&[Key::AltLeft, Key::Digit4]);
    c.run_for(0.3);
    let left = c.snap().player().bombs;
    let falling = away(&c, Kind::Bomb);
    c.report(
        "bomb",
        left + 1 == had.bombs && falling,
        format!("{} to {left}, falling {falling}", had.bombs),
    );
    c.run_for(1.);
    c.tap(&[Key::AltLeft, Key::Digit3]);
    c.run_for(0.3);
    let left = c.snap().player().ag;
    let flying = away(&c, Kind::Ground);
    c.report(
        "ground missile",
        left + 1 == had.ag && flying,
        format!("{} to {left}, in flight {flying}", had.ag),
    );

    // 8. Leave to solo flight.
    c.tap(&[Key::AltLeft, Key::KeyB]);
    let asked = c.game.s.battle.is_some();
    c.tap(&[Key::AltLeft, Key::KeyB]);
    let solo = c.game.s.battle.is_none() && c.game.s.live;
    let tick = c.game.s.cur().tick;
    c.run_for(1.);
    let flying = c.game.s.cur().tick >= tick + 118 && !c.game.s.finished();
    c.report(
        "leave battle",
        asked && solo && flying,
        format!("asked first {asked}, solo {solo}, still flying {flying}"),
    );

    let failed = c.results.iter().filter(|r| !r.1).count();
    let mut text = format!(
        "SkyArc Dev battle check   {} checks, {failed} failed\n",
        c.results.len()
    );
    for (name, ok, detail) in &c.results {
        writeln!(
            text,
            "{}  {name}   {detail}",
            if *ok { "PASS" } else { "FAIL" }
        )
        .unwrap();
    }
    for note in &c.notes {
        writeln!(text, "NOTE  {note}").unwrap();
    }
    fs::write(dir.join("battle-check.txt"), text).unwrap();
    fs::write(dir.join("events.csv"), &c.rows).unwrap();
    println!("{} checks, {failed} failed", c.results.len());
    failed == 0
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn the_check_starts_a_battle_without_being_asked() {
        let args = ["--battle-check", "out", "--night", "--preset", "5"].map(String::from);
        let game = Game::new(&battle_args(&args));
        assert!(game.s.battle.is_some() && game.s.live);
        assert_eq!(game.s.demo, 4);
        assert_eq!(game.opt.time_of_day, gpu::TimeOfDay::Night);
        let game = Game::new(&battle_args(&args[..2]));
        assert!(game.s.battle.is_some() && game.s.demo == crate::BATTLE);
    }
}
