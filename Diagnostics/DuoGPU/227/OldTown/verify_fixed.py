from score3 import *
import csv
def confirm():
    shots=rows(P/'blind/index.csv'); source_rows=rows(P/'results/key.csv')
    require(len(shots)==len(source_rows)==30,'group count')
    for x,y in zip(shots,source_rows):
        require(all(y[k]==v for k,v in x.items()) and sha(Path(y['source']))==sha(P/'blind'/x['file'])==x['sha'],'alias')
    require(len({x['sha']for x in shots})==10 and all(len({s['sha'] for s in shots if s['id']==x['id']})==1 for x in shots),'pixel match')
    print('blind/source OK')
    table=[]
    for per,arms in enumerate([['r1-A','r1-FS','r2-F'],['r2-dusk-A','r2-dusk-FS','r2-dusk-F']]):
        rec=[data(x) for x in arms]
        for i,name in enumerate(arms):
            result=extra(name)
            m,f,n,path=rec[i]
            require(m['arm']==['A','FS','F'][i] and m['mode']=='nora-photos' and m['period']==per and len(m['heat'])==1 and len(m['battery'])==1,'test identity')
            frames=[dict(t=sw.ticks(x['t']),gpu=(sw.ticks(x['gpu_end_s'])-sw.ticks(x['gpu_start_s']))/1e5)for x,y in zip(f,n) if float(x['t'])>=0 and y['shot']=='0']
            require(len(frames)==625,'rows')
            recd=dict(name=name,period=per,arm=m['arm'],heat=m['heat'][0],power=m['battery'][0],connection=m['connection'],gpu=st.median(s['gpu']for s in frames),uploads=sum(int(r['uploads'])for r in n),charged=sum(int(r['charged_bytes'])for r in n))
            for label,a,b in [('town',737,960),('dome',860,960),('east',1630,1730)]:
                s=[r['gpu'] for r in frames if a*10**6<=r['t']<b*10**6]
                recd[label]=st.median(s)
                if b-a==100:recd[label+'_equal']=score.bins(frames,a)['equal_ms']
            recd['flight_sha']=sha(path/'flight.csv')
            table.append(recd)
            for alt in arms[i+1:]:
                r=load(P/'results'/(name+'_'+alt+'.json'))
                require(r['comparability'] and all(a==b and not k for _,a,b,k in r['shots']) and abs(r['left']['town']-recd['town'])<.000011,'pair changed')
            for test in ['heat','power','connection','uploads','charged']:
                require(table[per*3][test]==recd[test],'different '+test)
    return table
if __name__=='__main__':
    t=confirm()
    output(P/'results/fixed.csv',t)
    print('matched',len(t))
