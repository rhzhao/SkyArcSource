#!/usr/bin/env python3
"""Add the tree-review camera hook to graphics/src/gpu.rs.

Usage: patch_gpu.py <graphics directory> [--check]
All edits are behind the tree-review feature. Repeating it changes nothing.
"""
import re
import sys
from pathlib import Path

FEATURE = '#[cfg(feature = "tree-review")]\n'
MODULE = re.compile(r"^\s*(pub\(crate\)\s+)?mod\s+tree_run\s*;", re.M)
# (name, anchor, text inserted after it, marker that shows it is present)
EDITS = [
    ("module", "mod traffic;\n",
     FEATURE + "pub(crate) mod tree_run;\n", None),
    ("field", "pub struct Renderer {\n    pub(crate) post: crate::post::Post,\n",
     "    " + FEATURE + "    review_view: std::cell::Cell<Option<(Vec3, Mat4)>>,\n",
     "    review_view: std::cell::Cell<Option<(Vec3, Mat4)>>,\n"),
    ("initial value", "        Self {\n            post: crate::post::Post::new(gpu, size),\n",
     "            " + FEATURE + "            review_view: Default::default(),\n",
     "            review_view: Default::default(),\n"),
    # Straight after the regular camera, before any use of eye or vp.
    ("camera", "Mat4::from_quat(rotation.conjugate()))\n        };\n",
     "        " + FEATURE + "        let (eye, vp) = self.review_view.get().unwrap_or((eye, vp));\n",
     "self.review_view.get().unwrap_or((eye, vp))"),
]


def main():
    args = [a for a in sys.argv[1:] if a != "--check"]
    if len(args) != 1:
        sys.exit(__doc__)
    path = (Path(args[0]) / "src/gpu.rs").resolve(strict=True)
    if "base" in path.parts:
        sys.exit(f"refused: {path} is the frozen base")
    text = original = path.read_text(encoding="utf-8")
    for name, anchor, added, marker in EDITS:
        present = MODULE.search(text) if marker is None else marker in text
        if present:
            print(f"{name}: already present")
            continue
        count = text.count(anchor)
        if count != 1:
            sys.exit(f"{name}: anchor found {count} times, nothing written")
        text = text.replace(anchor, anchor + added)
        print(f"{name}: ready")
    if "--check" in sys.argv:
        print("check only, nothing written")
    elif text != original:
        path.write_text(text, encoding="utf-8")
        print(f"written: {path}")


if __name__ == "__main__":
    main()
