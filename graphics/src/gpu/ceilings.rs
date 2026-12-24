//! Conservative terrain ceilings in the mips of the height texture. A scene
//! ray skips the exact surface at a march step that is above every nearby
//! post. Level 0 stays bit-identical and no other shader reads a higher mip.
use super::{view, world, Gpu};
use wgpu::{self as w, util::DeviceExt};

/// Same value as RELIEF_CEILING_LEVEL in reflections.wgsl. 8 posts, 128 m.
const LEVEL: u32 = 3;
/// Metres above the posts, far more than the rounding of an interpolated bed.
const MARGIN: f32 = 1.;

/// All mips, finest first. Cell i of level k covers posts i*2^k-1 to
/// (i+1)*2^k+1: both ends of its last triangles and one post of overscan.
fn pyramid(posts: &[f32], side: usize) -> Vec<f32> {
    assert_eq!(posts.len(), side * side);
    assert!(side > 1 << LEVEL && (side - 1) % (1 << LEVEL) == 0);
    let mut data = Vec::with_capacity(posts.len() * 4 / 3 + 1);
    data.extend_from_slice(posts);
    let mut start = data.len();
    let mut half = (side - 1) / 2;
    let mut rows = vec![0f32; side];
    for z in 0..half {
        // The march also stops at sea level, so no ceiling is below it.
        rows.fill(0.);
        for row in (2 * z).saturating_sub(1)..=(2 * z + 3).min(side - 1) {
            for (high, &h) in rows.iter_mut().zip(&posts[row * side..][..side]) {
                *high = high.max(h);
            }
        }
        for x in 0..half {
            let near = &rows[(2 * x).saturating_sub(1)..=(2 * x + 3).min(side - 1)];
            data.push(near.iter().fold(0f32, |a, &h| a.max(h)) + MARGIN);
        }
    }
    for _ in 1..LEVEL {
        let from = half;
        half /= 2;
        let next = data.len();
        for z in 0..half {
            for x in 0..half {
                let at = start + 2 * z * from + 2 * x;
                let top = data[at].max(data[at + 1]);
                let bottom = data[at + from].max(data[at + from + 1]);
                data.push(top.max(bottom));
            }
        }
        start = next;
    }
    data
}

/// Built from the same posts as the terrain mesh and the solar horizon, once
/// per renderer. A partial height update must refresh these mips as well.
pub(super) fn height_map(gpu: &Gpu, posts: &[f32]) -> w::TextureView {
    let side = world::NODES;
    let data = pyramid(posts, side);
    view(&gpu.device.create_texture_with_data(
        &gpu.queue,
        &w::TextureDescriptor {
            label: Some("terrain heights and ceilings"),
            size: w::Extent3d {
                width: side as u32,
                height: side as u32,
                depth_or_array_layers: 1,
            },
            mip_level_count: LEVEL + 1,
            sample_count: 1,
            dimension: w::TextureDimension::D2,
            format: w::TextureFormat::R32Float,
            usage: w::TextureUsages::TEXTURE_BINDING,
            view_formats: &[],
        },
        w::util::TextureDataOrder::LayerMajor,
        bytemuck::cast_slice(&data),
    ))
}

#[test]
fn ceilings_cover_every_post_their_cell_can_read() {
    const SIDE: usize = 65;
    // Deep sea with isolated peaks, including map edges and cell borders.
    let mut posts = vec![-240f32; SIDE * SIDE];
    for (i, at) in [0, 7, 8, 9, 64, 31 * SIDE + 32, 40 * SIDE + 41, SIDE * SIDE - 1]
        .into_iter()
        .enumerate()
    {
        posts[at] = 300. + 170. * i as f32;
    }
    let data = pyramid(&posts, SIDE);
    assert_eq!(data[..posts.len()], posts[..]);
    let mut start = posts.len();
    for level in 1..=LEVEL {
        let (n, k) = (SIDE >> level, 1usize << level);
        for z in 0..n {
            for x in 0..n {
                let mut high = 0f32;
                for v in (z * k).saturating_sub(1)..=((z + 1) * k + 1).min(SIDE - 1) {
                    for u in (x * k).saturating_sub(1)..=((x + 1) * k + 1).min(SIDE - 1) {
                        high = high.max(posts[v * SIDE + u]);
                    }
                }
                assert_eq!(data[start + z * n + x], high + MARGIN, "{level} {x} {z}");
            }
        }
        start += n * n;
    }
    assert_eq!(start, data.len());
    // wgpu derives mip sizes by shifting the full side, post fence included.
    assert_eq!(world::NODES >> LEVEL, (world::NODES - 1) >> LEVEL);
    assert!(super::SCENE.contains(&format!("const RELIEF_CEILING_LEVEL={LEVEL}u;")));
}
