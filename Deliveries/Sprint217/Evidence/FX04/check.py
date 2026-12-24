"""Run with python3 -B check.py. Add --save NAME for a new local evidence directory."""
import argparse
import csv
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from fixture import STATES, SCENES, LIGHTS, SOURCES, N, PHASES, provenance
from transport import FULL, BLOCK, OPEN, OUT, evaluate, transport
from pipeline import frames, ballot, advance, draw, publish

if not __debug__:
    raise RuntimeError('Assertions are acceptance gates. Do not use python -O.')
HERE = Path(__file__).resolve().parent

def mismatch(ref,got):
    assert ref.groups.keys()==got.groups.keys()
    assert ref.paths.keys()==got.paths.keys()
    result = []
    for key,x in ref.groups.items():
        y = got.groups[key]
        if x.samples!=y.samples or x.visibility!=y.visibility or x.terrain!=y.terrain:
            result.append(('direct',key))
    for key,x in ref.paths.items():
        y = got.paths[key]
        for k,name in enumerate(x._fields):
            if x[k]!=y[k]:
                result.append((name,key))
    for r,x in ref.links.items():
        if got.links[r]!=x:
            result.append(('hit',(r,'all')))
    return result

def verify_cases(data):
    rows = []
    index = {s.event:i for i,s in enumerate(STATES)}
    def ref(event):
        return data[index[event]][0]
    def energy(event,r,name):
        return ref(event).paths[r,name].base

    # Independent conditions guard against agreement on a vacuous fixture.
    assert 0 < energy('mountain','street','sun') < energy('remove','street','sun') < energy('mountain','roof','sun')
    assert energy('mountain','door','sun')>energy('door_shut','door','sun')
    assert energy('mountain','gap','sun')>0 and energy('mountain','bridge','sun')>0
    assert energy('mountain','two_sided','sun')>0 and energy('mountain','leaf','sun')>0
    assert len(set(ref('mountain').groups['edge','sun'].visibility))>1
    assert 0<energy('mountain','far','sun')<energy('mountain','roof','sun')
    assert energy('car_cross','street','car')>0==energy('mountain','street','car')==energy('expand','street','car')
    assert not energy('mountain','tower','fire') and energy('ignite','tower','fire')>0
    assert energy('mountain','background','emission')>0
    assert not energy('burst','street','blast') and energy('expand','street','blast')>0
    assert 0<energy('afterglow','street','blast')<energy('remove','street','blast')
    assert energy('reuse_slot','street','blast')>0
    assert ref('remove').links['water']==('background','background')
    assert ref('undo').links['water']==('tower','tower')
    assert ref('pan_and_rain').links['water']==('tower','background')
    assert ref('pan_and_rain').links['glass']==('tower','tower')
    assert ref('remove').paths['glass','emission'].reflection>0
    assert energy('night','street','bolt')==energy('flash_off','street','bolt')==0
    assert energy('one_flash','street','bolt')>0
    assert energy('sky_only','street','bolt')==0 and energy('bolt_only','street','bolt')>0
    assert energy('twilight','street','sun')==energy('night','street','sun')==0
    assert energy('twilight','street','sky')!=energy('night','street','sky')
    assert not mismatch(ref('idle'),ref('unchanged'))
    assert energy('open_and_cut','street','sun')>energy('door_shut','street','sun')

    def inject(tag,event,got,expected,posted=None):
        baseline = ref(event)
        i = index[event]
        bad = mismatch(baseline,got)
        if posted is not None and posted[:3]!=ballot(i):
            bad.append(('publication',('all','all')))
        assert set(expected)<=set(bad), (tag,expected,bad[:10])
        if tag=='lost_single_flash':
            assert ('reflection',('water','bolt')) not in bad
        if tag=='drop_offscreen_flash':
            assert ('reflection',('glass','bolt')) not in bad
        counts = Counter(key for key,_ in bad)
        examples = []
        for effect,key in expected:
            if effect=='publication':
                a,b = ballot(i),posted[:3]
            elif effect=='direct':
                x,y = baseline.groups[key],got.groups[key]
                a,b = next(((j,p), (j,q)) for j,(p,q) in enumerate(zip(
                    zip(x.samples,x.visibility),zip(y.samples,y.visibility))) if p!=q)
            elif effect=='hit':
                a,b = baseline.links[key[0]],got.links[key[0]]
            else:
                a,b = getattr(baseline.paths[key],effect),getattr(got.paths[key],effect)
            examples.append(dict(effect=effect,key=key,forced=a,mutant=b))
        rows.append(dict(fault=tag,event=event,epoch=i,counts=dict(counts),examples=examples))

    def mutate(tag,event,r,l,method,also=()):
        i = index[event]
        rs,ls,ps = SCENES[i]
        rr = next(x for x in rs if x.name==r)
        ll = next(x for x in ls if x.name==l)
        f = ref(event)
        groups = dict(f.groups)
        groups[r,l] = evaluate(STATES[i],rr,ll,ps,method)
        links,paths = transport(STATES[i],rs,ps,groups)
        inject(tag,event,f._replace(groups=groups,links=links,paths=paths),
               [('direct',(r,l)),*also])

    mutate('erase_solar_residual','mountain','street','sun',OUT)
    mutate('backface_loses_sky','mountain','backwall','sun',OUT,[('base',('backwall','sky'))])
    mutate('street_covers_roof','mountain','roof','sun',BLOCK)
    mutate('solid_over_door','mountain','door','sun',BLOCK)
    mutate('solid_over_bridge','mountain','bridge','sun',BLOCK)
    mutate('solid_tree_box','mountain','gap','sun',BLOCK)
    mutate('discard_thin','mountain','leaf','sun',OUT)
    mutate('discard_back_leaf','mountain','two_sided','sun',OUT)
    mutate('opaque_window','mountain','pane','sun',BLOCK)
    mutate('centre_only','mountain','edge','sun',BLOCK)
    mutate('far_as_inner','mountain','far','sun',BLOCK)
    mutate('share_sun_shadow','car_cross','street','car',BLOCK)
    mutate('fire_leak','ignite','street','fire',OPEN)
    mutate('old_blast_radius','expand','street','blast',BLOCK)
    mutate('dim_cut','afterglow','street','blast',OUT)
    mutate('old_lamp_slot','reuse_slot','street','blast',BLOCK)
    mutate('street_lamp_leak','mountain','door','lamp',OPEN)
    mutate('lost_single_flash','one_flash','tower','bolt',OUT,[
        ('bounce',('street','bolt')),('reflection',('glass','bolt'))])
    mutate('drop_offscreen_flash','one_flash','background','bolt',OUT,[
        ('reflection',('water','bolt'))])

    def stale_path(tag,event,prior,r,src,field):
        f = ref(event)
        paths = dict(f.paths)
        old = getattr(ref(prior).paths[r,src],field)
        paths[r,src] = paths[r,src]._replace(**{field:old})
        inject(tag,event,f._replace(paths=paths),[(field,(r,src))])
    stale_path('stale_bounce_after_repaint','repaint','reuse_slot','street','lamp','bounce')
    stale_path('stale_glass_after_removal','remove','expand','glass','fire','reflection')
    stale_path('mirror_copied_across_waves','pan_and_rain','open_and_cut','water','emission','reflection')
    stale_path('sky_tied_to_bolt','sky_only','flash_off','glass','sky','reflection')
    stale_path('no_flash_expiry','flash_off','one_flash','water','bolt','reflection')

    # Deliberate endpoint-only bug in the actual incremental refresh. The
    # translated tower passes the receiver z=64 between z=0 and z=128.
    i = index['sweep_mid']
    _,bad = advance(i,data[i-1][1],{l:Counter() for l in LIGHTS},endpoints=True)
    inject('endpoints_only','sweep_mid',draw(i,bad),[('direct',('cross_block','sun'))])
    i = index['remove']
    old = data[i-1][1]
    assert publish(data[i][1],old,i) is data[i][1]
    inject('blind_table_write','remove',draw(i,old),[
        ('publication',('all','all')),('direct',('street','sun')),('direct',('street','fire'))],old)
    i = index['flash_off']
    inject('late_whole_frame','flash_off',ref('one_flash'),[
        ('publication',('all','all')),('reflection',('glass','bolt')),('base',('street','bolt'))],
        data[i-1][1])
    i = index['unchanged']
    assert not mismatch(ref('idle'),ref('unchanged'))
    inject('stale_but_equal','unchanged',ref('idle'),[('publication',('all','all'))],data[i-1][1])
    return rows

