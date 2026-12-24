"""Compile only the three 218 traversal functions and the 218 draw with a CPU encoder."""
from pathlib import Path
from hashlib import sha256
import csv
import subprocess
from static_check import BASE, D, OUT, PEER


def source():
    index={name:h for h,name in (ln.split(None,1) for ln in (D/'baseline/218.sha256').read_text().splitlines())}
    def read(path):
        assert sha256(path.read_bytes()).hexdigest()==index[str(path.relative_to(D/'baseline/src218'))]
        return path.read_text()
    scene=read(BASE/'scene.rs')
    geom=read(BASE/'geometry.rs')
    survey=read(BASE.parent/'world/survey.rs')
    main=scene[scene.index("fn subset<'a>("):scene.index('fn triangle(')]
    draw=geom[geom.index('    pub fn draw(&self, enc: &RenderCommandEncoderRef'):geom.index('    pub(super) fn has_trees(')]
    runs=survey[survey.index('pub(crate) fn mirror_runs('):].split('\n}',1)[0]+'\n}'
    assert 'm.draw(e, ix);' in main and 'u64::from(ix.start) * width' in draw
    assert 'e.set_vertex_bytes(0,' in scene and 'proxy.draw(e, 0..end)' in scene
    with (PEER/'V1/evidence/pages.csv').open() as f:pages=list(csv.DictReader(f))
    assert len(pages)==22 and [r['page'] for r in pages if r['width']=='2']==['3']
    model=Path(__file__).with_name('page_cpu.rs').read_text()
    return model+'\nimpl Geometry {\n'+draw+'}\nmod world {pub mod survey {use crate::{Range,Tile};\n'+runs+'}}\n'+main


if __name__=='__main__':
    src=OUT/'page_fixture.rs'
    src.write_text(source())
    exe=OUT/'page_fixture'
    subprocess.run(['rustc','--edition','2021','--test',src,'-o',exe],check=True)
    subprocess.run([exe,'--nocapture','--test-threads=1'],check=True)
