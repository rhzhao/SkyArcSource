"""JF1-01 dormant owner proposal. Pure assembly on text, no installation.

After C03, optionally after V1. FS and F *both* must come from page_patch.py
in a separate package. No combination with normal F or JF1-R2-02.
"""
import csv
from hashlib import sha256
from pathlib import Path
import re
import textwrap


HERE = Path(__file__).resolve().parent
IDS = {None: 0, "hardware": 1, "daylight": 2, "clear_dusk": 3}
TARGETS = ("geometry.rs", "scene.rs", "pipeline.rs")


def _once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("JF1-01 anchor drift: " + repr(old[:75]))
    return s.replace(old, new, 1)


def _selection(quality, target):
    if (quality, target) not in [(0,None),(1,"daylight"),(1,"clear_dusk"),(1,"hardware"),(2,"hardware")]:
        raise ValueError("one validated quality and non-night library, or disabled")
    result = {}
    source = f"pub(super) const JF1_QUALITY: u8 = {quality};\nconst JF1_LIB: u8 = {IDS[target]};\n"
    with (HERE/"page/pairs.csv").open() as f:
        pairs = {(row["library"],row["mode"]):row for row in csv.DictReader(f)}
    for mode in ("split","on"):
        expr, original, companion = '""', "", ""
        if target is not None:
            pair = pairs[target,mode]
            name = target + ".metal"
            full = (HERE/"page"/mode/name).read_bytes()
            slim = (HERE/"page/companion"/mode/name).read_bytes()
            original, companion = [sha256(data).hexdigest() for data in (full,slim)]
            marker = "// duo219 JF1-01 " + mode
            if (original != pair["full_sha"] or companion != pair["companion_sha"] or
                any(data.decode().splitlines()[2] != marker for data in (full,slim))):
                raise ValueError("bad paired library")
            filename = f"jf1_{mode}.metal"
            expr = f'include_str!("{filename}")'
            result[filename] = slim.decode()
        source += (f'const JF1_{mode.upper()}: (&str,&str,&str) = '
                   f'("{original}", "{companion}", {expr});\n')
    return source, result


# C03 Pick, including origin and SHA, survives both fallback and freeze.
# Unselected and both night libraries record A, with its actual A fingerprint.
_PICK = r'''        let p = if matches!(lab::arm(), lab::Arm::FS | lab::Arm::F)
            && (JF1_QUALITY == 0 || lib as u8 != JF1_LIB || matches!(lib, lab::Lib::Nocturnal | lab::Lib::Night))
        {
            lab::Pick { note: "", ..lab::fallback(lib, a) }
        } else {
            lab::pick(lib, a)
        };'''

_LIBRARY = r'''        use super::lab218::{arm, Arm, Lib};
        if !matches!(arm(), Arm::FS | Arm::F) {
            return Self::picked(lib, a, |p| Self::compile(d, rt, p.src));
        }
        // Compile a single two-entry companion first. A failed companion
        // returns None through the owner's normal fallback and freeze path.
        let extra = Self::picked(lib, a, |p| {
            if p.origin == "A" {
                return Ok(None);
            }
            if !rt || JF1_QUALITY == 0 || lib as u8 != JF1_LIB
                || !matches!(lib, Lib::Hardware | Lib::Daylight | Lib::ClearDusk)
            {
                return Err("JF1-01 invalid companion target".into());
            }
            let (tag, (expected, shader_sha, source)) = match (arm(), p.origin) {
                (Arm::FS, "FS") => ("// duo219 JF1-01 split", JF1_SPLIT),
                (Arm::F, "F") => ("// duo219 JF1-01 on", JF1_ON),
                _ => return Err("JF1-01 wrong origin".into()),
            };
            if std::ptr::eq(p.src, a) || p.sha != expected || source.is_empty()
                || p.src.lines().nth(2) != Some(tag) || source.lines().nth(2) != Some(tag)
            {
                return Err("JF1-01 missing or mismatched pair".into());
            }
            let companion = d.new_library_with_source(source, &CompileOptions::new())?;
            let pipe = make(d, &companion, "facade_vs", "facade_fs", false)?;
            Ok(Some((pipe, shader_sha, lib as u8)))
        })?;
        let mut programs = Self::compile(d, rt, a)?;
        programs.jf1 = extra;
        Ok(programs)'''

_CAPS = '''        let jf1_gen = if facade && super::pipeline::JF1_QUALITY != 0
            && matches!(super::lab218::arm(), super::lab218::Arm::FS | super::lab218::Arm::F)
        { jf1_caps::generation() } else { 0 };
        let jf1 = if jf1_gen != 0 {
            jf1_caps::Page::build(jf1_gen, &m.vertices, &m.indices, &m.scenery).map(Box::new)
        } else { None };
'''

_ACCESS = '''    pub(super) fn invalidate_jf1(&mut self) {
        self.jf1_gen = 0;
        self.jf1 = None;
    }
    pub(super) fn jf1_flags(&self) -> Option<&[bool]> {
        if !self.facade { return None; }
        self.jf1.as_deref()?.flags(self.jf1_gen, &self.scenery, self.len)
    }
'''

