"""C03 proposal only. Pure text transformation with zero writes to public code.

Use after V1 and C03, in a package where FS and F are BOTH generated with
page_patch.py. The owning assembler decides whether to apply the returned
contents. Nothing here changes Arm parsing, probe logic or trial defaults.
"""
from pathlib import Path
import re


def _once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("JF1-01 anchor drift: " + repr(old[:75]))
    return s.replace(old, new, 1)


# Reuse the frozen A library for the entire application. Only create the
# second PSO from the companion source. Never expose that library to other
# pipeline constructors. Let C03's picked handler record any compile failure.
_LIBRARY = r'''        Self::picked(lib, a, |src| {
            use super::lab218::{arm, Arm, Lib};
            if !matches!(arm(), Arm::FS | Arm::F) || !rt || src == a {
                return Self::compile(d, rt, src);
            }
            let mode = match arm() { Arm::FS => "split", Arm::F => "on", _ => unreachable!() };
            let marker = format!("// duo219 JF1-01 {mode}");
            match lib {
                Lib::Hardware | Lib::Daylight | Lib::ClearDusk => {
                    if src.lines().nth(2) != Some(marker.as_str()) {
                        return Err("JF1-01 expected the paired PSO library".into());
                    }
                    let mut programs = Self::compile(d, rt, a)?;
                    let companion = d.new_library_with_source(src, &CompileOptions::new())?;
                    programs.jf1 = Some(make(d, &companion, "facade_vs", "facade_fs", false)?);
                    Ok(programs)
                }
                Lib::Nocturnal => {
                    let skip = format!("{marker} night-original");
                    if src.lines().nth(2) != Some(skip.as_str()) {
                        return Err("JF1-01 expected original night program".into());
                    }
                    Self::compile(d, rt, src)
                }
                _ => Err("JF1-01 bad library id".into()),
            }
        })'''

_CAPS = '''        let jf1 = if facade && matches!(
            super::lab218::arm(), super::lab218::Arm::FS | super::lab218::Arm::F
        ) {
            jf1_caps::Page::build(&m.vertices, &m.indices, &m.scenery)
        } else {
            None
        };
'''
_ACCESS = '''    pub(super) fn jf1_flags(&self) -> Option<&[bool]> {
        let (key, table) = self.jf1.as_deref()?;
        if !self.facade || key.contains(&0)
            || *key != [self.v.contents() as usize, self.i.contents() as usize]
        {
            return None;
        }
        table.flags(&self.scenery, self.len)
    }
'''
# mirror_runs and reflected_runs are generic in the two PSOs and preserve
# equal-depth order. The names originate in the baseline mirror use case.
# Here they run on the original MAIN cull, main uniform and main encoder.
_RUN = '''if let Some(core) = pipes.jf1.as_ref() {
    if use_daylight(time, v, !map, hardware.is_some(), &u) && v.vp.is_finite() {
        if let Some(flags) = m.jf1_flags() {
            reflected_runs(
                m, e, &m.scenery, flags, core, &pipes.facade,
                |t| visible(&clip, t) && range(t, detail),
            );
            continue;
        }
    }
}
'''


def transform(geometry, scene, pipeline):
    """Return geometry.rs, scene.rs and pipeline.rs texts. No filesystem I/O."""
    if any("jf1" in s for s in (geometry, scene, pipeline)):
        raise ValueError("JF1-01 duplicate")
    anchor = "pub(super) struct Geometry {\n"
    geometry = _once(geometry, anchor,
                     '#[path = "jf1_caps.rs"]\nmod jf1_caps;\n\n' + anchor +
                     '    jf1: Option<Box<([usize; 2], jf1_caps::Page)>>,\n')
    # The V1 invalidator runs before an editor can change existing pages.
    # A fresh upload is the only way to regain short-PSO eligibility.
    if "mod v219;" in geometry:
        invalidate = "    pub(super) fn invalidate219(&mut self) {\n"
        geometry = _once(geometry, invalidate, invalidate + "        self.jf1 = None;\n")
    anchor = "        let above_water = MirrorFlags::new(&m, facade);\n"
    geometry = _once(geometry, anchor, anchor + _CAPS)
    anchor = "        Ok(Self {\n            v,\n            i,"
    geometry = _once(geometry, anchor, '''        let jf1 = jf1.map(|table| {
            Box::new(([v.contents() as usize, i.contents() as usize], table))
        });
        Ok(Self {
            jf1,
            v,
            i,''')
    anchor = "    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {"
    geometry = _once(geometry, anchor, _ACCESS + anchor)
    pipeline = _once(pipeline, "    pub facade: Pipe,\n",
                     "    pub facade: Pipe,\n    pub jf1: Option<Pipe>,\n")
    anchor = '            facade: pipe("facade_vs", "facade_fs")?,\n'
    pipeline = _once(pipeline, anchor, anchor + '            jf1: None,\n')
    pipeline = _once(pipeline, "        Self::picked(lib, a, |src| Self::compile(d, rt, src))", _LIBRARY)
    # Match only the baseline main draw, not the active V1 or reflection loop.
    draw = "e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });"
    subset = "subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));"
    lines = re.findall(r"(?m)^( +)" + re.escape(draw) + r"\n\1" + re.escape(subset), scene)
    if len(lines) != 1:
        raise ValueError("JF1-01 main draw mismatch")
    indent = lines[0]
    anchor = indent + draw + "\n" + indent + subset
    scene = _once(scene, anchor, "".join(indent + s + "\n" for s in _RUN.splitlines()) + anchor)
    return geometry, scene, pipeline


def proposal(apple):
    """Return proposed sources for C03 review, never write the working copy."""
    apple = Path(apple)
    files = ("geometry.rs", "scene.rs", "pipeline.rs")
    if (apple / "jf1_caps.rs").exists():
        raise ValueError("JF1-01 existing helper")
    result = dict(zip(files, transform(*[(apple / f).read_text() for f in files])))
    result["jf1_caps.rs"] = Path(__file__).with_name("jf1_caps.rs").read_text()
    return result
