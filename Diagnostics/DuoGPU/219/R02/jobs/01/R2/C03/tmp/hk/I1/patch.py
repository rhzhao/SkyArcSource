import pathlib
def apply_hooks(root):
    p=pathlib.Path(root)/"graphics/src/apple/mod.rs"; s=p.read_text()
    p.write_text(s.replace("mod lab218;\n","mod lab218;\n#[cfg(target_os = \"ios\")]\nmod meter;\n",1))
