"""Counter intervals overlap. Diagnostic arms intentionally remove work."""
import collections,csv,json,sys,statistics as s
from run import D,digest
def read(p):return list(csv.DictReader(p.open()))
def median(x):return round(s.median(x),5) if x else None
def measure(p):
    meta=json.loads((p/'inputs.json').read_text())
    raw=read(p/'raw.csv')
    st=read(p/'stages.csv')
    by={r['serial']:r for r in raw}
    assert len(by)==len(raw)==16*len(set(x['id'] for x in raw))
    assert all(int(r['sea'])==meta[('left' if r['arm']=='A' else 'right')+'_sea'] and r['pending']=='false' for r in raw)
    counters={r['serial']:dict(gpu=float(r['gpu_ms']),cpu=float(r['encode_ms'])) for r in raw}
    for x in st:
        r=by[x['repeat']]
        assert x['id']==r['id']
        key={'Survey and flight':'main','Planar reflection':'mirror','Condensation':'mist','Cloud volume':'cloud'}.get(x['stage'])
        if not key:continue
        c=counters[r['serial']]
        for k in ('v','f'):
            assert key+'_'+k not in c
            c[key+'_'+k]=float(x[k+'_ms'])
    left,right=meta['spec'].split(':')[0].split('XvsX') if 'XvsX' in meta['spec'] else ('AA',meta['spec'].split(':')[0])
    for n in dict.fromkeys(x['id'] for x in raw):
        rr=[r for r in raw if r['id']==n]
        assert [r['arm'] for r in rr]==list('AAAABBBBBBBBAAAA')
        for r in rr:
            assert 'main_f' in counters[r['serial']]
            assert r['skip']=='0' or 'mirror_f' not in counters[r['serial']],r
        info=dict(job=p.name,id=n,lib=rr[0]['lib'],q=rr[0]['quality'],left=left,right=right,heat=''.join(sorted(set(r['heat'] for r in rr))))
        for k in ['main_f','main_v','mirror_f','mirror_v','gpu','cpu','mist_f','cloud_f']:
            values=[counters[r['serial']].get(k,0) for r in rr]
            a=median(values[:4]+values[12:])
            b=median(values[4:12])
            info.update({k+'_A':a,k+'_B':b,k+'_delta':round(a-b,5),k+'_ends':round(abs(median(values[:4])-median(values[12:])),5)})
        yield info
def allrows():
    for p in sorted((D/'run').glob('*-stages-*/ok')):
        yield from measure(p.parent)
if __name__=='__main__':
    rows=list(allrows())
    if len(sys.argv)>1:
        with open(sys.argv[1],'x') as f:
            w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    else:
        for x in rows:
            if x['id']=='27':print(*(x[k] for k in ('left','right','heat','main_f_A','main_f_B','main_f_delta','main_f_ends','gpu_delta')))
