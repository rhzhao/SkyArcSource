//! Solar rays enter the same geometric shell through adjacent 64 m lists.
//! Keep both lists and every original record in order. Only the leading
//! run of boxes *also present* in the preceding cell can be skipped.
const SIDE: usize = 768;
const N: usize = SIDE * SIDE;

fn boxes(grid: &[[f32; 4]], i: usize) -> Option<&[[f32; 4]]> {
    let [start, count, _, _] = grid[i];
    if !(start.is_finite()
        && start.fract() == 0.
        && start >= N as f32
        && count.is_finite()
        && count >= 0.)
    {
        return None;
    }
    let len = (count as usize).checked_mul(3)?;
    let base = start as usize;
    grid.get(..grid.len().checked_sub(16384)?)?
        .get(base..base.checked_add(len)?)
}

fn prefix(this: &[[f32; 4]], prev: &[[f32; 4]]) -> usize {
    // Bound construction cost in arbitrarily dense cells. Finding fewer
    // duplicates affects only work, not the result. Preserve first-hit ties.
    this.chunks_exact(3)
        .take(63)
        .take_while(|a| prev.chunks_exact(3).take(128).any(|b| a[..2] == b[..2]))
        .count()
}

pub(super) fn encode(grid: &mut [[f32; 4]], day: bool) -> Option<usize> {
    if grid.len() < N + 16384 {
        return None;
    }
    // No writes before the last check. In particular a failed layout must
    // not leave another reader with a partially installed data contract.
    let mut changes = Vec::new();
    for i in 0..N {
        let [_, n, _, ceiling] = grid[i];
        if !(0.0..=4095.0).contains(&ceiling) || ceiling.fract() != 0. || !n.is_finite() || n < 0. {
            return None;
        }
        if n < 1. {
            continue;
        }
        let this = boxes(grid, i)?;
        let axis = |pos: usize, step: usize| -> Option<usize> {
            if (day && pos == 0) || (!day && pos == SIDE - 1) {
                return Some(0);
            }
            let neighbour = if day { i - step } else { i + step };
            if grid[neighbour][1] < 1. {
                return Some(0);
            }
            Some(prefix(this, boxes(grid, neighbour)?))
        };
        let x = axis(i % SIDE, 1)?;
        let z = axis(i / SIDE, SIDE)?;
        let key = x + (z << 6);
        if key == 0 {
            continue;
        }
        // An integer <=4095 plus 12 fractional bits fits exactly in f32.
        // town_sun reads u32(ceiling), so its upper bound remains unchanged.
        let packed = ceiling + key as f32 * (1. / 4096.);
        if packed.floor() != ceiling || packed.fract() * 4096. != key as f32 {
            return None;
        }
        changes.push((i, packed));
    }
    for &(i, value) in &changes {
        grid[i][3] = value;
    }
    Some(changes.len())
}
