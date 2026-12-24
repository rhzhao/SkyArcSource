"""Independent F2 strict build. Imports the adjacent generator only when invoked."""
import importlib.util
from pathlib import Path


def _core():
    spec = importlib.util.spec_from_file_location("f2_generator", Path(__file__).with_name("patch.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def transform(src, mode="on"):
    return _core()._build(src, mode, "strict")


def apply(root: Path, mode="on", slot="F2", *, baseline_dir=None):
    return _core()._install(root, mode, slot, transform, baseline_dir, "strict")
