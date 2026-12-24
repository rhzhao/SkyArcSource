//! Duo219 R4dyn · C01 · publication evidence for the --dynamic219 diagnostic.
//!
//! std only. Reads the CPU arrays at the real upload sites and the sizes of
//! the real GPU objects, and turns them into prefixed JSON lines. It writes
//! no file and keeps no global state. Nothing here runs unless a `Collector`
//! is constructed, which happens only for `--dynamic219` in a photo trial.
//!
//! A generation number someone reports about itself is never evidence here.
//! It goes on a `claimed` line that the offline comparison only displays.
#![allow(dead_code)]

use std::fmt::Write;

pub const PREFIX: &str = "PUB219 ";
const MAX_CLASSES: usize = 256;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Mode {
    Base,
    Remove,
    Move,
    Rebuild,
    Paint,
    Undo,
    Redo,
    Reject,
}

impl Mode {
    pub fn name(self) -> &'static str {
        match self {
            Self::Base => "base",
            Self::Remove => "remove",
            Self::Move => "move",
            Self::Rebuild => "rebuild",
            Self::Paint => "paint",
            Self::Undo => "undo",
            Self::Redo => "redo",
            Self::Reject => "reject",
        }
    }

    /// C05 owns `--dynamic219` parsing. This only maps the agreed names.
    pub fn from_name(name: &str) -> Option<Mode> {
        [
            Self::Base,
            Self::Remove,
            Self::Move,
            Self::Rebuild,
            Self::Paint,
            Self::Undo,
            Self::Redo,
            Self::Reject,
        ]
        .into_iter()
        .find(|m| m.name() == name)
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Channel {
    Main,
    Mirror,
    Shadow,
    Blas,
    Material,
    Light,
    View,
    Stream,
}

impl Channel {
    pub fn name(self) -> &'static str {
        match self {
            Self::Main => "main",
            Self::Mirror => "mirror",
            Self::Shadow => "shadow",
            Self::Blas => "blas",
            Self::Material => "material",
            Self::Light => "light",
            Self::View => "view",
            Self::Stream => "stream",
        }
    }
}

/// World-space box supplied by the mesh revision (old site, new site).
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Region {
    pub name: &'static str,
    pub lo: [f32; 3],
    pub hi: [f32; 3],
}

impl Region {
    fn holds(&self, p: [f32; 3]) -> bool {
        (0..3).all(|k| p[k] >= self.lo[k] && p[k] <= self.hi[k])
    }
}

/// Two independent digests and a count. `ordered` changes when the order
/// changes; `set` does not. A false match needs both to collide at once.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Digest {
    pub count: u64,
    pub ordered: u64,
    pub set: u64,
}

fn fnv(mut h: u64, bytes: &[u8]) -> u64 {
    for &b in bytes {
        h = (h ^ u64::from(b)).wrapping_mul(0x0000_0100_0000_01b3);
    }
    h
}

fn mix(mut x: u64) -> u64 {
    x = (x ^ (x >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    x ^ (x >> 31)
}

impl Digest {
    const SEED: u64 = 0xcbf2_9ce4_8422_2325;

    pub fn push(&mut self, item: &[u8]) {
        let own = fnv(Self::SEED, item);
        if self.count == 0 {
            self.ordered = Self::SEED;
        }
        self.ordered = fnv(self.ordered, &own.to_le_bytes());
        // A different function of the item, summed, so it ignores order.
        self.set = self.set.wrapping_add(mix(own ^ 0x9e37_79b9_7f4a_7c15));
        self.count += 1;
    }

    fn json(&self) -> String {
        format!(
            "{{\"n\":{},\"h\":\"{:016x}\",\"m\":\"{:016x}\"}}",
            self.count, self.ordered, self.set
        )
    }
}

fn quote(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            c if (c as u32) < 0x20 => {
                let _ = write!(out, "\\u{:04x}", c as u32);
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// What one frame showed about a pass or a light.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Obs {
    /// Observed taking part, with a count (tiles, instances, triangles).
    Yes(u64),
    /// Observed not taking part.
    No,
    /// Not read. Never a pass; the comparison reports it as unobserved.
    Unknown,
}

/// One saved image and the frame that produced it.
pub struct Shot<'a> {
    /// Image number in the order the main thread assigned.
    pub image: u32,
    /// One of the unified view names.
    pub view: &'a str,
    /// Serial of the command buffer that rendered the image.
    pub serial: u64,
    /// Every float of the uniform block uploaded for this frame.
    pub uniforms: &'a [f32],
    /// CRC-32 of the encoded PNG bytes, once the file is written.
    pub crc32: Option<u32>,
    /// The view-projection and eye this frame really used, bit for bit.
    pub pose: &'a [f32],
    /// Frustum planes of this frame, in the frame of `origin`. A point `q`
    /// is inside when `n.q + w >= 0` for every plane. Empty: not supplied.
    pub planes: &'a [[f32; 4]],
    pub origin: [f32; 3],
    /// Passes and independent lights of this frame, by agreed key.
    pub states: &'a [(&'a str, Obs)],
}

