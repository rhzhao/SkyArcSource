"""Retrieve the previous paired A–F observation for historical context, not for pooling."""
from common import *
import os
from statistics import mean
def history_card():
    old=Path(os.environ['OUT']).parent/'DuoGPU227'
    hashes=set((old/'SHA256SUMS').read_text().splitlines())
    for x in ('README.md','identity.csv','windows.csv','summary.json'):
        f=old/x
        require(f'{sha(f)}  {f}' in hashes,'prior seal')
    info=load(old/'summary.json')
    require(info['comparable'] and not info['qualified']and not info['issues'],'historical context')
    inputs=[x for x in rows(old/'windows.csv') if x['cut_ms']=='1000']
    reference=load(Path(os.environ['P'])/'snapshots/b229/spec.json')['libs']['daylight']
    identity=rows(old/'identity.csv')
    require(len(inputs)==len(identity)==4 and [x['arm']for x in inputs]==['A','F','F','A'],'order')
    require(all(i['name']==j['name'] and i['lib']==reference[j['arm']] and j['heat']=='[1]' and j['battery']=='[2]' for i,j in zip(identity,inputs)),'earlier receipt')
    return dict(source=str(old/'README.md'),order='A · F · F · A',values={a:{key:mean(float(x[key]) for x in inputs if x['arm']==a)for key in ('fps','town_fps','town_gpu','p99_ms','worst')} for a in ['A','F']})
if __name__=='__main__':print(history_card())
