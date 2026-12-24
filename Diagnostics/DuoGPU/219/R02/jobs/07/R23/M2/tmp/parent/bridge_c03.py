"""07/M2 R20b independent bridge draft (kept separate from the trunk): install the 07 dev overlay on a clone that
already carries C03 R3 (with its I2/I1 hooks). Static source, not executed in
this round. No top-level side effects. Conflicts and their resolution are in
c03_bridge.md.

Order (R20b, N07-R7-07: one call, no separate sibling step):
  1. The target is an untouched clone of D/packages/dev221c/proof/src (C03 R3
     and its I1/I2 hooks already inside; M2 binds its six host files to that
     frozen baseline and refuses anything else).
  2. this bridge: apply(root, src=..., d=..., work=...) == M2 patch.assemble(...)
     with the C03 pipeline edit below. assemble itself runs C02 P1 S1 S2 S3 S4
     S5 S6 P2 then M2 on the same clean clone after one preflight; running the
     siblings separately first would leave solar219/ non-empty and is refused.

Only pipeline.rs differs from the plain path: C03 R3 rewrote the library
selection lines to `Self::library(d, rt, Lib::X, include_str!(OUT_DIR/x))`
(lab218::pick / freeze / compile fallback), so M2 wraps those calls instead
of the original `if arm().terrain() {...} else {...}` expressions.
"""
from pathlib import Path
import importlib.util
import sys

HERE = Path(__file__).resolve().parent

# C03 R3 / I1 / I2 markers that must ALL be present (C03 HOOK_MARKERS + its edits).
C03_MARKERS = {
    'graphics/src/apple/pipeline.rs': ['fn picked<T>(', 'fn library(d: &DeviceRef, rt: bool, lib: super::lab218::Lib'],
    'graphics/src/apple/render.rs': ['// I2-219 submission', '// I2-220 postcommit', 'fn meter_streaming('],
    'graphics/src/apple/mod.rs': ['mod meter;'],
    'graphics/src/apple/lab218.rs': ['pub(super) fn pick(lib: Lib, a: &\'static str) -> Pick {'],
}
# Markers this bridge leaves in pipeline.rs (replace M2's plain pipeline markers).
PIPELINE_MARKERS = {'graphics/src/apple/pipeline.rs': ['fn library_s07(', 'super::solar219::Lib::Hardware,']}


def _m2():
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location('s07_m2_patch_bridge', HERE / 'patch.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = old


def c03_present(root):
    """True only if every C03 R3 marker is present exactly once."""
    r = Path(root).resolve()
    for rel, marks in C03_MARKERS.items():
        text = (r / rel).read_text()
        if any(text.count(mark) != 1 for mark in marks):
            return False
    return True


def pipeline_c03(p):
    """pipeline.rs edit for a C03 R3 tree. 07 is a dev overlay on arm A only:
    when solar219 picks a 07 source, it is compiled directly (C03's pick/freeze
    are not told about it, so C03 records no origin for that library, which is
    honest: C03 did not load it); a 07 compile failure falls back to C03's own
    path with the A source. Any other case is C03's path unchanged."""
    m2 = _m2()
    one = m2.rust_one
    a_hw = 'include_str!(concat!(env!("OUT_DIR"), "/hardware.metal"))'
    p = one(p, f'            Self::library(d, true, Lib::Hardware, {a_hw})\n',
            f'            Self::library_s07(d, true, Lib::Hardware, super::solar219::Lib::Hardware,\n'
            f'                {a_hw}, {m2._inc(m2.ON_ARM, "hardware")}, {m2._inc(m2.SPLIT_ARM, "hardware")})\n')
    for lib, enum in (('clear_dusk', 'ClearDusk'), ('daylight', 'Daylight')):
        a = f'include_str!(concat!(env!("OUT_DIR"), "/{lib}.metal"))'
        p = one(p, f'        Self::library(d, true, super::lab218::Lib::{enum}, {a})\n',
                f'        Self::library_s07(d, true, super::lab218::Lib::{enum}, super::solar219::Lib::{enum},\n'
                f'            {a}, {m2._inc(m2.ON_ARM, lib)}, {m2._inc(m2.SPLIT_ARM, lib)})\n')
    p = one(p, '    fn library(d: &DeviceRef, rt: bool, lib: super::lab218::Lib, a: &\'static str) -> Result<Self, String> {\n'
               '        Self::picked(lib, a, |src| Self::compile(d, rt, src))\n    }\n',
            '    fn library(d: &DeviceRef, rt: bool, lib: super::lab218::Lib, a: &\'static str) -> Result<Self, String> {\n'
            '        Self::picked(lib, a, |src| Self::compile(d, rt, src))\n    }\n'
            '\n'
            '    /// 07/M2 bridge (C03 R3): dev-only overlay on arm A. solar219 returns the\n'
            '    /// A source unless a 07 pair is resident; then the 07 variant compiles\n'
            '    /// directly and any failure falls back to C03\'s normal path.\n'
            '    fn library_s07(d: &DeviceRef, rt: bool, lib: super::lab218::Lib, s07: super::solar219::Lib,\n'
            '                   a: &\'static str, variant: &\'static str, split: &\'static str) -> Result<Self, String> {\n'
            '        let src = super::solar219::pick(s07, variant, split, a);\n'
            '        if src == a || super::lab218::arm() != super::lab218::Arm::A {\n'
            '            return Self::library(d, rt, lib, a);\n'
            '        }\n'
            '        match Self::compile(d, rt, src) {\n'
            '            Ok(p) => Ok(p),\n'
            '            Err(e) => {\n'
            '                super::solar219::compile_failed(s07, &e);\n'
            '                Self::library(d, rt, lib, a)\n'
            '            }\n'
            '        }\n'
            '    }\n')
    return p


def apply(root, **keys):
    """Step 2 of the order above. Refuses unless C03 R3 is fully present.
    R20b (N07-R7-07): a linked bridge (or a linked patch.py next to it) is
    refused BEFORE anything is resolved or loaded."""
    here = Path(__file__)
    if here.is_symlink() or (here.parent / 'patch.py').is_symlink():
        raise RuntimeError('bridge_c03.py / patch.py must be real files of the frozen tree, not links')
    if not c03_present(root):
        raise RuntimeError('C03 R3 markers incomplete: use M2 patch.assemble (plain 218) instead')
    m2 = _m2()
    return m2.assemble(root, pipeline=pipeline_c03, markers=PIPELINE_MARKERS, **keys)