/// At most this many regions; `old` first, `new` second.
pub const MAX_REGIONS: usize = 8;

pub struct Collector {
    mode: Mode,
    build: u32,
    regions: Vec<Region>,
    lines: Vec<String>,
    content: u32,
    /// Running seal over every content line: what has been published so far.
    published: Digest,
    /// Centroids of faces inside a region, for frustum counts per image.
    kept: Vec<(Channel, u8, [f32; 3])>,
    shots: u32,
}

impl Collector {
    /// `edit` is the mode name C05 parsed: base, remove, move, rebuild,
    /// paint, undo, redo or reject. Anything else is refused.
    pub fn new(edit: &str, build: u32, regions: &[Region]) -> Result<Self, String> {
        let mode = Mode::from_name(edit).ok_or_else(|| format!("unknown edit {edit:?}"))?;
        if regions.len() > MAX_REGIONS {
            return Err(format!("{} regions, at most {MAX_REGIONS}", regions.len()));
        }
        let mut c = Self {
            mode,
            build,
            regions: regions.to_vec(),
            lines: Vec::new(),
            content: 0,
            published: Digest::default(),
            kept: Vec::new(),
            shots: 0,
        };
        let mut boxes = String::new();
        for (i, r) in c.regions.iter().enumerate() {
            let _ = write!(
                boxes,
                "{}{{\"name\":{},\"lo\":[{},{},{}],\"hi\":[{},{},{}]}}",
                if i == 0 { "" } else { "," },
                quote(r.name),
                r.lo[0],
                r.lo[1],
                r.lo[2],
                r.hi[0],
                r.hi[1],
                r.hi[2]
            );
        }
        c.line("start", &format!("\"schema\":2,\"regions\":[{boxes}]"));
        Ok(c)
    }

    fn line(&mut self, kind: &str, body: &str) {
        let seq = self.lines.len();
        let line = format!(
            "{PREFIX}{{\"seq\":{seq},\"edit\":\"{}\",\"build\":{},\"kind\":\"{kind}\",{body}}}",
            self.mode.name(),
            self.build
        );
        if kind == "content" {
            self.published.push(line.as_bytes());
        }
        self.lines.push(line);
    }

