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
    gp219_catalog: Option<Box<super::gp219::Catalog>>,
    noise: Texture,
    height: Texture,
    letters: Texture,
    grove: Texture,
    ridge_mask: Texture,
    twilight: Texture,
    repeat: SamplerState,
    shadow: SamplerState,
    blocks: Buffer,
}

fn upload(
    d: &DeviceRef,
    name: &'static str,
    [w, h]: [u32; 2],
    fmt: MTLPixelFormat,
    texel: usize,
    data: &[u8],
) -> Result<Texture, String> {
    let started=super::render::map_cut219::begin();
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
    if let Some(t)=started {
        super::render::map_cut219::event(super::render::map_cut219::Event::Texture{
            start_s:t,name,bytes:data.len(),w,h});
    }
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
    ) -> Result<Self, String> {
        let mut gp219_textures = Vec::new();
        // Observe the actual texel slice, including generated and optional inputs.
        let mut upload = |d:&DeviceRef,name:&'static str,dim:[u32;2],fmt:MTLPixelFormat,
                          stride:usize,bytes:&[u8]| -> Result<Texture,String> {
            let out=super::inputs::upload(d,name,dim,fmt,stride,bytes)?;
            if super::gp219::active() {
                gp219_textures.push((super::gp219::object(&out),serde_json::json!([
                    name,dim,out.pixel_format() as u64,stride,bytes.len(),super::gp219::crc(bytes)
                ])));
            }
            Ok(out)
        };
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
        let blocks = buffer(d, bytemuck::cast_slice(cells))
            .ok_or_else(|| "blocks: allocation failed".to_string())?;
        blocks.set_label("City reflection grid");
        let repeat=sampler(d,true);
        let shadow=sampler(d,false);
        let gp219_catalog=super::gp219::active().then(|| {
            use super::gp219::{Catalog,object,crc};
            Box::new(Catalog{textures:gp219_textures,samplers:[object(&repeat),object(&shadow)],
                grid:(object(&blocks),crc(cells))})
        });
        Ok(Self {
            gp219_catalog,
            noise,
            height,
            letters,
            grove,
            ridge_mask,
            twilight,
            repeat,
            shadow,
            blocks,
        })
    }

    pub(super) fn gp219_uploaded(&self) -> Option<serde_json::Value> {
        let catalog=self.gp219_catalog.as_deref()?;
        Some(serde_json::json!({
            "textures":catalog.textures.iter().map(|(_,v)|v).collect::<Vec<_>>(),
            "blocks":[self.blocks.length(),catalog.grid.1 as u64]
        }))
    }
    pub fn bind(&self, enc: &RenderCommandEncoderRef) {
        let _=self.gp219_bind(enc,false);
    }
    pub(super) fn gp219_bind(&self,enc:&RenderCommandEncoderRef,observe:bool)
        -> Option<serde_json::Value> {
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
            #[cfg(all(test,target_os="macos"))]
            if super::lod01::meshing() { enc.set_mesh_texture(i, Some(t)); }
        }
        let gp219_samplers=[(slot::REPEAT,&self.repeat),(slot::SHADOW,&self.shadow)];
        for (i,s) in gp219_samplers {
            enc.set_vertex_sampler_state(i, Some(s));
            enc.set_fragment_sampler_state(i, Some(s));
            #[cfg(all(test,target_os="macos"))]
            if super::lod01::meshing() { enc.set_mesh_sampler_state(i, Some(s)); }
        }
        #[cfg(all(test,target_os="macos"))]
        if super::lod01::meshing() { enc.set_mesh_buffer(slot::BLOCKS, Some(&self.blocks), 0); }
        enc.set_vertex_buffer(slot::BLOCKS, Some(&self.blocks), 0);
        enc.set_fragment_buffer(slot::BLOCKS, Some(&self.blocks), 0);
        if !observe {return None;}
        self.gp219_catalog.as_ref()?.lookup(&textures,&gp219_samplers,&self.blocks)
    }
}
