"""Independent diagnostic of nominal family labels against actual generated
openings. Measure wall-plane gross rectangles and unreduced opening rectangles
(including doorways) at source. Never used to choose or amend a route."""
import ast,inspect,zlib,statistics,collections,bisect,struct
from replay import reg,v,logged,openings,PACK,readrows,csvout,digest,Path
import heritage150,east150,waterfront150
class Meter:
    def __init__(self,layer):
        self.layer=layer
        self.rows=sorted((r for r in readrows(Path('registry.csv')) if int(r['layer'])==layer),
                          key=lambda r:int(r['face0']))
        self.idx=[int(r['face0']) for r in self.rows]
        self.counts=collections.defaultdict(collections.Counter)
    def add(self,m,kind,w,h):
        assert self.layer==m.component
        r=self.rows[bisect.bisect_right(self.idx,m.faces)-1]
        assert int(r['face0'])<=m.faces<int(r['face1'])
        c=self.counts[r['id']]
        if w<=0 or h<=0: c['invalid_rectangles']+=1;return
        c[kind+'_m2']+=float(w*h)
        c[kind+'_count']+=1
        if kind!='wall':
            c['openings_m2']+=float(w*h)
            c['openings_count']+=1
    def results(self):
        out=[]
        for r in self.rows:
            if r['caller'] not in ('heritage150.heritage','east150._build','waterfront150.home'): continue
            c=self.counts.pop(r['id'])
            assert c['wall_m2']>c['openings_m2']>0
            out.append(dict(id=r['id'],family=r['family'],style_frozen=r['style'],caller=r['caller'],
                         nominal_horizontal=r['open_fraction'],gross_wall_m2=round(c['wall_m2'],6),
                         gross_aperture_m2=round(c['openings_m2'],6),
                         aperture_share=round(c['openings_m2']/c['wall_m2'],8),openings=c['openings_count'],
                         entry_openings=c['entry_count'],display_openings=c['display_count'],
                         excluded_invalid_rectangles=c['invalid_rectangles']))
        assert not self.counts,self.counts
        return out
def mark(m,kind,w,h): meter.add(m,kind,w,h)
def instrument(mod,fn,markers):
    src,line=inspect.getsourcelines(getattr(mod,fn))
    tree=ast.parse('\n'*(line-1)+''.join(src))
    seen=set()
    class Nodes(ast.NodeTransformer):
        def generic_visit(self,node):
            super().generic_visit(node)
            if not isinstance(node,ast.stmt) or node.lineno not in markers: return node
            l=node.lineno
            assert l not in seen
            seen.add(l)
            return [ast.increment_lineno(ast.parse(markers[l]).body[0],l-1),node]
    node=Nodes().visit(tree)
    assert seen==markers.keys()
    mod.__a1_meter=mark
    exec(compile(node,mod.__file__,'exec'),vars(mod))
instrument(heritage150,'_wall',{379:"__a1_meter(m,'wall',edge.w,floors[-1]-floors[0])",
    401:"__a1_meter(m,'entry' if door else 'display' if display else 'window',span,head-sill)"})
instrument(east150,'_wall',{240:"__a1_meter(m,'wall',span,levels[last]-levels[first])",
    298:"__a1_meter(m,'entry' if entry else 'window',right-left,head-low)"})
instrument(waterfront150,'opening',{101:"__a1_meter(f.m,'wall',pitch,h) if not hotel else None",
    112:"__a1_meter(f.m,'entry' if door else 'window',width,head-sill) if not hotel else None"})
# Avoid any measurements of the separately registered hotel.
out=[]
for layer in (4,6):
    meter=Meter(layer);logged.clear();openings.clear()
    m=v.trace_layer(layer)
    raw=zlib.decompress(PACK[layer].read_bytes())
    assert struct.unpack_from('<8sIII',raw)==(b'KOVIK005',m.faces,m.vertices,m.indices)
    assert memoryview(raw)[20:20+len(m.records)]==m.records
    assert set(logged)=={r['id'] for r in meter.rows}
    for r in meter.rows:
        actual=logged[r['id']]
        assert (actual['face0'],actual['face1'])==(int(r['face0']),int(r['face1']))
    q=meter.results()
    print('exact face streams',layer,len(q),digest(m.records),flush=True)
    out+=q
    del m,raw
assert len(out)==1372
summary=[]
for caller,style in sorted({(r['caller'],r['style_frozen']) for r in out}):
    vals=[r for r in out if r['caller']==caller and r['style_frozen']==style]
    shares=[r['aperture_share'] for r in vals]
    summary.append(dict(caller=caller,style_frozen=style,objects=len(vals),min=min(shares),median=statistics.median(shares),
                        max=max(shares),gross_aperture_share=sum(r['gross_aperture_m2'] for r in vals)/sum(r['gross_wall_m2'] for r in vals),
                        skipped_invalid=sum(r['excluded_invalid_rectangles'] for r in vals)))
csvout('apertures.csv',out);csvout('aperture_summary.csv',summary)