    /// Real content: an indexed triangle list taken from the CPU arrays that
    /// are about to be uploaded. Reports, for every region and for the rest,
    /// the face count and digests of the triangle positions, and the same per
    /// material class when `class` gives one byte per triangle.
    ///
    /// A triangle belongs to the first region that holds its centroid.
    pub fn triangles(
        &mut self,
        ch: Channel,
        name: &str,
        pos: &[[f32; 3]],
        indices: &[u32],
        class: Option<&[u8]>,
    ) {
        let faces = indices.len() / 3;
        let mut by_region = vec![Digest::default(); self.regions.len() + 1];
        let mut by_class = vec![Digest::default(); MAX_CLASSES];
        let mut all = Digest::default();
        let mut bad = 0u64;
        for (n, tri) in indices.chunks_exact(3).enumerate() {
            let mut bytes = [0u8; 37];
            let mut centre = [0f32; 3];
            let mut ok = true;
            for (corner, &i) in tri.iter().enumerate() {
                let Some(p) = pos.get(i as usize) else {
                    ok = false;
                    break;
                };
                for k in 0..3 {
                    bytes[corner * 12 + k * 4..][..4]
                        .copy_from_slice(&p[k].to_bits().to_le_bytes());
                    centre[k] += p[k] / 3.0;
                }
            }
            if !ok {
                bad += 1;
                continue;
            }
            let c = class.and_then(|c| c.get(n)).copied();
            bytes[36] = c.unwrap_or(0);
            // Positions alone, so a repaint leaves these digests unchanged.
            all.push(&bytes[..36]);
            let region = self.regions.iter().position(|r| r.holds(centre));
            if let Some(r) = region {
                if matches!(ch, Channel::Main | Channel::Shadow | Channel::Blas) {
                    self.kept.push((ch, r as u8, centre));
                }
            }
            by_region[region.unwrap_or(self.regions.len())].push(&bytes[..36]);
            if let Some(c) = c {
                by_class[c as usize].push(&bytes);
            }
        }
        let mut body = format!(
            "\"ch\":\"{}\",\"name\":{},\"what\":\"triangles\",\"faces\":{faces},\"bad_index\":{bad},\"all\":{}",
            ch.name(),
            quote(name),
            all.json()
        );
        body.push_str(",\"regions\":{");
        for (i, d) in by_region.iter().enumerate() {
            let label = self.regions.get(i).map_or("rest", |r| r.name);
            let _ = write!(
                body,
                "{}{}:{}",
                if i == 0 { "" } else { "," },
                quote(label),
                d.json()
            );
        }
        body.push('}');
        if class.is_some() {
            body.push_str(",\"classes\":{");
            let mut first = true;
            for (c, d) in by_class.iter().enumerate().filter(|(_, d)| d.count > 0) {
                let _ = write!(body, "{}\"{c}\":{}", if first { "" } else { "," }, d.json());
                first = false;
            }
            body.push('}');
        }
        self.content += 1;
        self.line("content", &body);
    }

    /// Real content: a triangle soup, three positions per face and no index
    /// buffer. This is the layout of the ray-tracing build input
    /// (`trace.rs` `Store::points`).
    pub fn soup(&mut self, ch: Channel, name: &str, pos: &[[f32; 3]], class: Option<&[u8]>) {
        let indices: Vec<u32> = (0..(pos.len() / 3 * 3) as u32).collect();
        self.triangles(ch, name, pos, &indices, class);
    }

    /// Real content: a table uploaded as fixed-size rows (surface table,
    /// light list, mirror flags). `row == 0` digests the bytes as one item.
    pub fn table(&mut self, ch: Channel, name: &str, bytes: &[u8], row: usize) {
        let mut d = Digest::default();
        if row == 0 {
            d.push(bytes);
        } else {
            for r in bytes.chunks(row) {
                d.push(r);
            }
        }
        let body = format!(
            "\"ch\":\"{}\",\"name\":{},\"what\":\"table\",\"bytes\":{},\"row\":{row},\"all\":{}",
            ch.name(),
            quote(name),
            bytes.len(),
            d.json()
        );
        self.content += 1;
        self.line("content", &body);
    }

    /// A fact read from a real GPU object: buffer length, acceleration
    /// structure size, texture size. It proves the object exists at that
    /// size, not what it contains.
    pub fn gpu(&mut self, ch: Channel, name: &str, what: &str, bytes: u64, dims: [u32; 2]) {
        let body = format!(
            "\"ch\":\"{}\",\"name\":{},\"what\":{},\"bytes\":{bytes},\"dims\":[{},{}]",
            ch.name(),
            quote(name),
            quote(what),
            dims[0],
            dims[1]
        );
        self.line("gpu", &body);
    }

    /// View, mirror matrix, sun direction and similar inputs, bit for bit.
    pub fn view(&mut self, name: &str, floats: &[f32]) {
        let mut d = Digest::default();
        for f in floats {
            d.push(&f.to_bits().to_le_bytes());
        }
        let body = format!(
            "\"ch\":\"view\",\"name\":{},\"all\":{}",
            quote(name),
            d.json()
        );
        self.line("view", &body);
    }

