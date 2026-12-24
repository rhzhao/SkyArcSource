"""Spatial control within fixed 258. No temporal pairing here. Count an axis pair once."""
from compare6 import *
def axes_control():
    guard()
    obs=input_table()
    measured={(r['run'],int(r['rep']),xy(r),r['axis']):r for r in rows('neighbors.csv')}
    out=[];stats=[]
    for arm in ARMS:
        for t in FOUR:
            qs={q for s,l,q in obs if s==arm and l==t}
            assert len(qs)==258
            records=defaultdict(Counter)
            for a in sortedq(qs):
                for idx,axis in enumerate('xy'):
                    if a[idx]%2:continue
                    b=a[0]+1-idx,a[1]+idx
                    if b not in qs:continue
                    u,v=(obs[arm,t,q]for q in (a,b))
                    assert u['first_a']==v['first_a'] and u['group']==v['group']
                    relation='same'if u['first']==v['first']else'cross'
                    i=4+idx*3
                    dl,dh=[words(r)[i:i+3]for r in (u,v)]
                    diff=tuple(fu(vf(uf(x)-uf(y)))for x,y in zip(words(v)[1:4],words(u)[1:4]))
                    def bitmask(x,y):return sum((a0!=b0)<<j for j,(a0,b0)in enumerate(zip(x,y)))
                    ml,mh=bitmask(dl,diff),bitmask(dh,diff)
                    for q,mv in zip((a,b),(ml,mh)):
                        cp=measured[arm,t,q,axis]
                        assert mv==int(cp['unequal_mask'])
                        assert cp['relation']==('same_triangle'if relation=='same'else'other_triangle')
                    different=bitmask(dl,dh)
                    def bits(k):return int(u[k])+int(v[k])*2
                    out.append((arm,t,u['first_a'],u['group'],axis,*a,*b,u['first'],v['first'],relation,bits('i02'),bits('W8'),bits('W37'),different,ml,mh,ashex(dl),ashex(dh),ashex(diff)))
                    for label in (u['first_a'],'both'):
                        for aa in (axis,'both'):
                            rec=records[label,aa,relation]
                            rec['pairs']+=1
                            rec['derivative_unequal']+=int(bool(different))
                            rec['match'+str(int(ml==0)+int(mh==0))]+=1
                            rec['bad_endpoints']+=int(ml!=0)+int(mh!=0)
            fields='pairs derivative_unequal match2 match1 match0 bad_endpoints'.split()
            for k,rec in sorted(records.items()):
                assert rec['pairs']==rec['match2']+rec['match1']+rec['match0']
                assert rec['match1']+rec['match0']*2==rec['bad_endpoints']
                stats.append((arm,t,*k,*(rec[v]for v in fields)))
            assert records['both','both','same']['pairs']+records['both','both','cross']['pairs']==245
    put('endpoints.csv','run rep first_a group axis x1 y1 x2 y2 first1 first2 relation i02_mask W8_mask W37_mask endpoint_component_mask visible_mismatch1_mask visible_mismatch2_mask derivative1_hex derivative2_hex visible_difference_hex',out)
    put('endpoint_totals.csv','run rep first_a axis relation '+' '.join(fields),stats)
    print('paired edges within target, four readbacks x two N processes',len(out))
if __name__=='__main__':axes_control()
