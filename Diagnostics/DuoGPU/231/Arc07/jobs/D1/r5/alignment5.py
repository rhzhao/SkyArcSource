"""Complete even and shifted 2x2 coverage denominators. This is a spatial test only."""
from focus5 import *
def run(source):
    watch();stage=A/source
    rows=read('events.csv')
    detailed=[];stats=[];controls=[]
    for arm,label in (('obs2-W','formal'),('obs4-W','repeat')):
        observed=[r for r in rows if r['run']==arm and r['attachment']=='1']
        fields=[r for r in read(stage/(label+'_index.csv'))if r['run']==arm]
        eq=[r for r in read(stage/(label+'_equivalent.csv'))if r['run']==arm]
        assert len(eq)==76 and all(r['key_depth_representative']=='0'for r in eq)
        for s in SN:
            pair=[r for r in fields if int(r['serial'])==s]
            assert len(pair)==4
            p=data(arm,s,0,'a');assert digest(p)==pair[0]['a']
            key=np.memmap(p,'<u4','r',shape=(H,W,4))[:,:,0].copy()
            mask=(key>>31)!=0
            local=[r for r in observed if int(r['serial'])==s]
            changes=np.zeros((H,W),dtype=bool);color=changes.copy()
            for r in local:
                _,x,y=xy(r);changes[y,x]=True;color[y,x]=r['color']=='1'
            assert not np.any(changes&~mask)
            for ox,oy in [(0,0),(1,0),(0,1),(1,1)]:
                nx=(W-ox)//2;ny=(H-oy)//2
                def lanes(a):
                    return [a[oy+j:oy+j+ny*2:2,ox+i:ox+i+nx*2:2]for j in [0,1]for i in [0,1]]
                def sums(a):
                    return sum((v.astype(np.int8)for v in lanes(a)))
                v=lanes(key);k=(v[1]!=v[0])|(v[2]!=v[0])|(v[3]!=v[0])
                tgt=sums(mask);ch=sums(changes);rgb=sums(color)
                assert ch.sum()==len(local)
                for kind,select in [('inside',~k),('mixed',k)]:
                    stats.append((arm,s,ox,oy,kind,np.count_nonzero(select&(tgt!=0)),int(tgt[select].sum()),np.count_nonzero(select&(ch!=0)),int(ch[select].sum()),int(rgb[select].sum())))
                controls.append((arm,s,ox,oy,int(mask.sum()),int(tgt.sum()),int(mask.sum()-tgt.sum()),int(ch.sum()),int(rgb.sum())))
                if not (ox==0 and oy==0):continue
                for j,i in zip(*np.nonzero(ch)):
                    a=i*2;b0=j*2;values=[int(z[j,i])for z in v]
                    bits=sum(1<<w for w,t in enumerate(lanes(changes))if t[j,i])
                    vis=sum(1<<w for w,t in enumerate(lanes(color))if t[j,i])
                    detailed.append((arm,s,a,b0,*[address(z)for z in values],len(set(values)),len(set(z>>24&127 for z in values)),bits,vis))
    table('align.csv','run serial shift_x shift_y kind target_blocks target_lanes trace_blocks trace_lanes color_with_trace_lanes',stats)
    table('align_excluded.csv','run serial shift_x shift_y total_high included omitted trace_lanes color_with_trace_lanes',controls)
    table('align_trace.csv','run serial x0 y0 tl tr bl br unique_keys unique_tags trace_mask color_mask',detailed)
    store('align.sha256')
    print('complete blocks with changing records',len(detailed))
if __name__=='__main__':run(sys.argv[1])
