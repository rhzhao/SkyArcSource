//! Pointer-free C host. One simulation per dedicated stepping thread. A frame
//! can be handed to multiple rendering threads. Eyes never advance the clock.
use sky_replay::Scenario;
use sky_sim::{Event, Flight, PilotInput, Profile};
use std::cell::RefCell;

struct State {
    flight: Flight,
    inputs: std::vec::IntoIter<PilotInput>,
}
thread_local! { static SESSION:RefCell<Option<State>>=const {RefCell::new(None)}; }
#[repr(C)]
#[derive(Default, Clone, Copy)]
pub struct Controls {
    pub axes: [f32; 3],
    pub throttle_rate: f32,
    pub flags: u32,
}
#[repr(C)]
#[derive(Default)]
pub struct Snapshot {
    pub tick: u32,
    pub end: u32,
    pub position: [f32; 3],
    pub attitude: [f32; 4],
    pub speed: f32,
    pub clearance: f32,
    pub lever: f32,
    pub gear: f32,
}
#[no_mangle]
pub extern "C" fn arc_begin(scene: u32, profile: u32) -> u32 {
    SESSION.with(|cell| {
        let mut dest = cell.borrow_mut();
        *dest = None;
        let s = match scene {
            0 => include_str!("../../../fixtures/inputs/00-skimming.csv"),
            1 => include_str!("../../../fixtures/inputs/08-takeoff.csv"),
            2 => include_str!("../../../fixtures/inputs/09-approach.csv"),
            3 => include_str!("../../../fixtures/lessons/rollout.csv"),
            _ => return 0,
        };
        let mode = match profile {
            0 => Profile::Legacy,
            1 => Profile::Arcade,
            2 => Profile::Sim,
            _ => return 0,
        };
        let Ok(s) = Scenario::parse(s) else { return 0 };
        let Ok(mut flight) = Flight::new(s.start) else {
            return 0;
        };
        flight.set_profile(mode);
        let len = s.inputs.len() as u32;
        *dest = Some(State {
            flight,
            inputs: s.inputs.into_iter(),
        });
        len
    })
}
#[no_mangle]
pub extern "C" fn arc_tick(c: Controls) -> Snapshot {
    if c.flags & !31 != 0
        || !c.axes.iter().all(|v| v.is_finite() && v.abs() <= 1.)
        || !c.throttle_rate.is_finite()
        || c.throttle_rate.abs() > 1.
        || c.flags & 24 == 24
    {
        return Snapshot::default();
    }
    SESSION.with(|cell| {
        let mut dest = cell.borrow_mut();
        let Some(state) = dest.as_mut() else {
            return Snapshot::default();
        };
        let input = if c.flags & 1 == 0 {
            let Some(i) = state.inputs.next() else {
                return Snapshot::default();
            };
            i
        } else {
            // A live takeover cannot later splice an old recorded step back in.
            state.inputs = Vec::new().into_iter();
            state.flight.set_interactive(true);
            PilotInput {
                axes: c.axes.map(f64::from),
                throttle_rate: c.throttle_rate.into(),
                air_brake: c.flags & 2 != 0,
                wheel_brake: c.flags & 4 != 0,
                event: match c.flags & 24 {
                    8 => Event::GearUp,
                    16 => Event::GearDown,
                    _ => Event::None,
                },
                ..Default::default()
            }
        };
        let Ok(f) = state.flight.step(input) else {
            *dest = None;
            return Snapshot::default();
        };
        Snapshot {
            tick: f.tick,
            end: f.end as u32,
            position: std::array::from_fn(|i| f.state[i]),
            attitude: std::array::from_fn(|i| f.state[i + 9]),
            speed: f.extra[6] as f32,
            clearance: f.extra[7] as f32,
            lever: f.extra[0] as f32,
            gear: f.state[13],
        }
    })
}
#[no_mangle]
pub extern "C" fn arc_close() {
    SESSION.with(|c| *c.borrow_mut() = None)
}
#[no_mangle]
pub extern "C" fn arc_camera(i: sky_view::EyeInput) -> sky_view::EyeOutput {
    sky_view::arc_eye(i)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn bad_inputs_never_consume_a_tick() {
        let replay = Controls::default();
        assert_eq!(arc_tick(replay).tick, 0);
        assert_eq!(arc_begin(0, 1), 3600);
        assert_eq!(
            arc_tick(Controls {
                flags: 1,
                throttle_rate: f32::NAN,
                ..replay
            })
            .tick,
            0
        );
        assert_eq!(arc_tick(replay).tick, 1);
        assert_eq!(arc_tick(Controls { flags: 1, ..replay }).tick, 2);
        assert_eq!(arc_tick(replay).tick, 0);
        assert_eq!(arc_begin(95, 2), 0);
        arc_close();
    }
}
