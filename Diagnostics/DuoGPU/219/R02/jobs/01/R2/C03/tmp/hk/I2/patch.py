import pathlib
A="        cmd.present_drawable(drawable);\n"
def apply_hooks(root):
    p=pathlib.Path(root)/"graphics/src/apple/render.rs"; s=p.read_text()
    assert s.count(A)>=1 and "// I2-219 submission" not in s
    p.write_text(s.replace(A, A+"        // I2-219 submission\n",1))
def revert_hooks(root):
    p=pathlib.Path(root)/"graphics/src/apple/render.rs"; s=p.read_text()
    p.write_text(s.replace("        // I2-219 submission\n","",1))
