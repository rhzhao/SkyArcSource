"""Validate end markers and post-export tails, and separate them from all measured samples."""
from score225 import *
def ending_table():
    results=[];labels=set()
    for root,key in ((nr,'acquisition.json'),(H/'climate','result.json')):
        for p in sorted(root.glob('*/'+key)):
            d=p.parent
            record=load(p);meta=load(d/'run.json')
            require(meta['run'] not in labels,'run label reused')
            labels.add(meta['run'])
            raw=tree(d); del raw[key]
            require(raw==record['hashes'],'capture changed')
            text=(d/'launch.log').read_text(errors='strict')
            lines=text.strip().splitlines()
            require(sum('Launched application with org.skyarc.flightlab' in l for l in lines)==1,'two processes')
            require(not any(token in text for token in ['panicked at','Duo219 stale','Duo save error','Duo photo error','S07GPU failed','Metal submission error','Duo counters:','error:','Error Domain=','crash detected','Duo interrupted','Duo219 conflict']),'error left in log '+d.name)
            meter=root!=nr
            prefix='Duo meter done ' if meter else 'Duo done '
            hits=[i for i,line in enumerate(lines) if line.startswith(prefix)]
            require(len(hits)==1,'missing or duplicate completion')
            idx=hits[0];tail=lines[idx+1:];nm=meta['run'];mode=meta['mode']
            arch=meta.get('solar','meter')
            if meter:
                require(('run='+nm+' ') in lines[idx] and 'exported=true' in lines[idx] and 'live=0' in lines[idx],'meter failed')
                amount=int(load(d/'data/checks.json')['submitted'])
                arm='';kind='meter'
            else:
                info=load(outdir/(d.name+'.json'))
                amount=info['rows'];arm=info['arm'];kind=info['origin']
                require(lines[idx]==f'Duo done rows={amount} interrupted=false' and info['run']==nm and arm==arch,'completion mismatch')
                annotations=[r for r in lines[:idx] if r.startswith('SkyArc 07 frame ')]
                if arm=='S':
                    require(len(annotations)==1 and 'frame table reason=Table ' in annotations[0] and 'flags='+str(1<<info['p'])+' ' in annotations[0],'unexpected route transition')
                if info['mode']=='nora':
                    require(not any(r.startswith(('S07Bind ','S07GPU ','S07Tiles ')) for r in lines),'readback on timing path')
            close='App terminated due to signal 15.'
            require(text.count(close)==1 and tail[-1:]==[close],d.name+' unexpected console end '+str(tail[-1:])[:120])
            # Fixed photos have a scene setup and an extra cold shot.
            # Nora photos have the setup and 690 rows, including the pre-roll.
            bound=0;readbacks=0
            before=[r for r in lines[:idx] if r.startswith('S07Bind ')]
            start=amount+(2 if mode=='photos' else 1)
            if before:
                require(mode in ('photos','nora-photos') and len(before)==start,'wrong initial binds')
                flags=info['flags']
                for j,line in enumerate(before,1):
                    require(line.startswith(f'S07Bind serial={j} flags={flags} ') and ' snapshot=1 epoch=1 ' in line,'wrong binding identity '+d.name)
            for line in tail[:-1]:
                require(mode in ('photos','nora-photos') and arch not in ('A','L'),'postflight command in benchmark '+d.name)
                m=re.match(r'^S07(Bind|GPU) serial=(\d+) ',line)
                require(m is not None and int(m[2])>start,'unexpected tail '+d.name+' '+line[:80])
                if m[1]=='Bind':
                    bound+=1
                    require(int(m[2])==start+bound,'tail serial')
                else:
                    require(arch in ('P','I','C','N') and ' status=4 ' in line,'tail status')
                    readbacks+=1
            require(readbacks<=bound,'extra commands')
            results.append(dict(folder=d.name,kind=mode,run=nm,arm=arm,actual=kind,rows_or_submissions=amount,done_line=idx+1,after_binds=bound,after_probe_reads=readbacks,terminal='after_export_SIGTERM',acquired=record['at'],digest=sha(p)))
    return {'endings':sorted(results,key=lambda x:x['acquired'])}
if __name__=='__main__':
    for k,v in ending_table().items():
        print(k,len(v),'after export closing signs,',sum(x['after_binds'] for x in v),'post-trial binds,',sum(x['after_probe_reads']for x in v),'post-trial readbacks excluded')
        if 'export'in sys.argv:c.output(L/(k+'.csv'),v)
