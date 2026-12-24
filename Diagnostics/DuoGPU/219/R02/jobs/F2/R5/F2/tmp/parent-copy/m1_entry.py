"""M1 apply219 --night-a1 input only. Never install this intermediate chain."""
import importlib.util
from pathlib import Path


def _core():
    spec = importlib.util.spec_from_file_location("f2_generator", Path(__file__).with_name("patch.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def transform(src, mode="on"):
    return _core()._build(src, mode, "entry", m1_chain=True)
