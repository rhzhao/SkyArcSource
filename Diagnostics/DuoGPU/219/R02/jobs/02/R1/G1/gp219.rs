// GP219-v1. Only GP capture frames replay unblended color(0). Opaque
// color passes share one command, library, snapshot and reversed depth rule.
use super::lab218;
use metal::*;
use std::cell::Cell;
use std::{
    fs::File,
    io::{self, Write},
    path::Path,
};

pub(super) const FORMAT: MTLPixelFormat = MTLPixelFormat::RG32Float;

fn active() -> bool {
    matches!(lab218::arm(), lab218::Arm::GP)
}

pub(super) struct Targets {
    pub(super) primary: Texture,
    pub(super) requested: Cell<bool>,
    pub(super) poses: Cell<Option<Vec<[f32; 11]>>>,
    pub(super) ready: Cell<bool>,
}
impl Targets {
    pub(super) fn new(d: &DeviceRef, size: [u32; 2]) -> Option<Option<Self>> {
        if !active() {
            return Some(None);
        }
        let desc = TextureDescriptor::new();
        desc.set_pixel_format(FORMAT);
        desc.set_width(size[0].into());
        desc.set_height(size[1].into());
        desc.set_usage(MTLTextureUsage::RenderTarget);
        desc.set_storage_mode(MTLStorageMode::Shared);
        let primary = super::render::allocate_texture(d, &desc)?;
        Some(Some(Self {
            primary,
            requested: Cell::new(false),
            poses: Cell::new(None),
            ready: Cell::new(false),
        }))
    }

    pub(super) fn request(&self, capture: bool) {
        self.requested.set(capture);
        self.poses.set(None);
        self.ready.set(false);
    }
}

pub(super) struct Frame<'a> {
    pub(super) serial: usize,
    pub(super) id: usize,
    pub(super) period: u8,
    pub(super) time: f32,
    pub(super) lib: u8,
    pub(super) nora: bool,
    pub(super) cold: bool,
    pub(super) run: &'a Path,
}

impl Frame<'_> {
    // The caller is still in Renderer::draw after this very command's
    // completion. No later encoder can clear the attachment until return.
    pub(super) fn write(
        &self,
        cmd: &CommandBufferRef,
        targets: &Targets,
        file: &Path,
    ) -> io::Result<()> {
        let texture = &targets.primary;
        let (w, h) = (texture.width(), texture.height());
        let lib = self.lib;
        let sha = lab218::lib_sha(lib);
        let resource = lab218::resources();
        if !active()
            || !targets.ready.replace(false)
            || cmd.status() != MTLCommandBufferStatus::Completed
            || !matches!(lib, 1..=4)
            || lab218::actual() != "GP"
            || lab218::requested() != "GP"
            || lab218::lib_origin(lib) != "GP"
            || sha.len() != 64
            || resource.len() != 16
            || texture.pixel_format() != FORMAT
            || w == 0
            || h == 0
        {
            return Err(io::Error::other(
                "GP219 rejected command, attachment or library",
            ));
        }
        let run = self
            .run
            .file_name()
            .and_then(|n| n.to_str())
            .ok_or_else(|| io::Error::other("GP219 invalid run"))?;
        let mut out = File::create_new(file)?;
        writeln!(
            out,
            "GP219v1 {w} {h} {} {} {} {:.5} {lib} {sha} {resource} {} {} {run}",
            self.serial, self.id, self.period, self.time, self.nora as u8, self.cold as u8
        )?;
        // A small stripe avoids another full-sized capture allocation.
        let mut crc = flate2::Crc::new();
        let mut bytes = vec![0u8; (w * 8 * 32) as usize];
        for y in (0..h).step_by(32) {
            let rows = (h - y).min(32);
            texture.get_bytes(
                bytes.as_mut_ptr().cast(),
                w * 8,
                MTLRegion::new_2d(0, y, w, rows),
                0,
            );
            let raw = &bytes[..(w * 8 * rows) as usize];
            crc.update(raw);
            out.write_all(raw)?;
        }
        out.write_all(&crc.sum().to_le_bytes())?;
        out.flush()
    }
}
