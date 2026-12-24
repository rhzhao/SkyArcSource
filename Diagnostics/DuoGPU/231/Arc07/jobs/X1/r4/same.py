"""Extra i02 cohort, kept separate from x550v1 throughout."""
from raster import *
ALT=(322,558)
SAME=D/'analysis/inputs01'
RUN=M/'i02'
def alt_grid():
    p=[r for r in rows(SAME/'points.csv') if r['kind']=='same-scene' and r['tag']=='main']
    keys=sorted({(int(r['serial']),int(r['x']),int(r['y'])) for r in p})
    assert len(p)==21 and len(keys)==7 and tuple(sorted({s for s,x,y in keys}))==ALT
    assert all(r['left'] in ('i02_0','i02_1','i02_2') and r['right']=='i02_3' for r in p)
    quad=sorted({(s,x&~1,y&~1) for s,x,y in keys})
    grid={s:sorted([(x+i,y+j) for sn,x,y in quad if s==sn for j in range(2) for i in range(2)],key=lambda v:(v[1],v[0])) for s in ALT}
    assert len(quad)==6 and sum(map(len,grid.values()))==24
    return p,keys,grid

def ingest():
    pins={name:dg for dg,name in (l.split('  ',1) for l in read(SAME/'inputs.sha256').decode().splitlines())}
    p,keys,grid=alt_grid()
    ref=load_cameras(ALT)
    poses={}
    cmds={}
    values=[]
    def lock(path):return pins[str(path.relative_to(D))]
    def stored(f):return read(f,lock(f))
    def table(name):
        f=RUN/name
        return rows(f,lock(f))
    observed,draws,files=table('observed.csv'),table('draws.csv'),table('inputs.csv')
    old=rows(O/'jobs/D1/parent.csv','487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b')
    for sn in ALT:
        images=[]
        depths=[]
        uniforms=[]
        saved=[]
        for k in range(4):
            wanted=lambda r:int(r['serial'])==sn and int(r['rep'])==k
            obs,=[r for r in observed if wanted(r)]
            assert all(obs[key]==item for key,item in [('rt','true'),('planar','true'),('sha',HASH_F),('library','2'),('origin','F')])
            d=[r for r in draws if wanted(r)]
            assert all(r['alternate']=='0' for r in d)
            ds=[tuple(int(r[h]) for h in ('page','first_index','end_index','index_bytes')) for r in d]
            assert ds and cmds.setdefault(sn,ds)==ds
            assert [(p,a,e) for p,a,e,w in ds]==[tuple(int(r[h]) for h in ('page','first_index','end_index')) for r in old if int(r['serial'])==sn]
            fields={}
            for row in files:
                if not wanted(row):continue
                f=RUN/'data'/f"{sn}-{k:04}-{row['tag']}.bin"
                assert row['stored']=='1' and row['sha']==lock(f)
                fields[row['tag']]=sha(stored(f))
            assert len(fields)==10
            saved.append(fields)
            g=np.frombuffer(stored(RUN/'data'/f'{sn}-{k:04}-globals.bin'),'<f4')
            assert len(g)==192
            uniforms.append(g)
            d32=np.frombuffer(stored(RUN/'data'/f'{sn}-{k:04}-mainZ.bin'),'<f4').reshape(H,W)
            assert np.isfinite(d32).all() and d32.min()>=0 and d32.max()<=1
            depths.append(d32)
            screen=np.frombuffer(stored(RUN/'main'/f'{sn}-{k:04}.bgra'),'u1').reshape(H,W,4)
            images.append(screen)
        assert all(s==saved[3] for s in saved)
        assert all(np.array_equal(z.view('<u4'),depths[3].view('<u4')) for z in depths)
        assert all(np.array_equal(im,images[0]) for im in images[:3])
        g=uniforms[3]
        poses[sn]=(g[84:87],g[80:83],g[:16].reshape(4,4))
        assert all(a.tobytes()==b.tobytes() for a,b in zip(poses[sn],ref[sn]))
        orig,cam,mat=poses[sn]
        assert np.array_equal(np.r_[orig,cam],np.array([obs[key] for key in ('px','py','pz','eye_x','eye_y','eye_z')],'<f4'))
        delta=(images[3]!=images[0]).any(2)
        yp,xp=np.nonzero(delta)
        assert set(zip(xp,yp))=={(x,y) for s,x,y in keys if sn==s}
        for x,y in grid[sn]:
            c0=images[0][y,x];c3=images[3][y,x]
            val=dict(serial=sn,x=x,y=y,changed=int(delta[y,x]),bgra012=c0.tobytes().hex(),bgra3=c3.tobytes().hex(),
                     z3=hx(zword(depths[3][y,x])),D32=float(depths[3][y,x]))
            if delta[y,x]:
                props=[r for r in p if (int(r['serial']),int(r['x']),int(r['y']))==(sn,x,y)]
                assert len(props)==3
                for r in props:
                    assert r['b0']==val['bgra012'] and r['b1']==val['bgra3']
                    assert (c3.astype('i2')-c0)[[2,1,0,3]].tolist()==[int(r[k]) for k in ('dR','dG','dB','dA')]
            values.append(val)
    return poses,cmds,values,grid
def pack():
    poses,cmds,values,grid=ingest()
    geo,draws=geometry(poses,cmds,grid,ALT)
    stream=bytearray()
    layout={}
    for sn in ALT:
        m,q,v=geo[sn]
        take=np.zeros(len(q),bool)
        for x,y in grid[sn]:
            if x%2==y%2==0:
                take|=broad(q,([x-NEAR,y-NEAR],[x+2+NEAR,y+2+NEAR]))
        tri=np.empty(count(take),TRI)
        tri['m'],tri['clip'],tri['world']=m[take],q[take],v[take]
        r=tri.tobytes()
        layout[sn]=dict(draws=len(cmds[sn]),submitted=sum((e-a)//3 for p,a,e,w in cmds[sn]),broad=len(q),
                        nearby=len(tri),offset=len(stream),bytes=len(r),sha256=sha(r))
        stream.extend(r)
    publish('same-observed.csv',values)
    publish('same-draws.csv',draws)
    put('same-cohort.z',zlib.compress(stream,6))
    data=dict(layout=layout,inputs=inputs,artifacts=outputs)
    put('same-cohort.json',json.dumps(data,indent=2,sort_keys=True)+'\n')
    print('i02 cohort',layout)
def read_alt():
    o=json.loads(read(R/'same-cohort.json'))
    r=zlib.decompress(read(R/'same-cohort.z'))
    data={}
    for s in ALT:
        lay=o['layout'][str(s)]
        b=r[lay['offset']:lay['offset']+lay['bytes']]
        assert sha(b)==lay['sha256']
        data[s]=np.frombuffer(b,TRI)
    return data
if __name__=='__main__':pack()
