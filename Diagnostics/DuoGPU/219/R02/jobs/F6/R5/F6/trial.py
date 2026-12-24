"""Local read-only assembly helpers. Not imported by the main renderer."""
from hashlib import sha256
import importlib.util
from pathlib import Path


def main_module():
    spec = importlib.util.spec_from_file_location('aircraft_scope', Path(__file__).with_name('patch.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(src, mode, section, edit, anchors):
    if mode == 'off':
        return src
    if mode not in ('split', 'on'):
        raise ValueError('unknown trial mode')
    base = main_module()
    if sha256(src.encode()).hexdigest() in base.FROZEN:
        return src
    masked = base._mask(src)
    for name, digest in anchors.items():
        if sha256(base.block(src, name, masked).encode()).hexdigest() != digest:
            raise ValueError('changed trial dependency: '+name)
    # Both trials start with the same pure interface split of A1. No on
    # template, other trial, regular shader rewrite or private extra binding.
    split = base.transform(src, 'split')
    if mode == 'split':
        return split
    result = edit(base, split)
    tag = base.marker(src, 'split')
    if result == split or result.count(tag) != 1:
        raise ValueError('missing trial anchor')
    return result.replace(tag, base.marker(src, section+' on'), 1)
