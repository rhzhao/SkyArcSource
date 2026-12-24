/// Wind is sampled at the aircraft and can change rapidly in a gust. Keep
/// integrated displacement, not the instantaneous wind times the puff's age.
#[derive(Clone, Copy)]
struct WindSample {
    time: f32,
    wind: Vec3,
    distance: glam::DVec3,
}

const INTERVAL: f32 = 1.2;
const LIFE: f32 = 48.;

#[derive(Default)]
struct History {
    generation: u64,
    winds: VecDeque<WindSample>,
    // Fixed birth positions of emitted forest puffs, by patch and time slot.
    origins: BTreeMap<(i32, i32, i32), Vec3>,
}

thread_local! {
    static HISTORY: RefCell<History> = RefCell::new(History::default());
}

impl History {
    fn update(&mut self, generation: u64, time: f32, wind: Vec3) {
        if self.generation != generation || self.winds.back().is_some_and(|w| time < w.time) {
            *self = Self { generation, ..Self::default() };
        }
        let distance = if let Some(last) = self.winds.back() {
            if last.time == time { return; } // paused, mirror or second eye
            let dt = f64::from(time - last.time);
            last.distance + (last.wind + wind).as_dvec3() * (0.5 * dt)
        } else {
            glam::DVec3::ZERO
        };
        self.winds.push_back(WindSample {time, wind, distance});
        while self.winds.len() > 1 && self.winds[1].time <= time - LIFE {
            self.winds.pop_front();
        }
        self.origins.retain(|&(_, _, index), _| index as f32 * INTERVAL >= time - LIFE - INTERVAL);
    }

    fn travel(&self, born: f32) -> Vec3 {
        let now = self.winds.back().unwrap();
        let i = self.winds.partition_point(|w| w.time <= born);
        let then = if i == 0 {
            // A capture can first see a developed fire. Before the oldest
            // observation only that first wind is available.
            let first = self.winds[0];
            first.distance + first.wind.as_dvec3() * f64::from(born - first.time)
        } else if i == self.winds.len() {
            now.distance
        } else {
            let (a, b) = (self.winds[i-1], self.winds[i]);
            a.distance.lerp(b.distance, f64::from((born - a.time) / (b.time - a.time)))
        };
        (now.distance - then).as_vec3()
    }
}

/// Stable emission times do not depend on which cell is still burning.
/// Each forest puff keeps the centre at which it was emitted. Its density
/// follows live heat, so an extinct or restored patch never emits fresh smoke.
fn column(out: &mut Batch, roots: &[Source], time: f32, history: &mut History, key: (i32,i32), extend: bool) {
    let seed = phase(key.0, key.1);
    let offset = seed * (INTERVAL / std::f32::consts::TAU);
    let k = ((time - offset) / INTERVAL).floor() as i32;
    for i in 0..40 {
        let index = k - i;
        let born = index as f32 * INTERVAL + offset;
        let t = time - born;
        // fire_fx already draws the lower part of a wreck / building column.
        let join = if extend { 6. } else { 0. };
        let fade = ((t - join) / 2.5).clamp(0., 1.) * ((LIFE - t) / 19.).clamp(0., 1.);
        if fade <= 0. { continue; }
        let (mut p, mut heat, mut count) = (Vec3::ZERO, 0., 0_f32);
        for r in roots.iter().filter(|r| r.start <= born) {
            p += r.p;
            heat += r.heat;
            count += 1.;
        }
        if count == 0. { break; }
        let origin = if extend {
            roots[0].p
        } else {
            *history.origins.entry((key.0, key.1, index)).or_insert(p / count)
        };
        let (s, c) = (seed + 1.78 * index as f32).sin_cos();
        let u = t / LIFE;
        let drift = history.travel(born) * (0.45 + 0.48 * u);
        let rise = t * (7.2 - 2.5 * u);
        let curl = Vec3::new(s, 0.28 * c, c) * (1.4 + 0.22 * t);
        let radius = (7. + 2.1 * count.sqrt() + 1.12 * t) * (1. + 0.1 * s);
        let alpha = 0.52 * (heat / count).sqrt() * fade;
        let ash = Vec3::new(0.038, 0.034, 0.031).lerp(Vec3::new(0.215, 0.20, 0.19), u);
        puff(out, origin + Vec3::Y * (8. + rise) + drift + curl, radius, ash, alpha, false);
    }
}

