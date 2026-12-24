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
    // FX08: spare buffer, and addresses identifying both live shared grids.
    // Compare addresses only. The buffers are retained until after all commands.
    spare217: Option<(Buffer, [usize; 2])>,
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

impl Inputs {
    pub fn new(
        d: &DeviceRef,
        heights: &[f32],
        ridge: &[[u8; 4]],
        blocks: &[[f32; 4]],
        refined217: Option<&[[f32; 4]]>,
    ) -> Result<Self, String> {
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
        let zero = [[0f32; 4]];
        let cells = if blocks.is_empty() { &zero[..] } else { blocks };
        let start217 = std::time::Instant::now();
        let blocks = buffer(d, bytemuck::cast_slice(cells))
            .ok_or_else(|| "blocks: allocation failed".to_string())?;
        let spare217 = if let Some(alt) = refined217 {
            let first = std::time::Instant::now();
            assert_eq!(alt.len(), cells.len());
            let spare = buffer(d, bytemuck::cast_slice(alt))
                .ok_or_else(|| "FX08 refined blocks allocation failed".to_string())?;
            let second = std::time::Instant::now();
            assert_eq!(blocks.length(), std::mem::size_of_val(cells) as u64);
            assert_eq!(blocks.length(), spare.length());
            let identities = [blocks.contents() as usize, spare.contents() as usize];
            assert!(!identities.contains(&0) && identities[0] != identities[1]);
            spare.set_label("City reflection grid FX08 refined");
            eprintln!("FX08 bytes_each={} upload0_ms={:.6} upload1_ms={:.6}",
                blocks.length(), (first-start217).as_secs_f64()*1e3, (second-first).as_secs_f64()*1e3);
            Some((spare, identities))
        } else { None };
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
            spare217,
        })
    }

    pub(super) fn select_bound217(&mut self, requested: bool) -> bool {
        let (other, identity) = self.spare217.as_mut().expect("FX08 missing paired grid");
        if self.blocks.contents() as usize != identity[usize::from(requested)] {
            std::mem::swap(&mut self.blocks, other);
        }
        let live = self.blocks.contents() as usize;
        assert_eq!(live, identity[usize::from(requested)]);
        assert_eq!(other.contents() as usize, identity[usize::from(!requested)]);
        live == identity[1]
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
