"""Audit frozen PH q2 probe set. Read only the explicitly named inputs."""
import collections
import csv
import hashlib
import json
from pathlib import Path
from statistics import median

OUT = Path(__file__).resolve().parent
D = OUT.parent.parent
CASES = {'27':'2500','20':'2000','21':'3600','28':'7850'}
PROBES = ['PH1'+s for s in 'building vegetation aircraft terrain water'.split()]
PROBES += ['PH2'+s for s in 'pane glass indirect fog'.split()]
PROBES += ['PH3'+s for s in 'sun_rt tree_shadow all_shadow city_rt detail_rt relief_rt'.split()]
TRACK = {'Survey and flight':'main','Planar reflection':'mirror',
         'Condensation':'mist','Cloud volume':'cloud',
         'Articulated aircraft sunlight':'solar','Edge AA and grade':'grade'}

def read(p):
    with p.open() as f:
        return list(csv.DictReader(f))

def dump(name, rows):
    with (OUT/name).open('w') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def drift(a,b):
    return max(a,b)/min(a,b)-1

def measure(root, cam, direction, probe):
    data = [x for x in read(root/'raw.csv') if x['id']==cam]
    assert [x['arm'] for x in data] == list('AAAABBBBBBBBAAAA')
    byserial = {}
    for j,x in enumerate(data):
        assert x['ms']==CASES[cam]
        assert (x['weather'],x['vis'],x['lib'],x['quality'],x['rep'],x['pending'],x['sea'],x['skip'])==('0','0','hardware','2','0','false','1','0')
        assert (int(x['frame']),int(x['slot']))==(3+j%4,j//4)
        byserial[x['serial']]={'gpu':float(x['gpu_ms']),'cpu':float(x['encode_ms'])}
    assert len(byserial)==16
    for x in read(root/'stages.csv'):
        if x['id']!=cam: continue
        out=byserial[x['repeat']]
        for k in ('v','f'):
            name=TRACK[x['stage']]+'_'+k
            assert name not in out
            out[name]=float(x[k+'_ms'])
    expected={f'{k}_{v}' for k in TRACK.values() if k!='mist' or cam=='28' for v in ('v','f')}|{'gpu','cpu'}
    assert all(set(q)==expected for q in byserial.values())
    obs={'probe':probe,'id':cam,'ms':CASES[cam],'dir':direction,'job':root.name,
         'heat':''.join(sorted({x['heat'] for x in data}))}
    sign=1 if direction=='F' else -1
    for k in ['main_f','gpu','main_v','mirror_f','mirror_v','cpu','cloud_f','mist_f']:
        keys=[k+'_'+s for s in ('BB','PH','delta','outer','inner','slot_delta','min_adjacent','max_adjacent','s0','s1','s2','s3')]
        if k not in expected:
            obs.update(dict.fromkeys(keys,''));continue
        values=[x[k] for x in byserial.values()]
        s=[median(values[4*i:4*i+4]) for i in range(4)]
        left=median(values[:4]+values[12:])
        right=median(values[4:12])
        bb,ph = (left,right) if sign>0 else (right,left)
        adj=[sign*(s[0]-s[1]),sign*(s[3]-s[2])]
        vals=[bb,ph,bb-ph,drift(s[0],s[3]),drift(s[1],s[2]),sum(adj)*.5,min(adj),max(adj),*s]
        obs.update(zip(keys,[round(v,9) for v in vals]))
    obs['fixed_heat']=int(len(obs['heat'])==1)
    obs['gpu_stable']=int(max(obs['gpu_outer'],obs['gpu_inner'])<.1)
    obs['main_stable']=int(max(obs['main_f_outer'],obs['main_f_inner'])<.1)
    return obs

def main():
    snap={(x['job'],x['id']):x for x in read(D/'ph0.csv')}
    controls=set()
    rows=[]; pairs=[]; files=[]; verified=0
    for probe in PROBES:
        manifests=[]
        forward={}
        for direction,spec in [('F','BBXvsXMix'+probe),('R','Mix'+probe+'XvsXBB')]:
            root=D/'run'/(spec+'-stages-2-probe')
            assert (root/'ok').is_file()
            meta=json.loads((root/'inputs.json').read_text())
            assert meta['spec']==spec+':stages:2:27,20,21,28:probe'
            assert meta['left_sea']==meta['right_sea']==1
            assert meta['base']==spec.split('XvsX')[0]
            assert len(meta['sources'])==len(meta['control'])==7
            controls.add((meta['binary'],tuple(sorted(meta['control' if direction=='F' else 'sources'].items()))))
            manifests.append(meta)
            raw=read(root/'raw.csv')
            assert len(raw)==64 and len({q['serial'] for q in raw})==64
            assert {q['id'] for q in read(root/'stages.csv')}==CASES.keys()
            files.append(dict(job=root.name,binary=meta['binary'],started=meta['started'],finished=(root/'ok').read_text(),
                      inputs=sha(root/'inputs.json'),raw=sha(root/'raw.csv'),stages=sha(root/'stages.csv')))
            for cam in CASES:
                r=measure(root,cam,direction,probe)
                rows.append(r)
                old=snap.get((root.name,cam))
                if old:
                    assert r['heat']==old['heat']
                    for k in ['main_f','gpu','main_v','mirror_f','mirror_v','cpu','cloud_f','mist_f']:
                        for arm in ['BB','PH']:
                            side='A' if (arm=='BB')==(direction=='F') else 'B'
                            assert abs((r[k+'_'+arm] or 0)-float(old[k+'_'+side]))<=0.00000500001,(root,cam,k,arm)
                    verified+=1
                if direction=='F':
                    forward[cam]=r
                    continue
                f=forward[cam]
                pair=dict(probe=probe,id=cam,heat_F=f['heat'],heat_R=r['heat'],
                    fixed_same_heat=int(f['heat']==r['heat'] and f['fixed_heat']),
                    stable_gpu=int(f['gpu_stable'] and r['gpu_stable']),
                    stable_main=int(f['main_stable'] and r['main_stable']))
                pair['both_clean']=pair['stable_gpu']*pair['stable_main']*pair['fixed_same_heat']
                for k in ('main_f','gpu'):
                    pair[k+'_F']=f[k+'_delta'];pair[k+'_R']=r[k+'_delta']
                    pair[k+'_flip']=int(pair[k+'_F']*pair[k+'_R']<0)
                    pair[k+'_min_adjacent']=min(x[k+'_min_adjacent'] for x in (f,r))
                    pair[k+'_max_adjacent']=max(x[k+'_max_adjacent'] for x in (f,r))
                    pair[k+'_drift_F']=max(f[k+'_outer'],f[k+'_inner'])
                    pair[k+'_drift_R']=max(r[k+'_outer'],r[k+'_inner'])
                    pair[k+'_slot_F']=f[k+'_slot_delta'];pair[k+'_slot_R']=r[k+'_slot_delta']
                pairs.append(pair)
        a,b=manifests
        assert a['sources']==b['control'] and a['control']==b['sources']
    assert len(controls)==1
    dump('blocks.csv',rows);dump('pairs.csv',pairs);dump('manifest.csv',files)
    print('verified old PH arm rows',verified,'of',len(snap),'including other jobs')
    print('blocks',len(rows),'fixed_heat',sum(r['fixed_heat'] for r in rows),
          'fixed&gpu',sum(r['fixed_heat']*r['gpu_stable'] for r in rows),
          'fixed&gpu&main',sum(r['fixed_heat']*r['gpu_stable']*r['main_stable'] for r in rows))
    for cam in CASES:
        subset = [p for p in pairs if p['id']==cam]
        print(cam, 'pairs',len(subset), 'same heat',sum(p['fixed_same_heat'] for p in subset),
              'also gpu',sum(p['fixed_same_heat']*p['stable_gpu'] for p in subset),
              'also main',sum(p['both_clean'] for p in subset),
              'main flips',sum(p['main_f_flip'] for p in subset),
              'gpu flips',sum(p['gpu_flip'] for p in subset))
        print('probe heat(FR) main(F/R) GPU(F/R) maxDrift% main(F/R) GPU(F/R) leastAdjacent main/GPU')
        for p in sorted(subset,key=lambda p:min(p['main_f_F'],p['main_f_R']),reverse=True):
            print(f"{p['probe']:16s}",p['heat_F']+'/'+p['heat_R'],*[f"{p[k+'_F']:6.2f}/{p[k+'_R']:6.2f}" for k in ('main_f','gpu')],
                *[f"{p[k+'_drift_F']*100:5.1f}/{p[k+'_drift_R']*100:5.1f}" for k in ('main_f','gpu')],
                *[f"{p[k+'_min_adjacent']:6.2f}" for k in ('main_f','gpu')], '*' if p['both_clean'] else '')
if __name__=='__main__': main()