    /// Streamed detail tiles: (tile id, uploaded bytes), in any order.
    pub fn stream(&mut self, active: &[(u32, u64)], pending: bool, uploaded: (u32, u64)) {
        let mut sorted = active.to_vec();
        sorted.sort_unstable();
        let mut d = Digest::default();
        for (id, bytes) in &sorted {
            let mut item = [0u8; 12];
            item[..4].copy_from_slice(&id.to_le_bytes());
            item[4..].copy_from_slice(&bytes.to_le_bytes());
            d.push(&item);
        }
        let body = format!(
            "\"ch\":\"stream\",\"name\":\"active\",\"pending\":{pending},\"uploaded\":[{},{}],\"all\":{}",
            uploaded.0,
            uploaded.1,
            d.json()
        );
        self.line("stream", &body);
    }

    /// The credential of one saved image: the exact pose, the seal of
    /// everything published before it, how many faces of each region were
    /// inside its frustum, and which passes and lights took part.
    ///
    /// Inside the frustum is not the same as visible: nothing here tests
    /// occlusion.
    pub fn shot(&mut self, shot: &Shot) {
        let mut pose = Digest::default();
        for f in shot.pose {
            pose.push(&f.to_bits().to_le_bytes());
        }
        let mut uniforms = Digest::default();
        for f in shot.uniforms {
            uniforms.push(&f.to_bits().to_le_bytes());
        }
        let crc = shot
            .crc32
            .map_or("null".to_owned(), |c| format!("\"{c:08x}\""));
        let mut body = format!(
            "\"image\":{},\"view\":{},\"serial\":{},\"crc32\":{crc},\"pose\":{},\"pose_floats\":{},\"uniforms\":{},\"uniform_floats\":{},\"pub\":{}",
            shot.image,
            quote(shot.view),
            shot.serial,
            pose.json(),
            shot.pose.len(),
            uniforms.json(),
            shot.uniforms.len(),
            self.published.json()
        );
        if shot.planes.is_empty() {
            body.push_str(",\"in_frustum\":null");
        } else {
            let inside = |c: [f32; 3]| {
                let q = [
                    c[0] - shot.origin[0],
                    c[1] - shot.origin[1],
                    c[2] - shot.origin[2],
                ];
                shot.planes
                    .iter()
                    .all(|p| p[0] * q[0] + p[1] * q[1] + p[2] * q[2] + p[3] >= 0.0)
            };
            body.push_str(",\"in_frustum\":{");
            for (n, ch) in [Channel::Main, Channel::Shadow, Channel::Blas]
                .into_iter()
                .enumerate()
            {
                let _ = write!(
                    body,
                    "{}\"{}\":{{",
                    if n == 0 { "" } else { "," },
                    ch.name()
                );
                for (i, r) in self.regions.iter().enumerate() {
                    let of_region = self.kept.iter().filter(|k| k.0 == ch && k.1 as usize == i);
                    let (total, seen) = of_region.fold((0u64, 0u64), |(t, s), k| {
                        (t + 1, s + u64::from(inside(k.2)))
                    });
                    let _ = write!(
                        body,
                        "{}{}:[{seen},{total}]",
                        if i == 0 { "" } else { "," },
                        quote(r.name)
                    );
                }
                body.push('}');
            }
            body.push('}');
        }
        body.push_str(",\"obs\":{");
        for (i, (key, obs)) in shot.states.iter().enumerate() {
            let value = match obs {
                Obs::Yes(n) => format!("{{\"s\":\"yes\",\"n\":{n}}}"),
                Obs::No => "{\"s\":\"no\"}".to_owned(),
                Obs::Unknown => "{\"s\":\"unknown\"}".to_owned(),
            };
            let _ = write!(
                body,
                "{}{}:{value}",
                if i == 0 { "" } else { "," },
                quote(key)
            );
        }
        body.push('}');
        self.shots += 1;
        self.line("shot", &body);
    }

    /// Say plainly what could not be read, and why.
    pub fn unavailable(&mut self, ch: Channel, name: &str, why: &str) {
        let body = format!(
            "\"ch\":\"{}\",\"name\":{},\"why\":{}",
            ch.name(),
            quote(name),
            quote(why)
        );
        self.line("unavailable", &body);
    }

    /// Numbers a module reports about itself. Shown, never judged.
    pub fn claimed(&mut self, name: &str, values: &[u64]) {
        let list: Vec<String> = values.iter().map(u64::to_string).collect();
        let body = format!("\"name\":{},\"values\":[{}]", quote(name), list.join(","));
        self.line("claimed", &body);
    }

