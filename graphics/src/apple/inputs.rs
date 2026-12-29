//! Static scene inputs shared by every native pass: the textures, samplers and
//! block grid that gpu.rs binds in group 0 (plus group 1's comparison sampler).
//! Data and formats mirror gpu.rs `Scene::build` and hud::instrument_font.
use super::render::{allocate_texture, buffer};
use metal::*;

/// Metal slots, identical for vertex and fragment stages.
pub(super) mod slot {
    pub const NOISE: u64 = 0;
    pub const HEIGHT: u64 = 1;
    pub const LETTERS: u64 = 2;
    pub const GROVE: u64 = 3;
    pub const RIDGE_MASK: u64 = 4;
    pub const TWILIGHT: u64 = 11;
    pub const REPEAT: u64 = 0;
    pub const SHADOW: u64 = 1;
    pub const BLOCKS: u64 = 4;
}

const GROVE_SIDE: u32 = 1024;
const LETTERS_SIZE: [u32; 2] = [512, 288];
const NOISE_SIDE: u32 = 256;

pub(super) struct Inputs {
    noise: Texture,
    height: Texture,
    letters: Texture,
    grove: Texture,
    ridge_mask: Texture,
    twilight: Texture,
    repeat: SamplerState,
    shadow: SamplerState,
    blocks: Buffer,
    #[cfg(skyarc_dusk_grid)]
    pub(super) dusk_bytes: u32,
}

fn upload(
    d: &DeviceRef,
    name: &str,
    [w, h]: [u32; 2],
    fmt: MTLPixelFormat,
    texel: usize,
    data: &[u8],
) -> Result<Texture, String> {
    let row = w as usize * texel;
    if data.len() != row * h as usize {
        return Err(format!("{name}: {} bytes for {w}x{h}x{texel}", data.len()));
    }
    let td = TextureDescriptor::new();
    td.set_texture_type(MTLTextureType::D2);
    td.set_pixel_format(fmt);
    td.set_width(w.into());
    td.set_height(h.into());
    td.set_mipmap_level_count(1);
    td.set_storage_mode(MTLStorageMode::Shared);
    td.set_usage(MTLTextureUsage::ShaderRead);
    let tex = allocate_texture(d, &td).ok_or_else(|| format!("{name}: allocation failed"))?;
    tex.set_label(name);
    tex.replace_region(
        MTLRegion::new_2d(0, 0, w.into(), h.into()),
        0,
        data.as_ptr().cast(),
        row as u64,
    );
    Ok(tex)
}

fn side(name: &str, len: usize) -> Result<u32, String> {
    let s = (len as f64).sqrt().round() as usize;
    (s * s == len && s > 0)
        .then_some(s as u32)
        .ok_or_else(|| format!("{name}: {len} texels is not square"))
}

/// gpu.rs: Rg8Unorm 256², channel 1 is the seed table read at a fixed offset.
fn noise() -> Vec<u8> {
    let seed = crate::vapour::seed();
    (0..65536)
        .flat_map(|i| {
            [
                seed[i],
                seed[(((i / 256 + 17) % 256) * 256) + (i + 37) % 256],
            ]
        })
        .collect()
}

fn sampler(d: &DeviceRef, repeat: bool) -> SamplerState {
    let sd = SamplerDescriptor::new();
    sd.set_min_filter(MTLSamplerMinMagFilter::Linear);
    sd.set_mag_filter(MTLSamplerMinMagFilter::Linear);
    sd.set_mip_filter(MTLSamplerMipFilter::NotMipmapped);
    let mode = if repeat {
        MTLSamplerAddressMode::Repeat
    } else {
        MTLSamplerAddressMode::ClampToEdge
    };
    sd.set_address_mode_s(mode);
    sd.set_address_mode_t(mode);
    sd.set_address_mode_r(mode);
    if !repeat {
        // wgpu CompareFunction::LessEqual: ref <= stored passes.
        sd.set_compare_function(MTLCompareFunction::LessEqual);
    }
    d.new_sampler(&sd)
}

// Reflection, ship and tree headers and the paving tail are addressed
// directly in the Metal libraries. Block offsets must fit exactly in f32.
// Only the CPU survey writer constructs the variable cell lists.
fn valid_grid_layout(blocks: &[[f32; 4]]) -> bool {
    const FLEET: usize = 768 * 768;
    const TAIL: usize = 2 * 4 + 128 * 128;
    if !(FLEET + 1 + TAIL..1 << 24).contains(&blocks.len()) {
        return false;
    }
    let [count, columns, grid, _] = blocks[FLEET];
    if count == 0. {
        return true;
    }
    let n = count as usize;
    n > 0 && n < blocks.len() && n as f32 == count
        && columns == (n as f64).sqrt().ceil() as f32
        && grid == (FLEET + 1 + n) as f32
        && FLEET + 1 + n + 192 * 192 + TAIL <= blocks.len()
}

