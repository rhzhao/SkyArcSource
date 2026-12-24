//! The simulator never receives Web output. Only the independent checker reads both traces.
#![forbid(unsafe_code)]
use sky_sim::{Event, Flight, Frame, Launch, PilotInput, Start, FUEL, HZ, WIDTH};
use std::{str::FromStr, time::Instant};

pub type Result<T> = std::result::Result<T, String>;
pub struct Scenario {
    pub route: u32,
    pub start: Start,
    pub cold: bool,
    pub inputs: Vec<PilotInput>,
}
fn number<T: FromStr>(s: &str) -> Result<T> {
    s.parse().map_err(|_| format!("invalid number {s:?}"))
}
fn pilot(parts: &[&str]) -> Result<PilotInput> {
    let axes: [f64; 3] = [number(parts[1])?, number(parts[2])?, number(parts[3])?];
    if !axes.iter().all(|a| (-1.0..=1.0).contains(a)) {
        return Err("axis outside [-1,1]".into());
    }
    let keys: Vec<_> = parts[4].split('+').collect();
    for k in &keys {
        if !matches!(
            *k,
            "S" | "W" | "A" | "D" | "Q" | "E" | "plus" | "minus" | "X" | "B" | "space" | "-"
        ) || (*k == "-" && keys.len() != 1)
        {
            return Err(format!("unknown key {k}"));
        }
    }
    let down = |key| keys.contains(&key);
    let pair = |a, b| i8::from(down(a)) - i8::from(down(b));
    let event = match parts[5] {
        "-" => Event::None,
        "up" => Event::GearUp,
        "down" => Event::GearDown,
        "auto" => Event::GearAuto,
        "sas" => Event::ToggleSas,
        "hold" => Event::ToggleHold,
        "boost" => Event::ToggleBoost,
        "light" => Event::Fuel(0),
        "standard" => Event::Fuel(1),
        "heavy" => Event::Fuel(2),
        "warm" => Event::Temperature(20),
        "cold" => Event::Temperature(-15),
        k => return Err(format!("unknown event {k}")),
    };
    Ok(PilotInput {
        axes,
        keys: [pair("S", "W"), pair("D", "A"), pair("E", "Q")],
        throttle_rate: 0.45 * f64::from(pair("plus", "minus")),
        air_brake: down("X"),
        wheel_brake: down("space") || down("B"),
        event,
    })
}
impl Scenario {
    pub fn parse(source: &str) -> Result<Self> {
        let mut lines = source.lines();
        let h: Vec<_> = lines.next().ok_or("missing header")?.split(',').collect();
        if h.len() != 13 || !matches!(h[0], "skyarc-1" | "skyarc-cold-1") {
            return Err("bad skyarc-1 header".into());
        }
        let route = number(h[1])?;
        let n = number::<usize>(h[2])?;
        if !(1..=16).contains(&route) || !(1..=216_000).contains(&n) {
            return Err("invalid route or duration".into());
        }
        let speed = number(h[7])?;
        let start = Start {
            launch: Launch {
                xyz: [number(h[3])?, number(h[4])?, number(h[5])?],
                heading_deg: number(h[6])?,
                speed,
                grounded: speed == 0.,
                ground_y: number(h[9])?,
                fuel_fraction: *FUEL
                    .get(number::<usize>(h[10])?)
                    .ok_or("invalid fuel preset")?,
                temperature_delta: number(h[11])?,
            },
            lever: number(h[8])?,
            assisted: match h[12] {
                "1" => true,
                "0" => false,
                _ => return Err("invalid assistance flag".into()),
            },
            approach: route == 8,
        };
        let mut inputs = Vec::with_capacity(n);
        let mut held = PilotInput::default();
        for line in lines {
            let fields: Vec<_> = line.split(',').collect();
            if fields.len() != 6 {
                return Err(format!("bad keyframe {line:?}"));
            }
            let index = number::<usize>(fields[0])?;
            if index >= n || index < inputs.len() || (inputs.is_empty() && index != 0) {
                return Err(format!(
                    "missing, duplicate or out of order keyframe {index}"
                ));
            }
            inputs.resize(index, held);
            held = pilot(&fields)?;
            inputs.push(held);
            held.event = Event::None;
        }
        if inputs.is_empty() {
            return Err("missing input at tick zero".into());
        }
        inputs.resize(n, held);
        let cold = h[0] == "skyarc-cold-1";
        if cold && !start.launch.grounded {
            return Err("cold start requires a parked aircraft".into());
        }
        Ok(Self {
            cold,
            route,
            start,
            inputs,
        })
    }
    pub fn spawn(&self) -> Result<Flight> {
        let mut sim = Flight::new(self.start)?;
        if self.cold && !sim.cold_start() {
            return Err("cold start rejected".into());
        }
        Ok(sim)
    }
    pub fn simulate(&self) -> Result<Run> {
        let mut sim = self.spawn()?;
        let mut frames = Vec::with_capacity(self.inputs.len());
        let mut costs = Vec::with_capacity(self.inputs.len());
        for (i, input) in self.inputs.iter().enumerate() {
            let start = Instant::now();
            let f = sim
                .step(*input)
                .map_err(|e| format!("tick {}: {e}", i + 1))?;
            costs.push(start.elapsed().as_nanos() as u64);
            frames.push(f);
        }
        costs.sort_unstable();
        Ok(Run {
            route: self.route,
            frames,
            total_ns: costs.iter().sum(),
            p95_ns: costs[(costs.len() * 95).div_ceil(100) - 1],
            max_ns: *costs.last().unwrap(),
        })
    }
}
pub struct Run {
    pub route: u32,
    pub frames: Vec<Frame>,
    pub total_ns: u64,
    pub p95_ns: u64,
    pub max_ns: u64,
}
impl Run {
    pub fn encode(&self) -> Vec<u8> {
        let mut bytes = Vec::with_capacity(24 + self.frames.len() * (4 + WIDTH * 8));
        bytes.extend_from_slice(b"SKY08R01");
        for v in [HZ, WIDTH as u32, self.frames.len() as u32, self.route] {
            bytes.extend_from_slice(&v.to_le_bytes());
        }
        for f in &self.frames {
            bytes.extend_from_slice(&f.tick.to_le_bytes());
            for v in f.channels() {
                bytes.extend_from_slice(&v.to_le_bytes());
            }
        }
        bytes
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    const HEAD: &str = "skyarc-1,16,4,137,8.6,9380,0,242,0.38,0,1,0,1\n";
    #[test]
    fn events_are_edges_and_axes_are_held() {
        let s = Scenario::parse(&format!("{HEAD}0,0,0.2,0,S+plus,down\n3,0,0,0,space,-")).unwrap();
        assert_eq!(s.inputs[0].event, Event::GearDown);
        assert_eq!(s.inputs[1].event, Event::None);
        assert_eq!(s.inputs[2].axes[1], 0.2);
        assert_eq!(s.inputs[2].keys[0], 1);
        assert!(s.inputs[3].wheel_brake);
    }
    #[test]
    fn bad_data_is_not_silently_repaired() {
        for bad in [
            "",
            "1,0,0,0,-,-",
            "0,NaN,0,0,-,-",
            "0,0,0,0,-,-\n0,0,0,0,-,-",
            "0,0,0,0,X,unknown",
            "0,0,0,0,Y,-",
        ] {
            assert!(Scenario::parse(&format!("{HEAD}{bad}")).is_err());
        }
    }
}
