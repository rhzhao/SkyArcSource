from inspect_runs import *
import struct
R=H/'runs/225'
reg=json.loads((H/'work/solar225/graphics/src/apple/solar219/libraries223.json').read_text())
results={}
for path in sorted(R.iterdir()):
    if not (path/'acquisition.json').is_file():continue
    meta=json.loads((path/'run.json').read_text())
    if meta['mode']!='photos':continue
    log=(path/'launch.log').read_text()
    fs,ts=[rows(path/'data'/(name+'.csv')) for name in ('flight','route218')]
    assert len(fs)==len(ts)==len(meta['ids']) and f'Duo done rows={len(fs)} interrupted=false' in log
    binds=re.findall(r'S07Bind serial=(\d+) flags=(\d+) variant=(\w+) control=(\d+) snapshot=(\d+) epoch=(\d+) dir=(\d+) pool=(\d+)',log)
    by_serial={b[0]:b[1:] for b in binds}
    gpus=re.findall(r'S07GPU serial=(\d+) status=(\d+) bins=(\[[^\]]+\]) gpu=([.\d]+),([.\d]+)',log)
    by_time={(a,b):(i,st,json.loads(arr)) for i,st,arr,a,b in gpus}
    assert len(by_time)==len(gpus) and len(by_serial)==len(binds)
    tlog=re.findall(r'S07Tiles shot=(\d+) cold=false t=([.\d-]+) settled=(\w+) pending=(\w+) uploads=(\d+) charged=(\d+) active=(\[[^\]]+\])',log)
    assert len(tlog)==len(fs)
    print(path.name,meta['package'][:12],len(fs),'route',Counter((t['library_origin'],t['library_sha256'][:12]) for t in ts),'bind_types',Counter(by_serial.values()))
    samples=[]
    for f,t,tile in zip(fs,ts,tlog):
        shot=f['id']
        assert f['status']=='4' and f['interrupted']=='0' and f['rt']=='1'
        assert (shot,f['t'],'true','false',t['uploads'],t['charged'])==tile[:6]
        im=path/'data'/(shot+'.png')
        results.setdefault(shot,[]).append((path.name,sha(im)[:12],sha(next((H/'runs/223').glob(('05-*' if int(shot)<=14 else '08-*')+'/data/'+im.name)))[:12],hashlib.sha256(tile[-1].encode()).hexdigest()[:10]))
        if t['library_origin']!='S07P':continue
        assert t['library_sha256']==reg[{'1':'hardware','2':'daylight','3':'clear_dusk'}[t['library']]]['S07P']
        serial,status,w=by_time[f['gpu_start_s'],f['gpu_end_s']]
        flags,proof,ctl,snap,epoch,di,po=by_serial[serial]
        assert status=='4' and len(w)==64 and proof=='true'
        assert sum(w[1:5])==sum(w[9:12])==w[8+int(t['library'])]
        assert sum(w[5:8])==sum(w[1:3]) and w[7]==0
        assert not any(w[16:32]+w[48:64])
        witness=[w[32]]+[struct.unpack('f',struct.pack('I',v))[0] for v in w[33:39]]
        if ctl=='1':assert w[13]==w[12]==w[8]>0 and witness[0] in (1,2) and abs(witness[-1]-witness[-2])>1e-5
        elif ctl=='2':assert not any(w)
        else:assert w[8]==w[12]==0 and not any(w[32:39])
        if flags=='0':assert w[1]==w[2]==w[3]==w[13]==0
        print(shot,'serial',serial,'bins',w[1:14], 'witness',witness if w[32] else '-', 'gpu_ms',round(1000*(float(f['gpu_end_s'])-float(f['gpu_start_s'])),3))
        samples.append(w)
    if samples:print('sums',np.sum(samples,axis=0)[1:14].tolist(),'nonzero',sum(w[13]>0 for w in samples),'unused GPU',len(gpus)-len(samples))
for key,values in sorted(results.items()):print('image',key,values)
