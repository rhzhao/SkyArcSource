"""Check which mechanisms actually enter the direct Metal command and original F shaders."""
from common import *
import re
def run():
    cut=D/'work/labcut/graphics/src/apple'
    mobile=D/'work/f231/graphics/src/apple'
    mtl=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/cargo/registry/src/index.crates.io-1949cf8c6b5b557f/metal-0.31.0/src/encoder.rs')
    files=[J/'source.py',J/'common.py',mtl,R/'replay1/geometry.csv']
    for n in ['MacOSX','iPhoneOS']:
        h=Path(f'/Applications/Xcode.app/Contents/Developer/Platforms/{n}.platform/Developer/SDKs/{n}.sdk/System/Library/Frameworks/Metal.framework/Headers/MTLRenderCommandEncoder.h')
        files.append(h)
        b=h.read_bytes()
        assert sha(b)=='7ac9550f7e961e5f436198e9cb6389191442903d2632fb594d632d6f03f078a7'
        lines=b.decode().splitlines()
        assert lines[734].strip()=='@method drawIndexedPrimitives:indexCount:indexType:indexBuffer:indexBufferOffset:'
        assert 'indexBufferOffset must be a multiple of the index size' in lines[740]
        assert 'indirectBufferOffset must be a multiple of 4' in lines[774]
    binding=mtl.read_text().split('pub fn draw_indexed_primitives(')[1].split('pub fn draw_indexed_primitives_instanced(')[0]
    assert 'indexBufferOffset: index_buffer_offset' in binding and 'indirect' not in binding
    for root in (A,mobile,L,cut):
        files.extend(root/n for n in ['geometry.rs','scene.rs','pipeline.rs','bench219/F/daylight.metal','trace.rs'])
        geom=(root/'geometry.rs').read_text()
        assert 'if count <= 65536' in geom
        draw=geom.split('pub fn draw(&self, enc:')[1].split('pub(super) fn has_trees(')[0]
        assert draw.count('enc.draw_indexed_primitives(')==1 and 'u64::from(ix.start) * width' in draw
        assert 'enc.set_vertex_buffer(0, Some(&self.v), 0)' in draw
        assert 'UInt16 => 2' in draw and 'UInt32 => 4' in draw and 'offset % 4' not in draw
        m=(root/'bench219/F/daylight.metal').read_text()
        assert sha(m.encode())==F and not re.search(r'\[\[[^\]]*\bprimitive_id\b',m)
        ps=(root/'pipeline.rs').read_text()
        assert 'MTLPixelFormat::Depth32Float' in ps and 'facade: pipe("facade_vs", "facade_fs")?' in ps
        source=(root/'scene.rs').read_text()
        assert all(k in source for k in ('MTLCompareFunction::GreaterEqual','opaque: depth(d, true, true)','MTLStoreAction::DontCare','z.set_clear_depth(if color.is_some() { 0. } else { 1. })','b.add(&m, false)','b.add(&city, false)','reflected_runs(','pass("Edge AA and grade"'))
    pre=(L/'scene.rs').read_text().split('// Entire file is confined')[0]
    after=(cut/'scene.rs').read_text().split('// Entire file is confined')[0]
    assert pre==after
    for n in ('trace.rs','geometry.rs','pipeline.rs','frame.rs','route/nora.rs','bench219/F/daylight.metal'):
        files.extend([L/n,cut/n]);assert (L/n).read_bytes()==(cut/n).read_bytes()
    lines=[]
    for i,k in enumerate(m.splitlines(),1):
        if 'primitive_id' in k:
            assert 'hit.primitive_id' in k or 'query.get_candidate_primitive_id()' in k
            lines.append([i,'AS_intersection',k.strip()])
    assert len(lines)==7
    table('primitive_source.csv','line,context,expression',lines)
    pins={int(x['page']):x for x in rows(R/'replay1/geometry.csv')}
    alignment=[];obs=[]
    for name in ['r2b-f','r2b-f2','r2b-tile','r2b-f3','d3cut01-f1','d3cut01-split','d3cut01-f2']:
        path=M/name/'draws.csv';files.append(path)
        g=defaultdict(Counter)
        for row in rows(path):
            s,p,a,b,w=map(int,[row[k] for k in ('serial','page','first_index','end_index','index_bytes')])
            base=pins[p]
            assert w==int(base['index_bytes']) and 0<=a<b<=int(base['indices']) and a%3==b%3==0
            assert a*w%w==0 and b*w<=int(base['index_buffer_bytes'])
            g[s][w]+=1;g[s]['odd4']+=int(a*w%4!=0)
            if a*w%4!=0:
                assert w==2 and p==3
                obs.append([name,s,p,a,b,w,a*w])
        for s in sorted(g):alignment.append([name,s,g[s][2],g[s][4],g[s]['odd4']])
    table('alignment.csv','run,serial,u16_draws,u32_draws,non4_starts',alignment)
    table('alignment_non4.csv','run,serial,page,first,end,width,offset_B',obs)
    listed(files,'source_inputs.sha256')
    print('Direct API and shader signatures consistent across four copies, seven RT ID uses')
    print((J/'alignment_non4.csv').read_text())
if __name__=='__main__':run()
