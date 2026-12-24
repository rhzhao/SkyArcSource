"""Synthetic tests. Reads frozen instrument code, never n62-N/n64-N."""
from model import *
from capture import classify
import numpy as np
def source():
    text=read(T/'witness.metal',NF).decode()
    def fn(s):return text[text.index(s):text.index('\n}',text.index(s))+2]
    n=fn('metal::float3 n6_normal(')
    q='\n'.join(x for x in n.splitlines() if 'n6.' not in x and 'Log231W' not in x)
    assert q.replace('n6_normal(', 'district_normal(')==fn('metal::float3 district_normal(')
    m=fn('inline metal::float4 n6_landscape(')
    q='\n'.join(x for x in m.splitlines() if 'n6.' not in x and 'Log231W' not in x)
    assert q.replace('n6_landscape(', 'f1_landscape(').replace('n6_normal(n6, ', 'district_normal(')==fn('inline metal::float4 f1_landscape(')
    entry=fn('fragment Out231W w_facade_N(')
    assert 'f_2.part = 3.5;' in entry and 'n6_landscape(n6, _e4,' in entry
    assert entry.index('n6.local_p')<entry.index('n6.ddx')<entry.index('n6.ddy.x')<entry.index('n6.ddy.yz')<entry.index('n6.result.xy')<entry.index('n6.result.z')<entry.index('n6.footprint')<entry.index('n6.paint_w')
    assert m.index('n6.result')<m.index('n_27 = -(_e50)')<m.index('metal::fwidth(s_22.local)')
    return dict(source=NF,district_body_matches=True,landscape_body_matches=True,read_before_flip=True)
def rejects(func,cls):
    try:func()
    except cls:return True
    raise AssertionError('failed to reject')
def run():
    mode()
    assert len(PAIRS)==16 and len(set(PAIRS))==16
    status=source()
    s=[(7<<19)|(32<<24)|HI]+list(words([0,0,-2,1,0,0,0,1,0,0,0,1,math.sqrt(2),32]))
    test_valid(s)
    for i in range(15):
        t=s[:]
        t[i]^=1
        q=delta(s,t,0,0)
        assert q['aux'] and not q['main'] and q['word_'+NAMES[i]]
        assert sum(x for k,x in q.items() if k.startswith('word_'))==1
        assert q['derivative']==int(4<=i<=9)
    z=[0]*15
    assert delta(z,z,255,256)['no_key_main'] and signed(255,256)==(-255,1,0,0)
    assert rejects(lambda:delta(s,[s[0]],0,0),ValueError)
    assert rejects(lambda:delta(None,s,0,0),ValueError)
    for x in [[31<<19]+s[1:],[0]+s[1:],s[:4]+[bits(float('nan'))]+s[5:],s[:13]+[bits(float('inf'))]+s[14:],s[:-1]+[bits(31)]]:
        assert rejects(lambda:test_valid(x),AssertionError)
    t,v=(1.,0.,0.),(0.,1.,0.)
    for calc in [model32,model60]:
        c,sc,n,fp=calc((0.,0.,-2.),t,v)
        assert c==(0.,0.,-1.) and sc<0 and n==(0.,0.,1.) and bits(fp)==s[13]
        assert calc((0.,0.,2.),t,v)[2]==(0.,0.,-1.)
        assert calc((0.,1.,1.),(0.,0.,0.),(0.,0.,0.))[2]==(0.,0.,0.)
        assert calc((0.,0.,1.),(0.,0.,0.),(0.,0.,0.))[3]>=.00999999
    assert ulp(-0.,0.)==0 and bits(-0.)!=bits(0.) and ulp(-fl(1e-45),0.)==1
    assert glass((0.,0.,-2.),(0.,0.,1.),((0.,0.,0.),(0.,0.,0.)))==(0.,0.,1.)
    assert classify(np.array([[1,1,2,0,3,4],[1,1,0,2,0,3],[5,5,0,0,0,0]],dtype='u4'))==(4,2,3,2)
    sample={i:list(s) for i in [0,1,W,W+1]}
    for i in sample:sample[i][1:4]=words([i%W,i//W,-2])
    assert group(sample,0)=='single'
    assert all(pairvec(sample,k,False)==('same',t) and pairvec(sample,k,True)==('same',v) for k in sample)
    sample[1][0]+=1
    sample[1][1]=bits(2)
    assert group(sample,0)=='multiple' and pairvec(sample,0,False)==('other',(2,0,0))
    assert group({(H-1)*W:s},(H-1)*W)=='edge'
    assert len(focus()[0])==258
    status.update(single_word=15,no_stamp_color=True,reject_missing=2,reject_corrupt=5,known_directions=True,quad_negative=True)
    savej('selftest.json',status)
if __name__=='__main__':run()
