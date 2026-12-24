"""Extract four unchanged functions from the pinned 218 Apple source."""
from pathlib import Path
import pins

def build(out):
    baseline=pins.D/'baseline/src218'
    hashes=pins.read(pins.D/'baseline/218.sha256')
    def read(rel):
        file=baseline/rel
        assert pins.digest(file)==hashes[rel]
        return file.read_text()
    geo=read('graphics/src/apple/geometry.rs')
    scene=read('graphics/src/apple/scene.rs')
    survey=read('graphics/src/world/survey.rs')
    def span(src,start,end):
        assert src.count(start)==1
        i=src.index(start)
        return src[i:src.index(end,i)]
    draw=span(geo,'    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {','    pub(super) fn has_trees(')
    runs=span(scene,"fn subset<'a>(",'fn triangle(e: &Encoder')
    mirror=span(survey,'pub(crate) fn mirror_runs(', '#[cfg(test)]')
    full=pins.PARENT/'V1/full/graphics/src/apple'
    assert draw in (full/'geometry.rs').read_text() and runs in (full/'scene.rs').read_text()
    text=(pins.J/'page_test.rs.in').read_text()
    for token,body in [('DRAW',draw),('RUNS',runs),('MIRROR',mirror)]:
        mark='/* '+token+' */'
        assert text.count(mark)==1
        text=text.replace(mark,body)
    (out/'page_model.rs').write_bytes((pins.J/'page_model.rs').read_bytes())
    path=out/'page_test.rs'
    path.write_text(text)
    print('218 real draw, subset, reflected_runs and mirror_runs with a CPU command recorder')
    return path
