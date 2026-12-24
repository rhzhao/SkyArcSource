from pathlib import Path
D=Path(__file__).resolve().parents[2]
r=Path('graphics/src/apple/review.rs')
s=(D.parents[1]/'228/F406/work/f230'/r).read_text()
f=D/'work/labmac'/r
assert not f.is_symlink() and f.stat().st_nlink==1
assert f.read_text().startswith(s)
f.write_text(s+'\n'+Path(__file__).with_name('test.rs').read_text())