_SETUP = '''let jf1_core = pipes.jf1.as_ref().filter(|_| {
    v.quality == super::pipeline::JF1_QUALITY && v.vp.is_finite()
        && jf1_daylight(time, v, !map, hardware.is_some(), &u)
});
let mut jf1_counts = jf1_core.map(|(_, sha, id)| geometry::jf1_caps::Frame {
    quality: v.quality, library: *id, companion_sha: *sha, ..Default::default()
});
'''
_RUN = '''if m.facade {
    if let (Some((core, _, _)), Some(counts)) = (jf1_core, jf1_counts.as_mut()) {
        let mut mode = None;
        counts.encode(&m.scenery, m.jf1_flags(),
            |t| visible(&clip, t) && range(t, detail),
            |short, ix| {
                if mode != Some(short) {
                    e.set_render_pipeline_state(if short { core } else { &pipes.facade });
                    mode = Some(short);
                }
                m.draw(e, ix);
            });
        continue;
    }
}
'''


def transform(geometry, scene, pipeline, quality=0, target=None):
    if any("jf1" in s for s in (geometry,scene,pipeline)):
        raise ValueError("JF1-01 duplicate")
    constants, _ = _selection(quality, target)
    anchor = "pub(super) struct Geometry {\n"
    geometry = _once(geometry, anchor,
                     '#[path = "jf1_caps.rs"]\npub(super) mod jf1_caps;\n\n' + anchor +
                     '    jf1_gen: u64,\n    jf1: Option<Box<jf1_caps::Page>>,\n')
    if "mod v219;" in geometry:
        inv = "    pub(super) fn invalidate219(&mut self) {\n"
        geometry = _once(geometry, inv, inv + "        self.invalidate_jf1();\n")
    anchor = "        let above_water = MirrorFlags::new(&m, facade);\n"
    geometry = _once(geometry, anchor, anchor + _CAPS)
    anchor = "        Ok(Self {\n            v,\n            i,"
    geometry = _once(geometry, anchor, anchor + "\n            jf1_gen,\n            jf1,")
    anchor = "    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {"
    geometry = _once(geometry, anchor, _ACCESS + anchor)
    for old, new in [
        ("type Pipe = RenderPipelineState;\n", "type Pipe = RenderPipelineState;\n" + constants),
        ("    pub facade: Pipe,\n", "    pub facade: Pipe,\n    pub jf1: Option<(Pipe, &'static str, u8)>,\n"),
        ('            facade: pipe("facade_vs", "facade_fs")?,\n',
         '            facade: pipe("facade_vs", "facade_fs")?,\n            jf1: None,\n'),
        ("mut build: impl FnMut(&str)", "mut build: impl FnMut(super::lab218::Pick)"),
        ("        let p = lab::pick(lib, a);", _PICK),
        ("build(p.src)", "build(p)"),
        ("build(a)?", "build(lab::fallback(lib, a))?"),
        ("build(f.src)", "build(f)"),
        ("        Self::picked(lib, a, |src| Self::compile(d, rt, src))", _LIBRARY),
        ('"/night.metal")), |source| {', '"/night.metal")), |pick| {\n            let source = pick.src;'),
    ]:
        pipeline = _once(pipeline, old, new)
    # Share the baseline predicate. Only the extra draw supports native.
    original = re.findall(r"(?ms)^fn use_daylight\([^\n]+\n.*?^}",scene)
    if len(original)!=1:
        raise ValueError("missing daylight gate")
    gate = _once(original[0],"fn use_daylight(","fn jf1_daylight(")
    gate = _once(gate,"v.quality == 1","matches!(v.quality, 1 | 2)")
    scene = _once(scene,original[0],original[0]+"\n\n"+gate)
    for old, add in [
        ("    pub(super) experiment218: super::lab218::Stats,",
         "    pub(super) jf1_receipt: Option<geometry::jf1_caps::Frame>,"),
        ("            experiment218: Default::default(),", "            jf1_receipt: None,"),
        ("        let map = session.is_none();","        self.jf1_receipt = None;"),
    ]:
        scene = _once(scene,old,old+"\n"+add)
    # Match the ordinary main loop, never clipped/dry mirrors or V1 draws.
    draw = "e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });"
    subset = "subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));"
    head = "for m in &self.city {\n"
    pads = re.findall(r"(?m)^( +)" + re.escape(head) + r"\1    " + re.escape(draw) +
                      r"\n\1    "+re.escape(subset)+r"\n\1}",scene)
    if len(pads)!=1:
        raise ValueError("JF1-01 main draw mismatch")
    pad,p = pads[0],pads[0]+"    "
    block = pad+head+p+draw+"\n"+p+subset+"\n"+pad+"}"
    replacement = (textwrap.indent(_SETUP,pad)+pad+head+textwrap.indent(_RUN,p)
                   +block[len(pad+head):]+"\n"+pad+"if measured { self.jf1_receipt = jf1_counts; }")
    scene = _once(scene,block,replacement)
    return geometry,scene,pipeline


def proposal(apple, quality=0, target=None):
    """C03 returns must be installed atomically by its owner, never by F1."""
    apple = Path(apple)
    _, extras = _selection(quality,target)
    extras["jf1_caps.rs"] = (HERE/"jf1_caps.rs").read_text()
    if any((apple/name).exists() or (apple/name).is_symlink() for name in extras):
        raise ValueError("JF1-01 existing helper")
    texts = transform(*[(apple/name).read_text() for name in TARGETS], quality, target)
    return {**dict(zip(TARGETS,texts)),**extras}
