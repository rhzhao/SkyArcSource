// JF6-R5-02. Offline profile only. No GPU resources or unsafe casts.
use super::Storage;

pub const SIZE: usize = 768; // 5 float4x4 and 28 float4, including pavement[3]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct UploadKey {
    pub generation: u64,
    pub storage: Storage, // incarnation identifies the allocation, revision the last write
    pub offset: usize,
    pub slot: u32,
}
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Upload {
    key: UploadKey,
    bytes: [u8; SIZE],
}
impl Upload {
    // 218 send() uses the exact same bytemuck slice for both setBytes calls.
    // C03 supplies the final, immutable per-draw source after all overrides.
    pub fn capture(key: UploadKey, vertex: &[u8], fragment: &[u8]) -> Option<Self> {
        if key.slot != 1 || vertex != fragment || key.offset.checked_add(SIZE).is_none() {
            return None;
        }
        Some(Self {
            key,
            bytes: fragment.try_into().ok()?,
        })
    }

    pub(super) fn decode(&self, generation: u64) -> Option<Params> {
        if self.key.generation != generation {
            return None;
        }
        let read = |offset| f32::from_le_bytes(self.bytes[offset..offset + 4].try_into().unwrap());
        let (x, y, z) = (read(320), read(324), read(328));
        Some(Params {
            eye_len: ((x * x + y * y) + z * z).sqrt(),
            origin_w: read(348),
            sun_y: read(356),
            sun_w: read(364),
            gear: read(380), // controls.w, not gear.w
            flap_w: read(412),
            power_w: read(428),
            seat_z: read(584),
            seat_w: read(588),
            pulse: [read(640), read(644)],
            optics_x: read(688),
            canopy_origin_z: read(728),
        })
    }
}

#[derive(Clone, Copy)]
pub(super) struct Params {
    pub eye_len: f32,
    pub origin_w: f32,
    pub sun_y: f32,
    pub sun_w: f32,
    pub gear: f32,
    pub flap_w: f32,
    pub power_w: f32,
    pub seat_z: f32,
    pub seat_w: f32,
    pub pulse: [f32; 2],
    pub optics_x: f32,
    pub canopy_origin_z: f32,
}

#[cfg(test)]
impl Upload {
    pub(super) fn write(&mut self, offset: usize, value: f32) {
        self.bytes[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
    }
    pub(super) fn parts(&self) -> (UploadKey, [u8; SIZE]) {
        (self.key, self.bytes)
    }
}
