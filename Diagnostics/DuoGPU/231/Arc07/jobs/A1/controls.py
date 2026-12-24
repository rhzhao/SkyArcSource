"""Falsification. Side table and scalar changes in RAM only. Never patch an asset.
Use hypothetical ready and proof flags to make individual rejection tests
non-vacuous. These flags are never passed to production or the main audit."""
from routes import *
from policy import classify
from material_semantics_checker import capabilities_for_material_id_with_ulp
from collections import Counter,defaultdict
from itertools import product
from random import Random
import numpy as np
def brute_force(seq,cap):
    best=None
    for labels in product(*(tuple(dict.fromkeys((q,'F'))) for *_,q,aa,nn in seq)):
        c=changes(labels)
        if c>2: continue
        pairs=[j for j in range(1,len(seq)) if labels[j]!=labels[j-1]]
        if any(not seq[j][5] for j in pairs): continue
        d=sum(seq[j][6] for j in pairs)
        if d>cap: continue
        t=sum((seq[j][3]-seq[j][2])//3 for j,v in enumerate(labels) if v!='F')
        obj=(t,-c,-d)
        if best is None or obj>best: best=obj
    return (best[0],-best[1],-best[2])
def stress():
    rng=Random(231)
    tested=0
    # Tiny instances cover every possible label arrangement through six
    # subranges. Boundaries vary by deterministic random and include odd
    # halfword alignments. Objective equality is checked against exhaustive
    # enumeration, independent of the DP's tie path.
    for n in range(7):
        for labels in product('OMF',repeat=n):
            start=0;pi=0;seq=[]
            for j,q in enumerate(labels):
                split=(j>0 and rng.choice([True,False]))
                if j and not split: pi+=1
                end=start+3*rng.randrange(1,30)
                seq.append((pi,1,start,end,q,not split or start%2==0,split))
                start=end
            for cap in (0,1,2):
                assert optimize(seq,cap)[:3]==brute_force(seq,cap)
                tested+=1
    return tested
def reject(f):
    try:
        f()
    except (AssertionError,IndexError,ValueError): return True
    return False
def main():
    cases=[]
    def record(name,actual,want,context=''):
        assert actual==want,(name,actual,want)
        cases.append(dict(case=name,expected=want,observed=actual,detail=context))
    reg={r['id']:r for r in rows('registry.csv')}
    obj={r['id']:r for r in rows('object_materials.csv')}
    ids=lambda uid:set(map(int,obj[uid]['ids'].split('|')))
    caps=lambda uid:set().union(*(capabilities_for_material_id_with_ulp(k)[0] for k in ids(uid)))
    old='06-0020d7c429'; old2='06-0339b656d2'; a='04-00852f5fc5'; b='04-030d81df18'
    castle='06-fb8ffb168b'; station='01-ad6a7e41b0'; hall='01-dad2b64923'
    assert reg[old]['family']==reg[old2]['family']=='阶梯'
    record('same_old_family_different_keys',str(sorted(ids(old)^ids(old2))),'[32]',old+' '+old2)
    assert reg[station]['family']==reg[hall]['family']=='Terminus'
    record('same_station_family_different_caps',' '.join(sorted(caps(station)^caps(hall))),'CAP_STREET_CONTACT',station+' '+hall)
    record('same_keys_different_look',ids(a)==ids(b) and caps(a)==caps(b) and reg[a]['style']!=reg[b]['style'],True,a+' '+b)
    record('whole_page_O_plus_M',candidate([reg[old]['style'],reg[b]['style']]),'F','insert curtain body')
    record('whole_page_O_plus_S',candidate([reg[old]['style'],reg[castle]['style']]),'F','insert special finish')
    record('whole_page_O_plus_U',candidate(['O','U']),'F','unknown object')
    record('whole_page_O_plus_incomplete',candidate(['O','F']),'F')
    record('empty_set',candidate([]),'F')
    record('missing_finish',classify(reg[old]['family'],reg[old]['use'],'',reg[old]['bays'],reg[old]['roof'])[0],'F')
    record('same_key_O_M_O_redundant_changes',changes([reg[id_]['style'] for id_ in [a,b,a]])-changes([caps(uid) for uid in [a,b,a]]),2)
    record('all_O_with_glass_key',sum(int(r['glass_direct'])>0 for r in obj.values() if r['style']=='O'),1410)
    record('page_12_unassigned_dominates',pages[12]['hint'],'F',str(pages[12]['U'])+' unknown triangles')
    record('page_19_31_retains_fallback',pages[19]['hint'],'F',str(pages[19]['n31'])+' authored 31')
    # Vetoes evaluated with all other assumptions true. This isolates stale,
    # mismatched, missing or unproved inputs. No real proof token is minted.
    ordinary=material_set(tiles[14])
    def check(hint='O',keys=None,style='O',gen=1,expected=1,mixed=0,excluded=EX,
              pso=True,shader=True,mapview=False,interp=True,raw=True,order=True,extra=0,
              positive=True,bound1=True,bound2=True,full=True):
        if keys is None: keys=ordinary
        spec=PageSpec(14,6,499073,mixed,set(keys),gen,style)
        template=TemplateSpec(hint,set(excluded),preserves_raw_paint_w=raw,
                            preserves_index_order=order,extra_draws=extra)
        z=verify_route_decision(page=spec,template=template,expected_generation=expected,
               shader_sha_ok=shader,pso_ready=pso,map_or_preview=mapview,
               plan_kind='plan_a_style' if hint=='O' else 'plan_b_capability',
               interpolation_bound_proved=interp,indirect_caller_audited=True)
        out=vet(hint,same_stamp=(gen==expected),ready=pso,f_available=full,
            well_formed=not mixed and raw and order and not extra and not mapview,
            known=bool(keys) and set(keys)<=KNOWN_MATERIAL_IDS,
            rounded31_impossible=bound1,raw31_impossible=bound2,
            semantic_map_ok=z['admitted'] and excluded==EX,positive_control=positive)
        return out
    for h in ['O','N01']:
        term=lambda **kw:check(hint=h,**kw)
        record(h+'_hypothetical_ready_positive',term(),h,'synthetic only')
        record(h+'_inject31_same_page',term(keys=ordinary|{31},gen=2,expected=2),'F')
        record(h+'_late_pre_edit',term(gen=1,expected=2),'F')
        record(h+'_undo_previous_table',term(gen=1,expected=3),'F')
        record(h+'_undo_new_stamp_hypothetical',term(gen=3,expected=3),h,'synthetic only')
        record(h+'_late_edit_after_undo',term(gen=2,expected=3,keys=ordinary|{31}),'F')
        record(h+'_unknown_id',term(keys={127}),'F')
        record(h+'_empty_geometry',term(keys=set()),'F')
        record(h+'_mixed_30_32_32',term(keys={30,32},mixed=1),'F','0.5*30+0.25*32+0.25*32=31')
        record(h+'_one_predicate',term(excluded={sorted(EX)[0]}),'F')
        record(h+'_other_predicate',term(excluded={sorted(EX)[1]}),'F')
        for option,value in {'pso':False,'shader':False,'mapview':True,'interp':False,'raw':False,'order':False,
                   'extra':1,'positive':False,'bound1':False,'bound2':False,'positive_missing':None}.items():
            record(h+'_'+option,term(**{option.split('_')[0]:value}),'F')
        record(h+'_no_F',term(full=False),'A')
    record('ordinary_no_tag',check(style=None),'F')
    # A missing proof on an otherwise pure page must independently reject.
    record('no_precision_certificate',check(interp=False,positive=True),'F')
    record('ordinary_key_31_bypass_style',check(keys=ordinary|{31}),'F','O retained, capability rejects even with synthetic ready')
    # Parser, cut and ordering fault injection. Include the original unaligned
    # case: legal at its original position in this model only, never as a cut.
    one=parents[0]
    original=proposal('A1','L0',0)[0][3]
    record('drop_last',reject(lambda:validate('A1','L0',one,original[:-1])),True)
    record('duplicate_first',reject(lambda:validate('A1','L0',one,[original[0]]+original)),True)
    record('reversed',reject(lambda:validate('A1','L0',one,original[::-1])),True)
    invalid=[x.copy() for x in original];invalid[12][2]+=3
    record('gap_at_start',reject(lambda:validate('A1','L0',one,invalid)),True)
    invalid=[x.copy() for x in original];invalid[18][4]='O'
    record('force_19_ordinary',reject(lambda:validate('A1','L0',one,invalid)),True)
    rec=next(r for t in tiles.values() for r in t if r['split_ok']=='0')
    p=int(rec['page']);x=int(rec['first_index'])
    seq=[(0,p,0,x,'O',True,False),(0,p,x,x+3,'F',False,True)]
    record('misaligned_new_cut',optimize(seq,1)[0],0,str(x)+' indices * '+pages[p]['width']+' bytes')
    x+=3
    assert x*int(pages[p]['width'])%4==0
    seq=[(0,p,0,x,'O',True,False),(0,p,x,x+3,'F',True,True)]
    record('budget_zero',optimize(seq,0)[0],0)
    record('aligned_positive_control',optimize(seq,1)[0],x//3,'synthetic next triangle, aligned offset')
    record('exhaustive_small_DP',stress(),3279)
    emit('counterexamples.csv',cases)
    print('PASS',len(cases),'cases and 3279 tiny DP problems')
if __name__=='__main__': main()
