"""Offline trace of scene.rs subset() and geometry.rs draw(). No Metal.
P1 labels have the *entire* F material logic. Preparation and PSO availability
are hypothetical test inputs. Output never enables a production selection.
"""
from dataclasses import dataclass,replace
from collections import Counter,defaultdict
import json,sys
from routes import *
from policy import B
G=B/'graphics/src/apple'
SHADERS={'daylight':'d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
         'clear_dusk':'01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc'}
def digest(obj): return sha(json.dumps(obj,sort_keys=True,separators=(',',':')).encode())
def audit_src():
    anchors={'scene.rs':{325:'fn subset',332:'tiles.iter().filter',333:'ix.end != t.far.start',
              340:'m.draw(e, ix)',1186:'use_daylight',1188:'use_clear_dusk',1760:'if edges219',
              1765:'e.set_render_pipeline_state(&pipes.facade)',1769:'for m in &self.city',
              1770:'e.set_render_pipeline_state(if m.facade',1771:'subset(m, e, &m.scenery'},
             'geometry.rs':{111:'else { 0 }',234:'pub fn draw',235:'if ix.is_empty()',242:'set_vertex_buffer',
                            243:'draw_indexed_primitives',248:'u64::from(ix.start) * width'},
             'pipeline.rs':{42:'(Char4, 12)',311:'facade: pipe("facade_vs", "facade_fs")',
                          312:'facade_depth:',313:'facade_mirror:'}}
    ledger=[]
    for name,lookup in anchors.items():
        path=G/name
        lines=path.read_text().splitlines()
        for j,frag in lookup.items():
            assert frag in lines[j-1],(name,j)
            ledger.append(dict(path=str(path),line=j,text=lines[j-1].strip(),source_sha=sha(path.read_bytes())))
    for name,h in SHADERS.items(): assert sha((G/f'bench219/F/{name}.metal').read_bytes())==h
    emit('host_sources.csv',ledger)

def static(arm):
    return tuple(seg[-1] for seg in proposal(arm,'L0',0)[0][3])
def subset(sid):
    # Visibility mask from D1; independent replay of merging adjacent visible
    # tile intervals. Empty encoded calls are excluded exactly as in draw().
    visible=defaultdict(set)
    for p,a,b in parents[sid]:
        for t in span(p,a,b): visible[p].add(int(t['tile']))
    emitted=[]; attempted=0
    for p in pages:
        start=end=0
        for t in tiles[p]:
            if int(t['tile']) not in visible[p]: continue
            a,b=int(t['first_index']),int(t['end_index'])
            if end!=a:
                attempted+=1
                if start!=end: emitted.append((p,start,end))
                start=a
            end=b
        attempted+=1
        if start!=end: emitted.append((p,start,end))
    assert emitted==parents[sid]
    return emitted,attempted

@dataclass(frozen=True)
class Snapshot:
    arm:str
    shader:str
    digest:str
    abi:str
    epoch:int
    page_content:tuple
    styles:tuple

def snapshot(arm,lib):
    # Offline model uses synthetic epoch 1. Production needs content-addressed
    # vertex/index/texture data, scene, RT/hit-table and material revisions.
    a=tuple(digest([pages[p],tiles[p]]) for p in pages)
    return Snapshot(arm,lib,SHADERS[lib],'test:facade24:native:shared-F-resources:unchanged-attachments-and-state',
                    1,a,static(arm))
@dataclass(frozen=True)
class Gate:
    arm_requested:bool=True
    main_view:bool=True
    map_or_preview:bool=False
    edges219_or_probe:bool=False
    actual_library_match:bool=True
    facet_table_ok:bool=True
    full_logic:bool=True
    same_snapshot:bool=True
    ready_p1:bool=True
    ready_f:bool=True
    ready_a:bool=True

def preflight(expected,loaded,gate):
    fallback='F' if gate.ready_f else ('A' if gate.ready_a else 'defer')
    if gate.map_or_preview or not gate.main_view or gate.edges219_or_probe or not gate.arm_requested:
        return 'original',()
    if fallback!='F' or not all(v is True for v in [gate.ready_p1,gate.actual_library_match,
                                           gate.facet_table_ok,gate.full_logic,gate.same_snapshot]):
        return fallback,()
    if (expected!=loaded or loaded.epoch<1 or SHADERS.get(loaded.shader)!=loaded.digest
           or len(loaded.page_content)!=len(pages) or len(loaded.styles)!=len(pages)
           or changes(loaded.styles)>2 or len(set(loaded.styles)-{'F'})>2):
        return fallback,()
    return 'P1',loaded.styles

def fault_test(s):
    # Reject whole stale/malformed snapshot before the first city call.
    out=[]
    def test(label,target,loaded=s,gate=Gate()):
        mode,_=preflight(s,loaded,gate)
        assert mode==target,(label,mode)
        out.append(dict(arm=s.arm,library=s.shader,fault=label,expected=target,result=mode))
    test('hypothetical_all_ready','P1')
    for field in ['arm_requested','main_view','map_or_preview','edges219_or_probe','actual_library_match','facet_table_ok',
                  'full_logic','same_snapshot','ready_p1','ready_f']:
        g=Gate()
        test(field,'original' if field in ('arm_requested','main_view','map_or_preview','edges219_or_probe') else
             'A' if field=='ready_f' else 'F',gate=replace(g,**{field:not getattr(g,field)}))
    test('no_F_no_A','defer',gate=Gate(ready_f=False,ready_a=False))
    test('unknown_readiness','F',gate=Gate(ready_p1=None))
    test('late_old_epoch','F',replace(s,epoch=s.epoch-1))
    test('undo_new_epoch','F',replace(s,epoch=s.epoch+2))
    test('shader_digest','F',replace(s,digest='changed'))
    test('abi_mismatch','F',replace(s,abi='different'))
    test('omitted_last','F',replace(s,page_content=s.page_content[:-1]))
    test('mutated_last_page','F',replace(s,page_content=(*s.page_content[:-1],'mutated')))
    test('wrong_order','F',replace(s,page_content=s.page_content[::-1]))
    test('same_id_relabelled','F',replace(s,styles=('F',)*len(s.styles)))
    return out