#[test]
fn grid_layout_covers_ship_cells_and_fixed_tail() {
    const FLEET: usize = 768 * 768;
    let mut grid = vec![[0.; 4]; FLEET + 1 + 8 + 128 * 128];
    assert!(!valid_grid_layout(&[]));
    assert!(!valid_grid_layout(&grid[..grid.len() - 1]));
    assert!(valid_grid_layout(&grid));
    grid[FLEET] = [2., 2., (FLEET + 3) as f32, 0.];
    assert!(!valid_grid_layout(&grid));
    grid.resize(grid.len() + 2 + 192 * 192, [0.; 4]);
    assert!(valid_grid_layout(&grid));
    assert!(!valid_grid_layout(&grid[..grid.len() - 1]));
    grid[FLEET][2] += 1.;
    assert!(!valid_grid_layout(&grid));
    grid[FLEET][0] = f32::NAN;
    assert!(!valid_grid_layout(&grid));
}

impl Inputs {
    pub fn new(
        d: &DeviceRef,
        heights: &[f32],
        ridge: &[[u8; 4]],
        blocks: &[[f32; 4]],
        #[cfg(skyarc_dusk_grid)] dusk: &[u32],
    ) -> Result<Self, String> {
        if !valid_grid_layout(blocks) {
            return Err(format!("incomplete city and vessel grid: {} rows", blocks.len()));
        }
        let n = NOISE_SIDE;
        let noise = upload(d, "noise", [n, n], MTLPixelFormat::RG8Unorm, 2, &noise())?;
        let hs = crate::world::NODES as u32;
        if heights.len() != (hs * hs) as usize {
            return Err(format!("height: {} samples, want {hs}²", heights.len()));
        }
        let height = upload(
            d,
            "height",
            [hs, hs],
            MTLPixelFormat::R32Float,
            4,
            bytemuck::cast_slice(heights),
        )?;
        let letters = upload(
            d,
            "Instrument atlas",
            LETTERS_SIZE,
            MTLPixelFormat::R8Unorm,
            1,
            include_bytes!("../../assets/flight.a8"),
        )?;
        let grove = upload(
            d,
            "grove",
            [GROVE_SIDE; 2],
            MTLPixelFormat::RGBA8Unorm,
            4,
            include_bytes!("../../assets/grove.rgba8"),
        )?;
        let s = side("ridge mask", ridge.len())?;
        let ridge_mask = upload(
            d,
            "ridge mask",
            [s, s],
            MTLPixelFormat::RGBA8Unorm,
            4,
            bytemuck::cast_slice(ridge),
        )?;
        let twilight = upload(
            d, "Map-fixed twilight clouds", [crate::world::lighting::CLOUD_SIDE;2],
            MTLPixelFormat::RG8Unorm, 2, crate::world::lighting::CLOUDS,
        )?;
        #[cfg(not(skyarc_dusk_grid))]
        let blocks = buffer(d, bytemuck::cast_slice(blocks))
            .ok_or_else(|| "blocks: allocation failed".to_string())?;
        // Keep the complete original prefix, including its fixed paving tail.
        // The uniform block count always refers to this prefix alone.
        #[cfg(skyarc_dusk_grid)]
        let (blocks, dusk_bytes) = {
            let grid: &[u8] = bytemuck::cast_slice(blocks);
            let extra: &[u8] = bytemuck::cast_slice(dusk);
            let size = grid.len() + extra.len();
            let extended = if extra.is_empty() { None } else {
                super::render::shared(d, size as u64).ok()
            };
            if let Some(buffer) = extended {
                // SAFETY: fresh CPU-visible buffer of exactly size bytes, no
                // encoder owns it yet. Both slices are independent of it.
                unsafe {
                    let ptr = buffer.contents().cast::<u8>();
                    std::ptr::copy_nonoverlapping(grid.as_ptr(), ptr, grid.len());
                    std::ptr::copy_nonoverlapping(extra.as_ptr(), ptr.add(grid.len()), extra.len());
                }
                eprintln!("SkyArc DuskGrid upload base={} extra={} total={size}", grid.len(), extra.len());
                (buffer, size as u32)
            } else {
                if !extra.is_empty() {
                    eprintln!("SkyArc DuskGrid disabled: shared allocation");
                }
                (buffer(d, grid).ok_or_else(|| "blocks: allocation failed".to_string())?, 0)
            }
        };
        blocks.set_label("City reflection grid");
        Ok(Self {
            noise,
            height,
            letters,
            grove,
            ridge_mask,
            twilight,
            repeat: sampler(d, true),
            shadow: sampler(d, false),
            blocks,
            #[cfg(skyarc_dusk_grid)]
            dusk_bytes,
        })
    }

    pub fn bind(&self, enc: &RenderCommandEncoderRef) {
        let textures = [
            (slot::NOISE, &self.noise),
            (slot::HEIGHT, &self.height),
            (slot::LETTERS, &self.letters),
            (slot::GROVE, &self.grove),
            (slot::RIDGE_MASK, &self.ridge_mask),
            (slot::TWILIGHT, &self.twilight),
        ];
        for (i, t) in textures {
            enc.set_vertex_texture(i, Some(t));
            enc.set_fragment_texture(i, Some(t));
        }
        for (i, s) in [(slot::REPEAT, &self.repeat), (slot::SHADOW, &self.shadow)] {
            enc.set_vertex_sampler_state(i, Some(s));
            enc.set_fragment_sampler_state(i, Some(s));
        }
        enc.set_vertex_buffer(slot::BLOCKS, Some(&self.blocks), 0);
        enc.set_fragment_buffer(slot::BLOCKS, Some(&self.blocks), 0);
    }
}
