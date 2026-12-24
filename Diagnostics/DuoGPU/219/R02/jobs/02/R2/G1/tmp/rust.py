from pathlib import Path
p=Path('gp219.rs')
s=p.read_text()
def replace(a,b):
    global s
    assert s.count(a)==1, a
    s=s.replace(a,b)
replace('fn active() -> bool {', '''use std::sync::{OnceLock, atomic::{AtomicU64, Ordering}};
use serde_json::{json, Value};

type Plane = (&'static str, u8, &'static str, &'static str);
// Filled at assembly only for the independent diagnostic bundle.
const EXTRA: &[Plane] = &[];
static SELECTED: OnceLock<&'static str> = OnceLock::new();

pub(super) fn configure(args: &[String], mode: &str, gp: bool) -> bool {
    let mut values = args.iter().enumerate().filter(|(_,k)| *k == "--gp219-plane");
    let east = args.iter().filter(|k| *k == "--gp219-east-window").count();
    if east > 1 || (east == 1 && (!gp || mode != "nora-photos")) {
        return false;
    }
    let Some((pos,_)) = values.next() else { return true };
    if !gp || values.next().is_some() { return false; }
    let Some(name) = args.get(pos+1) else { return false; };
    let Some(row) = EXTRA.iter().find(|item| item.0 == name.as_str()) else { return false; };
    SELECTED.set(row.0).is_ok()
}

pub(super) fn shader(src: &str) -> bool {
    if SELECTED.get().is_some() {
        src.contains("struct G3Observation {")
    } else {
        src.contains("struct GP219 {")
    }
}

#[allow(dead_code)]
pub(super) fn pick(lib: lab218::Lib, default: lab218::Pick) -> lab218::Pick {
    let Some(&plane) = SELECTED.get() else { return default; };
    if !active() || lib == lab218::Lib::Raster || !lab218::lib_sha(lib as u8).is_empty() {
        return default;
    }
    let &(_,_,sha,src) = EXTRA.iter().find(|item| item.0 == plane && item.1 == lib as u8)
        .expect("GP219 incomplete assembly");
    lab218::Pick { src, sha, origin: "GP", note: "" }
}

pub(super) fn crc<T: bytemuck::Pod>(data: &[T]) -> u32 {
    let mut c = flate2::Crc::new();
    c.update(bytemuck::cast_slice(data));
    c.sum()
}

pub(super) fn generation() -> u64 {
    static NEXT: AtomicU64 = AtomicU64::new(1);
    NEXT.fetch_add(1, Ordering::Relaxed)
}

pub(super) fn mesh(m: &crate::world::Mesh) -> [u32; 3] {
    if !active() { return [0; 3]; }
    let mut c = flate2::Crc::new();
    c.update(bytemuck::cast_slice(&[m.cut, m.glass_start, m.casters.start, m.casters.end]));
    for rows in [&m.tiles, &m.scenery] {
        c.update(&rows.len().to_le_bytes());
        for t in rows {
            c.update(&t.id.to_le_bytes());
            c.update(bytemuck::cast_slice(&t.center.to_array()));
            c.update(bytemuck::cast_slice(&[t.radius, t.reach]));
            c.update(bytemuck::cast_slice(&[t.far.start, t.far.end]));
        }
    }
    [crc(&m.vertices), crc(&m.indices), c.sum()]
}

pub(super) fn active() -> bool {''')
replace('    pub(super) ready: Cell<bool>,','''    pub(super) before: Cell<Option<Value>>,
    verified: Cell<Option<Value>>,
    command: Cell<usize>,''')
replace('            ready: Cell::new(false),','''            before: Cell::new(None),
            verified: Cell::new(None),
            command: Cell::new(0),''')
replace('    pub(super) fn request(&self, capture: bool) {','''    pub(super) fn request(&self, cmd: &CommandBufferRef, capture: bool) {''')
replace('        self.ready.set(false);','''        self.before.set(None);
        self.verified.set(None);
        self.command.set(if capture { cmd as *const CommandBufferRef as usize } else { 0 });
    }

    pub(super) fn confirm(&self, cmd: &CommandBufferRef, main: Option<Value>,
                          cars: &[[f32; 11]], n: u64) {
        self.verified.set(None);
        let (Some(mut stamp),Some(main),Some(raw)) =
            (self.before.take(),main,self.poses.take()) else { return; };
        if self.command.get() != cmd as *const CommandBufferRef as usize ||
            stamp != main || cars.len() as u64 != n ||
            bytemuck::cast_slice::<_,u8>(&raw) != bytemuck::cast_slice::<_,u8>(cars) {
            return;
        }
        stamp["traffic"] = json!([n,crc(cars) as u64]);
        self.verified.set(Some(stamp));''')
replace('''        if !active()
            || !targets.ready.replace(false)''','''        let stamp = targets.verified.take().ok_or_else(||
            io::Error::other("GP219 replay missing or scene/pose/trace generation changed"))?;
        let town = stamp["town"].as_u64().unwrap_or(0) as u8;
        if !active()
            || !targets.requested.replace(false)
            || targets.command.replace(0) != cmd as *const CommandBufferRef as usize
            || stamp["library"] != lib || stamp["period"] != self.period
            || (town != lib && !(self.period == 3 && town == 5 && lib == 1))
            || lab218::lib_origin(town) != "GP"
            || lab218::lib_sha(town).len() != 64
            || lab218::partial() != ""''')
replace('''        out.flush()''','''        out.flush()?;
        let meta = json!({
            "schema": "GP219-R2", "run": run, "serial": self.serial, "shot": self.id,
            "cold": self.cold, "plane": SELECTED.get().copied().unwrap_or("D"),
            "resources": resource, "seal": lab218::seal(),
            "library_sha256": sha, "town_sha256": lab218::lib_sha(town),
            "payload_crc32": crc.sum(), "same_command": true, "inputs": stamp,
        });
        // This records observed inputs only. It never fabricates publisher
        // tokens for independent lighting/AS/visibility producers.
        let mut receipt = File::create_new(file.with_extension("gp219.json"))?;
        serde_json::to_writer(&mut receipt, &meta).map_err(io::Error::other)?;
        receipt.flush()''')
p.write_text(s)
