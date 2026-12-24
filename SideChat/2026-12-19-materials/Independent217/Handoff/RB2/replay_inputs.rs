// Independent reference fragment for future CPU-side probes. Not linked or run.
// Matches 216 Arc49 graphics/src/session.rs::sample for ordinary flight.
// Capture eye.w from the submitted frame when available. Do not synthesize it
// from wall time for maps, an externally driven camera or a replay override.

#[derive(Clone, Copy, Debug)]
pub struct FlightTicks {
    pub previous: u32,
    pub current: u32,
    pub blend_bits: u32,
}

impl FlightTicks {
    pub fn seconds(self) -> Option<f32> {
        let blend = f32::from_bits(self.blend_bits);
        let span = self.current.checked_sub(self.previous)?;
        if !blend.is_finite() || !(0.0..=1.0).contains(&blend) {
            return None;
        }
        Some((self.previous as f32 + span as f32 * blend) / 120.0_f32)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct WaveInput {
    // Final packet input for river/lake or pre-warp swell input for sea.
    // A point on the camera route does not identify a particular wave texel.
    pub x_bits: u32,
    pub z_bits: u32,
    pub time_bits: u32,
}

impl WaveInput {
    pub fn checked(self, sampled_flight: Option<FlightTicks>) -> Option<[f32; 3]> {
        let p = [self.x_bits, self.z_bits, self.time_bits].map(f32::from_bits);
        if !p.iter().all(|x| x.is_finite()) {
            return None;
        }
        if let Some(ticks) = sampled_flight {
            if ticks.seconds()?.to_bits() != self.time_bits {
                return None;
            }
        }
        Some(p)
    }
}

// Reject mismatched buffer lengths before launching. Round-up dispatches
// additionally need a shader-side guard before computing 4*i or 6*i.
// Sizes are counts of float4 entries, not bytes. Zero means skip dispatch.
pub fn probe_samples(input_vec4: usize, output_vec4: usize) -> Option<u32> {
    if input_vec4 % 4 != 0 || output_vec4 % 6 != 0 {
        return None;
    }
    let n = input_vec4 / 4;
    if n != output_vec4 / 6 || n > (u32::MAX / 6) as usize {
        return None;
    }
    Some(n as u32)
}