def run():
    counts = {l:Counter() for l in LIGHTS}
    phases = {p:Counter() for p in PHASES}
    saved,ledger = {},[]
    temporal = {l:Counter() for l in LIGHTS}
    wrong_transport = wrong_epoch = 0
    map_events = []
    last_map_key = None
    for a,b in zip(frames(False),frames(True)):
        i,phase,f = a[:3]
        j,stage,g,stats,rejected,batch = b
        assert (i,phase)==(j,stage)
        diff = mismatch(f,g)
        wrong_transport += sum(effect!='direct' for effect,key in diff)
        wrong_epoch += int(batch[:3]!=ballot(i,phase=='dynamic'))
        assert not diff, (i,phase,diff[:8])
        s = STATES[i]
        if phase=='dynamic' and s.period=='Night':
            # Input-driven wake-up test, including a failed submission and retry.
            # Repeat of the unchanged final frame must not trigger a redraw.
            key = s._replace(event='')
            tries = 0
            while key!=last_map_key:
                tries += 1
                if s.event=='one_flash' and tries==1:
                    continue
                last_map = g
                last_map_key = key
            assert not mismatch(f,last_map)
            map_events.append(dict(epoch=i,event=s.event,attempts=tries,
                          water_bolt=last_map.paths['water','bolt'].reflection,
                          glass_bolt=last_map.paths['glass','bolt'].reflection,
                          street_bolt=last_map.paths['street','bolt'].base))
        if phase=='stable':
            saved[i] = f,batch
        for key,ref in f.groups.items():
            r,name = key
            got = g.groups[key]
            assert got.emitted<=ref.emitted
            d = ref.emitted-got.emitted
            skipped = got.method in (OUT,BLOCK,OPEN)
            c = counts[name]
            c['groups'] += 1
            c['active'] += int(got.method!='off')
            c['lookups'] += int(got.method!='off')
            c['lookups_hit'] += int(key in batch.table)
            c['forced'] += ref.emitted
            c['candidate'] += got.emitted
            c['terrain_both'] += ref.terrain
            c['avoided'] += d
            c[got.method+'_avoided'] += d
            if phase=='dynamic':
                temporal[name].update(groups=1,lookups=int(got.method!='off'),
                    forced=ref.emitted,candidate=got.emitted,avoided=d,terrain_both=ref.terrain,
                    false_skip=int(skipped and got[:2]!=ref[:2]))
            c[got.method+'_groups'] += 1
            c['false_skip'] += int(skipped and got[:2]!=ref[:2])
            phases[phase]['groups'] += 1
            phases[phase]['forced'] += ref.emitted
            phases[phase]['candidate'] += got.emitted
            phases[phase]['avoided'] += d
        for (r,l),path in f.paths.items():
            ref,got = f.groups.get((r,l)),g.groups.get((r,l))
            ledger.append([i,s.event,s.period,phase,r,l,got.method if got else 'transport',
                           ref.emitted if ref else '',got.emitted if got else '',
                           ref.terrain if ref else '',*g.links[r],*path,*g.paths[r,l],
                           int(not diff)])
    assert len(saved)==len(STATES) and sum(x['groups'] for x in phases.values())==sum(len(s[0])*len(s[1])*len(PHASES) for s in SCENES)
    for l in LIGHTS:
        counts[l].update(stats[l])
        c = counts[l]
        assert c['lookups_hit']+c['rebuilt']==c['lookups']
        assert not c['false_skip'] and c['avoided']>=0
    negative = verify_cases(saved)
    assert [m['attempts'] for m in map_events]==[1,2,1,1,1,1,0]
    assert not wrong_epoch and not wrong_transport
    totals = Counter()
    for row in counts.values():
        totals.update(row)
    summary = dict(note='Synthetic CPU only. Saved queries already exclude zero power, point range and cone tests. Terrain is separate.',
                   epochs=len(STATES),evaluations=len(STATES)*len(PHASES),taps=N,
                   temporal_dynamic_by_light=temporal,map_events=map_events,
                   by_light=counts,by_phase=phases,totals=totals,
                   false_skip=sum(c['false_skip'] for c in counts.values()),
                   transport_checks=len(ledger),wrong_transport=wrong_transport,
                   rejected=rejected,wrong_published_version=wrong_epoch,faults_detected=len(negative))
    return summary,negative,ledger

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--save',metavar='NAME')
    opts = p.parse_args()
    src = provenance()
    result,negative,ledger = run()
    if opts.save:
        assert opts.save.isidentifier()
        dest = HERE/opts.save
        dest.mkdir()
        def archive(name,obj):
            (dest/(name+'.json')).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
        src['scripts'] = {f.name:sha256(f.read_bytes()).hexdigest() for f in sorted(HERE.glob('*.py'))}
        archive('source',src)
        archive('summary',result)
        archive('faults',negative)
        archive('events',[dict(epoch=i,state=s._asdict(),
                      receivers=[r._asdict() for r in rs],lights=[l._asdict() for l in ls],
                      panels=[x._asdict() for x in ps]) for i,(s,(rs,ls,ps)) in enumerate(zip(STATES,SCENES))])
        with (dest/'ledger.csv').open('w',newline='') as fp:
            w = csv.writer(fp)
            w.writerow('epoch event period phase receiver source decision forced candidate terrain bounce_id mirror_id ref_base ref_bounce ref_mirror base bounce mirror matched'.split())
            w.writerows(ledger)
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    main()