    /// What the mesh revision says must change: faces gained (+) or lost (-)
    /// in `region` on `ch`, relative to the base run.
    pub fn expect(&mut self, ch: Channel, region: &str, delta_faces: i64) {
        let body = format!(
            "\"ch\":\"{}\",\"region\":{},\"delta_faces\":{delta_faces}",
            ch.name(),
            quote(region)
        );
        self.line("expect", &body);
    }

    /// Everything collected, closed by a line that lets a reader detect a
    /// truncated or edited log.
    pub fn lines(&self) -> Vec<String> {
        let mut out = self.lines.clone();
        let mut d = Digest::default();
        for l in &out {
            d.push(l.as_bytes());
        }
        out.push(format!(
            "{PREFIX}{{\"seq\":{},\"edit\":\"{}\",\"build\":{},\"kind\":\"end\",\"lines\":{},\"content\":{},\"shots\":{},\"pub\":{},\"all\":{}}}",
            out.len(),
            self.mode.name(),
            self.build,
            out.len(),
            self.content,
            self.shots,
            self.published.json(),
            d.json()
        ));
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Two unit quads: one inside the old site, one far away.
    fn scene(with_tower: bool) -> (Vec<[f32; 3]>, Vec<u32>, Vec<u8>) {
        let quad = |x: f32| [[x, 0., 0.], [x + 1., 0., 0.], [x + 1., 1., 0.], [x, 1., 0.]];
        let mut pos = Vec::new();
        let mut idx = Vec::new();
        let mut class = Vec::new();
        let towers: &[(f32, u8)] = if with_tower {
            &[(10., 7), (50., 9)]
        } else {
            &[(50., 9)]
        };
        for &(x, c) in towers {
            let base = pos.len() as u32;
            pos.extend(quad(x));
            idx.extend([base, base + 1, base + 2, base, base + 2, base + 3]);
            class.extend([c, c]);
        }
        (pos, idx, class)
    }
    fn regions() -> [Region; 2] {
        [
            Region {
                name: "old",
                lo: [9., -1., -1.],
                hi: [12., 2., 1.],
            },
            Region {
                name: "new",
                lo: [29., -1., -1.],
                hi: [32., 2., 1.],
            },
        ]
    }
    fn field<'a>(line: &'a str, key: &str) -> &'a str {
        let at = line.find(key).unwrap_or_else(|| panic!("{key} in {line}")) + key.len();
        let rest = &line[at..];
        &rest[..rest.find('}').unwrap() + 1]
    }

    #[test]
    fn only_the_seven_agreed_edits_are_accepted() {
        for name in [
            "base", "remove", "move", "rebuild", "paint", "undo", "redo", "reject",
        ] {
            let c = Collector::new(name, 220, &[]).unwrap();
            assert!(c.lines()[0].contains(&format!("\"edit\":\"{name}\"")));
        }
        for bad in ["", "Base", "delete", "remove "] {
            assert!(Collector::new(bad, 220, &[]).is_err(), "{bad:?}");
        }
    }

    #[test]
    fn removal_empties_the_old_site_and_leaves_the_rest_bit_identical() {
        let (pos, idx, class) = scene(true);
        let mut base = Collector::new("base", 220, &regions()).unwrap();
        base.triangles(Channel::Blas, "city", &pos, &idx, Some(&class));
        let (pos, idx, class) = scene(false);
        let mut gone = Collector::new("remove", 220, &regions()).unwrap();
        gone.triangles(Channel::Blas, "city", &pos, &idx, Some(&class));
        let (b, g) = (&base.lines()[1], &gone.lines()[1]);
        assert!(field(b, "\"old\":").starts_with("{\"n\":2,"), "{b}");
        assert!(field(g, "\"old\":").starts_with("{\"n\":0,"), "{g}");
        assert_eq!(field(b, "\"rest\":"), field(g, "\"rest\":"));
        assert_ne!(field(b, "\"all\":"), field(g, "\"all\":"));
        assert!(
            b.contains("\"classes\":{\"7\":{\"n\":2,") && !g.contains("\"7\":"),
            "{b}\n{g}"
        );
    }

    #[test]
    fn a_soup_and_its_indexed_form_give_the_same_evidence() {
        let (pos, idx, class) = scene(true);
        let flat: Vec<[f32; 3]> = idx.iter().map(|&i| pos[i as usize]).collect();
        let mut a = Collector::new("base", 220, &regions()).unwrap();
        a.triangles(Channel::Blas, "city", &pos, &idx, Some(&class));
        let mut b = Collector::new("base", 220, &regions()).unwrap();
        b.soup(Channel::Blas, "city", &flat, Some(&class));
        assert_eq!(a.lines(), b.lines());
    }

    #[test]
    fn a_shot_binds_an_image_to_what_was_published_and_counts_what_is_in_frame() {
        let (pos, idx, class) = scene(true);
        let mut c = Collector::new("redo", 222, &regions()).unwrap();
        c.triangles(Channel::Main, "page", &pos, &idx, Some(&class));
        c.triangles(Channel::Shadow, "casters", &pos, &idx, None);
        // Half-space x <= 20 in the frame of the origin: holds the old site.
        let towards = [[-1.0, 0.0, 0.0, 20.0]];
        let states = [
            ("shadow/district", Obs::Yes(3)),
            ("mirror/planar", Obs::No),
            ("light/cars", Obs::Unknown),
        ];
        let pose = [1.0f32, 2.0];
        let mut shot = Shot {
            image: 1,
            view: "old_front",
            serial: 41,
            uniforms: &[0.5, 0.25],
            crc32: Some(0xdead_beef),
            pose: &pose,
            planes: &towards,
            origin: [0.0; 3],
            states: &states,
        };
        c.shot(&shot);
        // Same pose, looking away: the old site leaves the frustum.
        let away = [[1.0, 0.0, 0.0, -20.0]];
        (shot.image, shot.view, shot.planes, shot.states) = (2, "old_back", &away, &[]);
        c.shot(&shot);
        // More content is published, then an image without planes.
        c.table(Channel::Material, "surfaces", &[1, 2, 3, 4], 4);
        (shot.image, shot.view, shot.planes) = (3, "new_front", &[]);
        c.shot(&shot);
        let l = c.lines();
        assert_eq!(l.len(), 8);
        let counts = "\"in_frustum\":{\"main\":{\"old\":[2,2],\"new\":[0,0]},\"shadow\":{\"old\":[2,2],\"new\":[0,0]},\"blas\":{\"old\":[0,0],\"new\":[0,0]}}";
        assert!(l[3].contains(counts), "{}", l[3]);
        let obs = "\"obs\":{\"shadow/district\":{\"s\":\"yes\",\"n\":3},\"mirror/planar\":{\"s\":\"no\"},\"light/cars\":{\"s\":\"unknown\"}}";
        assert!(l[3].contains(obs), "{}", l[3]);
        assert!(l[4].contains("\"main\":{\"old\":[0,2],") && l[4].contains("\"obs\":{}"));
        assert!(l[6].contains("\"in_frustum\":null"));
        assert!(l[3]
            .contains("\"image\":1,\"view\":\"old_front\",\"serial\":41,\"crc32\":\"deadbeef\","));
        assert!(l[3].contains("\"uniform_floats\":2,"));
        // The credential: same pose, and a seal that follows what was published.
        assert_eq!(field(&l[3], "\"pose\":"), field(&l[4], "\"pose\":"));
        assert_eq!(field(&l[3], "\"pub\":"), field(&l[4], "\"pub\":"));
        assert_ne!(field(&l[4], "\"pub\":"), field(&l[6], "\"pub\":"));
        assert!(l[7].contains("\"content\":3,\"shots\":3,\"pub\":"));
        assert_eq!(field(&l[6], "\"pub\":"), field(&l[7], "\"pub\":"));
        for line in &l {
            assert_eq!(
                line.matches('{').count(),
                line.matches('}').count(),
                "{line}"
            );
        }
        let many = [regions()[0]; MAX_REGIONS + 1];
        assert!(Collector::new("base", 222, &many).is_err());
    }

    #[test]
    fn a_repaint_changes_classes_and_nothing_about_positions() {
        let (pos, idx, mut class) = scene(true);
        let mut base = Collector::new("base", 220, &regions()).unwrap();
        base.triangles(Channel::Main, "page", &pos, &idx, Some(&class));
        class[2] = 7; // the far tower shares the material now
        let mut paint = Collector::new("paint", 220, &regions()).unwrap();
        paint.triangles(Channel::Main, "page", &pos, &idx, Some(&class));
        let (b, p) = (&base.lines()[1], &paint.lines()[1]);
        for key in ["\"all\":", "\"old\":", "\"rest\":"] {
            assert_eq!(field(b, key), field(p, key), "{key}");
        }
        assert_ne!(field(b, "\"7\":"), field(p, "\"7\":"));
        assert_ne!(field(b, "\"9\":"), field(p, "\"9\":"));
    }

    #[test]
    fn digests_see_order_duplicates_and_single_bits() {
        let item = |x: u32| x.to_le_bytes();
        let digest = |xs: &[u32]| {
            let mut d = Digest::default();
            for x in xs {
                d.push(&item(*x));
            }
            d
        };
        let (a, b) = (digest(&[1, 2, 3]), digest(&[3, 2, 1]));
        assert_eq!((a.set, a.count), (b.set, b.count));
        assert_ne!(a.ordered, b.ordered);
        assert_ne!(digest(&[1, 2, 3]).set, digest(&[1, 2, 2]).set);
        assert_ne!(digest(&[1, 1]), digest(&[1]));
        assert_ne!(digest(&[0]), digest(&[]));
        assert_ne!(digest(&[1]), digest(&[1 | 1 << 31]));
        // -0.0 and 0.0 are different inputs for a bit-exact comparison.
        let mut c = Collector::new("base", 220, &[]).unwrap();
        c.view("sun", &[0.0]);
        c.view("sun", &[-0.0]);
        assert_ne!(
            field(&c.lines()[1], "\"all\":"),
            field(&c.lines()[2], "\"all\":")
        );
    }

    #[test]
    fn every_line_is_prefixed_json_and_the_log_is_sealed() {
        let (pos, idx, _) = scene(true);
        let mut c = Collector::new("move", 220, &regions()).unwrap();
        c.triangles(Channel::Main, "page \"0\"", &pos, &[0, 1, 99], None);
        c.triangles(Channel::Mirror, "page", &pos, &idx, None);
        c.table(Channel::Material, "surfaces", &[1, 2, 3, 4, 5, 6, 7, 8], 4);
        c.table(Channel::Light, "beacons", &[], 16);
        c.gpu(
            Channel::Blas,
            "city",
            "acceleration_structure",
            1 << 20,
            [0, 0],
        );
        c.gpu(Channel::Shadow, "district", "texture", 0, [1024, 1024]);
        c.stream(&[(9, 100), (3, 50)], false, (2, 150));
        c.unavailable(
            Channel::Shadow,
            "district texels",
            "no GPU read-back in this build",
        );
        c.claimed("publisher parts", &[4, 4, 4, 4, 4, 4, 4]);
        c.expect(Channel::Blas, "old", -843);
        let lines = c.lines();
        assert_eq!(lines.len(), 12);
        for (n, l) in lines.iter().enumerate() {
            assert!(l.starts_with("PUB219 {\"seq\":") && l.ends_with('}'), "{l}");
            assert!(
                l.contains(&format!("\"seq\":{n},\"edit\":\"move\",\"build\":220,")),
                "{l}"
            );
            assert_eq!(l.matches('{').count(), l.matches('}').count(), "{l}");
            assert!(!l.contains('\n'));
        }
        assert!(
            lines[1].contains("\"name\":\"page \\\"0\\\"\"")
                && lines[1].contains("\"bad_index\":1")
        );
        assert!(lines[3].contains("\"bytes\":8,\"row\":4,\"all\":{\"n\":2,"));
        assert!(lines[7].contains("\"uploaded\":[2,150]"));
        // Tile order does not matter, tile content does.
        let mut d = Collector::new("move", 220, &regions()).unwrap();
        d.stream(&[(3, 50), (9, 100)], false, (2, 150));
        assert_eq!(
            field(&lines[7], "\"all\":"),
            field(&d.lines()[1], "\"all\":")
        );
        assert!(lines[11].contains("\"kind\":\"end\",\"lines\":11,\"content\":4,"));
        // Self-reported numbers never count as content.
        let mut only = Collector::new("base", 220, &[]).unwrap();
        only.claimed("publisher parts", &[7; 7]);
        assert!(only.lines()[2].contains("\"content\":0,"));
    }
}
