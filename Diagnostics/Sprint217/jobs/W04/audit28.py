#!/usr/bin/env python3
"""Read-only 217 Checked-motion q2 screenshot audit. No rendering or acceptance score."""
import csv, hashlib, json, re, struct
from pathlib import Path
from statistics import median
from math import sqrt
D=Path(__file__).resolve().parents[2]
root=D/'run/Checked-motion-2-base'
I=range(234,274)
W=range(234,245)
slots=['A1','B1','B2','A2']
pairs=['AA','BB','AB','AB2']
def check(flag,reason):
    if not flag: raise ValueError(reason)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def f32(x): return struct.unpack('f',struct.pack('f',x))[0]
def stamp(i):
    t=f32(i/30)
    tick=2+int(f32(f32(t+2)*120)+.5)
    ms=int(f32(t*1000)+.5)
    check(tick==242+4*i and ms==(100*i+1)//3,'clock')
    return ms,tick
def ns(x):
    check(re.fullmatch(r'[0-9]+\.[0-9]{6}',x), 'bad duration')
    n=int(x.replace('.',''))
    check(n>0,'nonpositive duration')
    return n
def load(name):
    with (root/name).open() as h:return list(csv.DictReader(h))
def validate(raw,diff,log):
    check(len(raw)==len(diff)==608,'batch length')
    check([int(r['serial']) for r in raw]==list(range(1,609)),'serial gap')
    check([int(r['id']) for r in raw]==[int(r['id']) for r in diff]==
          [id for id in [27,20,21,28,9,10,23,24] for _ in range(160 if id==28 else 64)],'route order')
    sea=[]
    for i in I:
        ms,tick=stamp(i)
        for j in range(4):
            k=192+4*(i-234)+j
            r,d=raw[k],diff[k]
            base=dict(id='28',ms=str(ms),weather='0',vis='0',quality='2',lib='hardware')
            expect=dict(base,slot=str(j),arm='ABBA'[j],sea='0110'[j],skip='0',
                        rep='0',frame='0',heat='1',pending='false')
            check(expect.items()<=r.items(),f'raw mismatch {i}/{j}')
            check(dict(base,pair=pairs[j]).items()<=d.items(),f'diff mismatch {i}/{j}')
            ns(r['gpu_ms']);ns(r['encode_ms'])
            check(0<=int(d['gt32'])<=int(d['gt8'])<=int(d['n'])<=2853*2007 and
                  0<=int(d['peak'])<=255 and 0<=int(d['x'])<2853 and 0<=int(d['y'])<2007,'bad diff')
            if j in (1,2):sea.append(f'SEA 28 {ms} B {j} skip=false')
    check([s for s in log.splitlines() if s.startswith('SEA 28 ')]==sea,'SEA log')
    for x in ['1 passed','Apple M5 Pro 2853x2007','hardware RT • 5038538 triangles','211 28 serial=352 ']:
        check(x in log,x)
def main():
    m=json.loads((root/'inputs.json').read_text())
    check(m['spec']=='Checked:motion:2:27,20,21,28,09,10,23,24:base' and
          (m['base'],m['left_sea'],m['right_sea'])==('AA',0,1),'wrong run')
    check(float((root/'ok').read_text())>m['started'] and sha(D/'replay')==m['binary'],'wrong binary')
    for folder,key in [('baseline','control'),('proof/AA','control'),('proof/M03stable','sources')]:
        check(len(m[key])==7 and {p.name:sha(p) for p in (D/folder).glob('*.metal')}==m[key],folder)
    raw,diff,log=load('raw.csv'),load('diff.csv'),(root/'log').read_text()
    validate(raw,diff,log)
    for name,fingerprint in {'raw.csv':'2667c47e4938590a163086b839b891182c4c1edc2a6d98164de367dc3d59b27a',
                             'diff.csv':'000e67bf46f8fb412e2c1ead86a39a56cc5b6023258b7b64caff0f64b9ffbdc2',
                             'inputs.json':'a8a656e87117452e4ad7e2608fa519cba41d843f55633281e1cbad2c115181c1'}.items():
        check(sha(root/name)==fingerprint,'changed input '+name)
    print('SCREENSHOT DIAGNOSTIC ONLY. Performance eligible: NO. q2 28 hardware heat=1')
    for p in ['inputs.json','ok','raw.csv','diff.csv','log']:print(p,sha(root/p))
    for change in [dict(ms='7801'),dict(quality='1'),dict(arm='B'),dict(serial='192'),dict(weather='1'),dict(gpu_ms='nan'),dict(slot='1'),dict(heat='0')]:
        bad=raw[:];bad[192]=dict(raw[192],**change)
        try: validate(bad,diff,log)
        except ValueError as e:print('negative test rejected',change,str(e))
        else:raise RuntimeError('negative test failed')
    r=raw[192:352];d=diff[192:352]
    # All values below are milliseconds. 6 decimals in raw correspond to integer ns.
    g={s:[ns(x['gpu_ms']) for x in r[j::4]] for j,s in enumerate(slots)}
    for arm in 'AB':
        g[arm]=[(a+b)/2 for a,b in zip(g[arm+'1'],g[arm+'2'])]
    def fmt(x):return f'{x/1e6:.6f}'
    print('pose ms tick_target est_Mach serial_first',*g,'encode_A1 encode_B1 encode_B2 encode_A2')
    for i in I:
        k=i-234
        print(i,*stamp(i),round((200+20*(i/30-1))/sqrt(1.4*287.05*(288.15-.0065*690)),6),193+4*k,
              *(fmt(v[k]) for v in g.values()),*(x['encode_ms'] for x in r[k*4:k*4+4]))
    print('start end',*g,'A_minus_B_ms AA_first_minus_second BB_first_minus_second')
    sums={s:{i:sum(v[i-234:i-204]) for i in W} for s,v in g.items()}
    for i in W:
        print(i,i+29,*(fmt(v[i]) for v in sums.values()),*(fmt(sums[a][i]-sums[b][i]) for a,b in [('A','B'),('A1','A2'),('B1','B2')]))
    print('windows with AA abs drift >=10% of first',sum(10*abs(sums['A1'][i]-sums['A2'][i])>=sums['A1'][i] for i in W))
    print('windows in which A2 < B1',sum(sums['A2'][i]<sums['B1'][i] for i in W))
    for s,v in sums.items():
        h=max(v,key=v.get)
        warm_free=max(range(235,245),key=v.get)
        print('max30',s,h,h+29,fmt(v[h]),'exclude_first',warm_free,fmt(v[warm_free]),'peak_pose',234+g[s].index(max(g[s])),fmt(max(g[s])))
    for arm in 'AB':
        a,b=g[arm+'1'],g[arm+'2']
        delta=[x-y for x,y in zip(a,b)]
        print('first-second',arm,'mean',fmt(sum(delta)/40),'median',fmt(median(delta)),'positive',sum(x>0 for x in delta),
              'absmax',fmt(max(map(abs,delta))),'abs>=10pct_first',sum(10*abs(x-y)>=x for x,y in zip(a,b)))
    for j,pair in enumerate(pairs):
        rows=d[j::4]
        print(pair,'nonzeroRGB',sum(int(x['n'])>0 for x in rows),'sum_n_gt8_gt32_alpha',*(sum(int(x[k]) for x in rows) for k in ('n','gt8','gt32','alpha')),'peak',max(int(x['peak']) for x in rows))
        for i,x in zip(I,rows):
            if int(x['peak'])>8 or (j<2 and int(x['n'])):
                print('diff',i,x['ms'],pair,*(x[k] for k in ('n','gt8','gt32','peak','x','y')))
    for i in I:
        name=f'28-{stamp(i)[0]:05}-0.png'
        for j,p in enumerate(['A','B','repeatAA','repeatBB']):
            exists=(root/p/name).is_file()
            check(exists==(j<2 or any(int(d[4*(i-234)+j-2][k]) for k in ['n','alpha'])),'file mismatch '+p+name)
    print('paths matched. PNG contents not evaluated.')
if __name__=='__main__':main()