def main():
    audit_src()
    receipt=[];err=[];full=[];failures=[];plans=[];summary=[]
    for arm,where in [('A1',Path.cwd()),('B2',B2)]:
        scheduled={}
        for lib in SHADERS:
            snap=snapshot(arm,lib)
            failures.extend(fault_test(snap))
            assert preflight(snap,snap,Gate(ready_p1=False))==('F',())
            mode,tags=preflight(snap,snap,Gate())
            assert mode=='P1'
            scheduled[lib]=tags
            for p,h in zip(pages,tags):
                # No exclusions at P1. Unknown IDs, duplicate/late/missing
                # versions, fallback availability are checked separately.
                ids=material_set(tiles[p])
                route=verify_route_decision(page=PageSpec(p,int(pages[p]['layer']),int(pages[p]['triangles']),0,ids,1,h if h=='O' else None),
                         template=TemplateSpec('P1' if h!='F' else 'F',set(),is_fallback_f=h=='F'),
                         expected_generation=1,shader_sha_ok=True,pso_ready=True,map_or_preview=False,
                         plan_kind='plan_a_style' if arm=='A1' else 'plan_b_capability',
                         interpolation_bound_proved=False,indirect_caller_audited=False)
                assert route['admitted'] and not route['excluded_caps']
                plans.append(dict(arm=arm,library=lib,page=p,style_hint=h,symbolic_p1='P1' if h!='F' else 'F',
                             effective='F',snapshot_test_key=snap.page_content[p-1],removed_capabilities=0,shader=snap.digest))
        assert scheduled['daylight']==scheduled['clear_dusk']
        hints=defaultdict(list)
        for r in rows(where/'routes.csv'):
            if r['level']=='L0': hints[int(r['serial'])].append(r['hint'])
        tags=scheduled['daylight']
        assert changes(tags)==2
        for s in poses:
            draws,attempted=subset(s)
            trace=[(p,a,b,int(pages[p]['width']),a*int(pages[p]['width'])) for p,a,b in draws]
            same_order=[(p,a,b,int(pages[p]['width']),a*int(pages[p]['width'])) for p,a,b in parents[s]]
            assert trace==same_order
            ds=[tags[p-1] for p,a,b in draws]
            assert ds==hints[s]
            used={p for p,a,b in draws}
            naive=[tags[p-1] if p in used else 'F' for p in pages]
            # Pages 1..22 only. Original town setter excluded from both totals.
            receipt.append(dict(arm=arm,serial=s,t=poses[s][0],shot=poses[s][1],parents=len(draws),
                       hypothetical_p1_draws=sum(h!='F' for h in ds),extra_draws=0,subset_calls=22,
                       subset_attempted_draws=attempted,suppressed_empty_ranges=attempted-len(draws),
                       setters_p0=22,setters_p1=22,p1_draw_label_changes=changes(ds),p1_setter_label_changes=changes(tags),
                       naive_empty_F_changes=changes(naive),naive_violates=int(changes(naive)>2),
                       unaligned_existing=sum(x[4]%4!=0 for x in trace),unchanged_trace_sha=digest(trace),
                       actual_switches='',gpu_ms=''))
            for p,a,b,w,offset in trace:
                if offset%4: err.append(dict(arm=arm,serial=s,page=p,first_index=a,end_index=b,width=w,offset=offset,
                                   operation='existing_offset_preserved_no_additional_cut'))
        for name in names:
            group=[r for r in receipt if r['arm']==arm and r['serial'] in window[name]]
            add=lambda k:sum(r[k] for r in group)
            summary.append(dict(arm=arm,window=name,frames=len(group),parents=add('parents'),
                    hypothetical_p1_draws=add('hypothetical_p1_draws'),extra_draws=add('extra_draws'),
                    p0_facade_setters=add('setters_p0'),p1_facade_setters=add('setters_p1'),
                    predicted_draw_changes=add('p1_draw_label_changes'),predicted_setter_changes=add('p1_setter_label_changes'),
                    peak_setter_changes=max(x['p1_setter_label_changes'] for x in group),
                    empty_F_peak=max(x['naive_empty_F_changes'] for x in group),
                    empty_F_exceeded=add('naive_violates'),unaligned_existing=add('unaligned_existing'),
                    actual_p1='',actual_switches='',cold_ms='',resident_bytes=''))
    emit('p1_table.csv',plans);emit('p1_trace.csv',receipt);emit('p1_faults.csv',failures)
    emit('p1_windows.csv',summary);emit('original_offsets.csv',err)
    print('symbolic P1',len(receipt),'traces',len(failures),'gate cases')
    for x in summary:
        if x['window']=='all690': print(x)
if __name__=='__main__': main()
