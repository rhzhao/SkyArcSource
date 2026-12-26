//! SKY261_C6: clusters of B1, shared vertices and order-safe locality.
//! Standard library only. The search is that of round one: eight tries.
use super::c6_cluster_order as order;


/// How far vertices of different faces may become one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Share {
    /// As loaded.
    None,
    /// Equal bytes, and only triangles of one plane that look the same way,
    /// with their sign. No new common corner across a fold.
    Plane,
    /// Equal bytes.
    Bytes,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Mode {
    pub share: Share,
    pub order: bool,
}
impl Mode {
    /// SKY261_C6. Anything else means: stay as loaded.
    pub fn parse(s: &str) -> Option<Self> {
        let m = |share, order| Some(Self { share, order });
        match s {
            "order" => m(Share::None, true),
            "plane" => m(Share::Plane, false),
            "plane-order" => m(Share::Plane, true),
            "weld" => m(Share::Bytes, false),
            "weld-order" => m(Share::Bytes, true),
            _ => None,
        }
    }
}
pub const STRIDE: usize = 24;
fn word(v: &[u8], i: u32) -> Option<[u32; 6]> {
    let b = v.get(i as usize * STRIDE..(i as usize + 1) * STRIDE)?;
    Some(std::array::from_fn(|k| u32::from_le_bytes([b[k * 4], b[k * 4 + 1], b[k * 4 + 2], b[k * 4 + 3]])))
}
fn xyz(v: &[u8], i: u32) -> Option<[f32; 3]> {
    word(v, i).map(|w| [w[0], w[1], w[2]].map(f32::from_bits))
}
/// Index stream in which equal vertices have one number, the first one used.
pub fn share(v: &[u8], ix: &[u32], how: Share) -> Result<Vec<u32>, String> {
    let nv = v.len() / STRIDE;
    if v.len() % STRIDE != 0 || ix.len() % 3 != 0 || nv >= u32::MAX as usize || ix.iter().any(|&i| i as usize >= nv) {
        return Err("not triangles of 24 byte vertices".into());
    }
    if how == Share::None {
        return Ok(ix.to_vec());
    }
    let mut out = ix.to_vec();
    let key = |i: u32| word(v, i);
    if how == Share::Bytes {
        order::share(nv, &mut out, key, |_, _| true);
        return Ok(out);
    }
    let place = |i: u32| xyz(v, i).map(|p| [p, p]);
    let around = order::Around::new(nv, ix, &place);
    order::share(nv, &mut out, key, |a, i| around.fits(a, i, true));
    Ok(out)
}
