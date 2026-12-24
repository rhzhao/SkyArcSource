"""Relate the first byte of each candidate triangle to its logical source and bound range."""
from common import *
from study import page
def run():
    ib,_=page();scratch=ib[OFFSET:]+ib[:OFFSET]
    nodes=rows(J/'centers.csv');actual=rows(M/'d3reloc01/d3binding.csv')
    pixels=rows(J/'pixels.csv')
    assert len(pixels)==6*len(nodes)==3684
    later=Counter();groups=defaultdict(set);counts=Counter();data=[]
    reg={(d['x'],d['y']):d for d in rows(R/'cut_context.csv')}
    for r in nodes:
        loc=reg[r['x'],r['y']];first=int(r['first'])
        assert int(loc['page'])==7 and first%3==0
        rf,rc=int(r['F_local']),int(r['C_local'])
        addr=4*first;orig=ib[addr:addr+12];assert len(orig)==12
        assert rf*12==addr
        if first<FIRST:
            assert rf==rc and r['region']=='head'
            assert int(loc['nearest_base_reset'])==1
            changed=False;oz=addr
        else:
            assert rf-rc==126467 and int(loc['Cdraw'])==8
            assert r['region'] in ('focus','tail')
            changed=True;oz=rc*12
            assert scratch[oz:oz+12]==orig
            assert addr-oz==OFFSET
            for item in actual:
                offset=int(item['ib_offset'])
                start=offset+12*rc
                assert start==(oz if item['arm']=='Z' else addr)
                source=scratch if item['arm']=='Z' else ib
                assert source[start:start+12]==orig
        assert (addr==oz)==(not changed)
        cols=[int(r['x']),int(r['y']),r['region'],first,*struct.unpack('<III',orig),rf,rc,addr,oz,addr-oz,addr%64,oz%64]
        data.append(cols)
        counts[r['region']]+=1;groups[r['region']].add(first)
        later['bytes_moved']+=changed
        later['guarded']+=int(changed and loc['all_cut_reset_r4']=='1')
        later['guarded_stable']+=int(changed and loc['all_cut_reset_r4']=='1' and loc['different_depth32_r4']=='0')
    table('address.csv','x,y,region,first,v0,v1,v2,F_local,all_split_local,OS_buffer_relative_B,Z_buffer_relative_B,shift_B,OS_mod64,Z_mod64',data)
    assert counts=={'focus':516,'head':3,'tail':95}
    assert later['bytes_moved']==611 and later['guarded']==575
    peak=next(r for r in data if r[:2]==[1121,327])
    print('R3 CPU source-conditional centers',dict(counts),'unique triangles',{k:len(s) for k,s in groups.items()})
    print('Affected model support',dict(later),'peak',peak)
    # The starting residue of the resource is unknown. The amount of change does not depend on it.
    mods=[]
    for n in (4,8,16,32,64,128,256,512,1024,4096,16384):
        delta=OFFSET%n
        assert all(((start+OFFSET)%n==start%n)==(delta==0) for start in range(n))
        mods.append([n,delta,int(delta!=0)*372575,int(delta!=0)*611])
    table('residue.csv','modulus,OS_minus_Z_bytes_modulo,shifted_triangles,shifted_cpu_centers',mods)
    listed([J/'address.py',J/'common.py',J/'study.py',J/'centers.csv',J/'pixels.csv',R/'cut_context.csv',
       M/'d3reloc01/d3binding.csv',L/'graphics/assets/atlas152/04.z'],'address_inputs.sha256')
if __name__=='__main__':run()
